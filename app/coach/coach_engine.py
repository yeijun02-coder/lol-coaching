# -*- coding: utf-8 -*-
"""LOL 핵심 엔진 — 스냅샷 하나를 받아 '무엇을 보여주고 말할지'를 만든다.

UI(tkinter)와 헤드리스 테스트가 같은 엔진을 쓴다. 반환값 CoachUpdate를 UI가 그리기만 한다.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import List, Optional

from . import config, fight, gold as gold_mod, items_build, qa, tips
from .champdata import ChampData
from .model import GameSnapshot, is_summoners_rift, parse_snapshot
from .objectives import DRAGON_KO, ObjectiveTimer, ObjectiveTracker, focus_objective


@dataclass
class Alert:
    gtime: float
    text: str
    kind: str = "info"          # info | objective | fight | item | ward | qa | sys
    speak: bool = False
    label: str = ""             # 짧은 꼬리표 (예: '라인전', '한타', '오브젝트')

    @property
    def time_text(self):
        return config.fmt_time(self.gtime)


@dataclass
class CoachUpdate:
    connected: bool = False
    message: str = ""
    snap: Optional[GameSnapshot] = None
    game_time: float = 0.0
    lane_call: Optional[fight.FightCall] = None
    team_call: Optional[fight.FightCall] = None
    gold: Optional[gold_mod.GoldDiff] = None
    team_gold_diff: int = 0
    objectives: List[ObjectiveTimer] = field(default_factory=list)
    build: Optional[items_build.BuildRec] = None
    tip: str = ""
    lane_stance: str = ""
    team_stance: str = ""
    alerts: List[Alert] = field(default_factory=list)
    locked: bool = False
    license: dict = field(default_factory=dict)
    counter_text: str = ""
    tier_mine: str = ""
    tier_enemy: str = ""
    gank_remaining: float = 0.0
    lang_ko: str = "ko"


class CoachEngine:
    def __init__(self, data: ChampData, tts=None, license_mgr=None, cfg=None, tier_service=None, log_fn=None, llm=None):
        self.data = data
        self.tts = tts
        self.license = license_mgr
        self.cfg = cfg or config.load_config()
        self.tier_service = tier_service
        self.log_fn = log_fn
        self.llm = llm
        self.obj = ObjectiveTracker()
        self.last_update: Optional[CoachUpdate] = None
        self._pending: List[Alert] = []
        self._tier_result = ("", "")
        self._tier_thread = None
        self._tier_requested = False
        self.reset_game_state()

    # ------------------------------------------------------------ 상태 초기화
    def reset_game_state(self):
        self.obj.reset()
        self.game_started = False
        self._snap_prev: Optional[GameSnapshot] = None
        self._announced = set()
        self._obj_prev = {}                  # key -> (status, spawn_time)
        self._prev_enemy_items = {}          # riot_id -> set(completed ids)
        self._prev_my_items = set()
        self._prev_dragon_n = 0
        self._prev_herald_n = 0
        self._prev_baron_n = 0
        self._call_prev = {"lane": "", "team": ""}
        self._call_alerted_at = {"lane": -999.0, "team": -999.0}
        self._call_spoken_at = {"lane": -999.0, "team": -999.0}
        self._last_tts_gtime = -999.0
        self._gank_spot_gtime = None
        self._gank_active = False
        self._last_ward_remind = None
        self._last_cs_alert = -999.0
        self._me_dead_prev = False
        self._afford_alerted = set()
        self._last_lane_call = None
        self._last_team_call = None
        self._last_build = None
        self._last_gold = None
        self._last_timers = []
        self._last_ctx = None
        self._pending = []
        self._tier_result = ("", "")
        self._tier_requested = False

    # ------------------------------------------------------------ 알림/음성 유틸
    def _queue(self, snap_time, text, kind="info", speak=False, label=""):
        a = Alert(gtime=snap_time, text=text, kind=kind, speak=speak, label=label)
        self._pending.append(a)
        return a

    def _say(self, update_alerts, text, gtime, force=False):
        """음성은 중요한 것만, 최소 간격을 두고."""
        if self.tts is None or not text:
            return
        if not force and (gtime - self._last_tts_gtime) < config.TTS_MIN_GAP:
            return
        self.tts.speak(text, force=force)
        self._last_tts_gtime = gtime

    def _license_status(self):
        if self.license is None:
            return {"state": "trial", "full_access": True, "message": "", "trial_days_left": config.TRIAL_DAYS_DEFAULT,
                    "trial_days_total": config.TRIAL_DAYS_DEFAULT, "trial_label": "무료 체험 D-%d" % config.TRIAL_DAYS_DEFAULT}
        return self.license.status()

    # ------------------------------------------------------------ 외부 동작
    def mark_enemy_jungler(self):
        """적 정글러를 봤을 때 버튼/단축키 → 30초 갱 주의 창 시작."""
        snap = self._snap_prev
        gt = snap.game_time if snap is not None else 0.0
        self._gank_spot_gtime = gt
        self._gank_active = True
        self._queue(gt, "적 정글러 포착 — %d초간 갱 주의 (교환 자제)" % config.GANK_WINDOW_SEC, "info", True, "정글러")
        return gt

    def clear_enemy_jungler(self):
        self._gank_spot_gtime = None
        self._gank_active = False

    def gank_remaining(self, game_time):
        if self._gank_spot_gtime is None:
            return 0.0
        rem = config.GANK_WINDOW_SEC - (game_time - self._gank_spot_gtime)
        return max(0.0, rem) if rem > 0 else 0.0

    def ask(self, question):
        """Q&A(규칙 기반만) — 마지막 스냅샷 기준 답변."""
        ctx = self._last_ctx
        if ctx is None:
            ans = "아직 게임 데이터가 없어요. 게임에 들어가면 바로 답할 수 있어요."
        else:
            ans = qa.answer(question, ctx)
        gt = self._snap_prev.game_time if self._snap_prev is not None else 0.0
        self._queue(gt, "Q: %s → %s" % (question, ans), "qa", True, "질문")
        return ans

    def ask_smart(self, question):
        """음성/텍스트 질문 → (답변, 출처). LLM 키가 있으면 AI 대화, 없거나 실패하면 규칙 Q&A."""
        ctx = self._last_ctx
        rules = qa.answer(question, ctx) if ctx is not None else "아직 게임 데이터가 없어요. 게임에 들어가면 바로 답할 수 있어요."
        ans, source = rules, "규칙"
        if self.llm is not None and getattr(self.llm, "enabled", False):
            from . import llm as llm_mod

            ok, txt = self.llm.ask(question, llm_mod.context_summary(self.last_update))
            if ok and txt:
                ans, source = txt, "AI"
            else:
                source = "규칙(AI 실패: %s)" % txt
        gt = self._snap_prev.game_time if self._snap_prev is not None else 0.0
        self._queue(gt, "Q: %s → %s" % (question, ans), "qa", True, "질문")
        return ans, source

    def set_tier_service(self, svc):
        self.tier_service = svc
        self._tier_requested = False

    def set_tier_texts(self, mine, enemy):
        self._tier_result = (mine or "", enemy or "")

    # ------------------------------------------------------------ 메인
    def on_snapshot(self, raw: dict, now=None) -> CoachUpdate:
        snap = parse_snapshot(raw, self.data)
        lic = self._license_status()
        upd = CoachUpdate(connected=True, snap=snap, game_time=snap.game_time, license=lic, locked=not lic.get("full_access", True))

        # 새 게임 감지(게임 시간이 뒤로 크게 점프)
        if self._snap_prev is not None and snap.game_time < self._snap_prev.game_time - 30:
            self.reset_game_state()
            upd.alerts = []
            self._snap_prev = None

        if not is_summoners_rift(snap) or snap.me is None:
            upd.message = "소환사의 협곡 게임이 아닙니다 (모드: %s)" % (snap.game_mode or "알 수 없음")
            self._snap_prev = snap
            self.last_update = upd
            return upd

        gt = snap.game_time
        me = snap.me
        opp = snap.opp
        role = me.position or (opp.position if opp is not None and snap.opp_inferred else "")
        my_cls = self.data.classify(me.champion)
        opp_cls = self.data.classify(opp.champion) if opp is not None else None

        # ---------- 게임 시작 브리핑
        if not self.game_started:
            self.game_started = True
            brief = tips.opening_brief(my_cls.ko, opp_cls.ko if opp_cls else "", role, snap.opp_inferred)
            self._queue(gt, brief + " — " + tips.lane_stance(my_cls, role, opp_cls), "info", True, "시작")
            if not self._tier_requested:
                self._start_tier_lookup(snap)

        # ---------- 오브젝트 타이머 + 알림
        timers = self.obj.update(snap)
        self._handle_objective_events(snap, timers)

        # ---------- 골드 / 싸움 판단
        gd = gold_mod.lane_gold_diff(snap)
        team_gd = gold_mod.team_gold_diff(snap)
        gank_rem = self.gank_remaining(gt)
        if self._gank_active and gank_rem <= 0:
            self._gank_active = False
            self._queue(gt, "갱 주의 시간 종료 — 다시 교환 가능", "info", False, "정글러")

        if lic.get("full_access", True):
            lane_ctx = fight.LaneContext(
                game_time=gt, my_dead=me.is_dead, my_respawn=me.respawn_timer,
                hp_pct=snap.hp_pct, mana_pct=snap.mana_pct, has_mana=snap.has_mana,
                my_level=snap.level, opp_level=opp.level if opp is not None else snap.level,
                level_diff=(snap.level - opp.level) if opp is not None else 0,
                gold_diff=gd.diff if gd is not None else 0,
                cs_diff=(me.cs - opp.cs) if opp is not None else 0,
                opp_dead=opp.is_dead if opp is not None else False,
                opp_respawn=opp.respawn_timer if opp is not None else 0.0,
                gank_remaining=gank_rem, my_class=my_cls,
                opp_class=opp_cls or my_cls, ultimate_level=int(snap.abilities.get("R", 0)),
            )
            lane_call = fight.decide_lane(lane_ctx)

            allies = snap.allies()
            enemies = snap.enemies()
            enemy_dead = [(p.champion_ko, p.respawn_timer) for p in enemies if p.is_dead]
            ally_dead = [(p.champion_ko, p.respawn_timer) for p in allies if p.is_dead]
            focus = focus_objective(timers)
            dcounts = self.obj.team_dragon_counts()
            soul_mine = dcounts.get(snap.team, 0) == config.SOUL_DRAGONS - 1 and self.obj.team_dragon_counts().get(snap.team, 0) < config.SOUL_DRAGONS
            soul_enemy = dcounts.get(snap.enemy_team, 0) == config.SOUL_DRAGONS - 1
            team_ctx = fight.TeamContext(
                game_time=gt, my_dead=me.is_dead, my_respawn=me.respawn_timer,
                hp_pct=snap.hp_pct, mana_pct=snap.mana_pct, has_mana=snap.has_mana,
                my_alive=sum(1 for p in allies if not p.is_dead),
                enemy_alive=sum(1 for p in enemies if not p.is_dead),
                enemy_dead=enemy_dead, ally_dead=ally_dead, team_gold_diff=team_gd,
                objective=focus, soul_point_mine=soul_mine, soul_point_enemy=soul_enemy, my_class=my_cls,
            )
            team_call = fight.decide_teamfight(team_ctx)
            self._handle_call_change("lane", "라인전", lane_call, gt)
            self._handle_call_change("team", "한타", team_call, gt)
        else:
            lane_call = fight.FightCall("NEUTRAL", "무료 체험이 종료되었습니다 — 라이선스 키를 입력하세요")
            team_call = fight.FightCall("NEUTRAL", "무료 체험이 종료되었습니다 — 라이선스 키를 입력하세요")

        # ---------- 아이템: 적 핵심 아이템 완성 / 내 구매 타이밍 / 빌드 추천
        build = items_build.recommend_build(
            self.data, my_cls, [self.data.classify(e.champion) for e in snap.enemies()], [it.item_id for it in me.items]
        )
        self._handle_enemy_items(snap, gt)
        self._handle_my_items(snap, gt, build)

        # ---------- 와드 / CS / 사망 알림
        self._handle_ward(snap, gt)
        self._handle_cs(snap, gt, gd)
        self._handle_death(snap, gt, me)

        # ---------- 팁 / 스탠스 / 상성
        tip = tips.pick_tip(role, gt, int(gt // 25))
        lane_st = tips.lane_stance(my_cls, role, opp_cls)
        team_st = tips.team_stance(my_cls)
        counter_text = ""
        if opp_cls is not None and opp_cls.id:
            c = self.data.counter_for(opp_cls.id)
            if c["picks"]:
                counter_text = "상대 %s 카운터 픽: %s — %s (일반 상식 기반, 승률 통계 아님)" % (
                    opp_cls.ko, ", ".join(ko for _, ko in c["picks"][:4]), c["why"]
                )

        # ---------- Q&A 컨텍스트 저장
        self._last_ctx = qa.QAContext(
            game_time=gt, lane_call=lane_call, team_call=team_call, gold=gd, objectives=timers,
            build=build, gank_remaining=gank_rem, hp_pct=snap.hp_pct, mana_pct=snap.mana_pct,
            has_mana=snap.has_mana, current_gold=snap.current_gold, cs_diff=(me.cs - opp.cs) if opp is not None else 0,
            role=role, my_cls=my_cls, opp_cls=opp_cls, lane_stance_text=lane_st, team_stance_text=team_st,
            data=self.data,
        )

        # ---------- 업데이트 구성
        upd.lane_call = lane_call
        upd.team_call = team_call
        upd.gold = gd
        upd.team_gold_diff = team_gd
        upd.objectives = timers
        upd.build = build
        upd.tip = tip
        upd.lane_stance = lane_st
        upd.team_stance = team_st
        upd.counter_text = counter_text
        upd.gank_remaining = gank_rem
        upd.tier_mine, upd.tier_enemy = self._tier_result

        alerts = list(self._pending)
        self._pending = []
        upd.alerts = alerts

        # 음성: 알림 중 speak=True인 것 (잠금 상태면 말하지 않음)
        if not upd.locked:
            for a in alerts:
                if a.speak:
                    self._say(alerts, a.text, gt)

        self._snap_prev = snap
        self._last_lane_call = lane_call
        self._last_team_call = team_call
        self._last_build = build
        self._last_gold = gd
        self._last_timers = timers
        self.last_update = upd
        return upd

    # ------------------------------------------------------------ 오브젝트
    def _handle_objective_events(self, snap, timers):
        gt = snap.game_time
        # 1) 스폰 임박/스폰 알림
        for t in timers:
            if t.key not in ("dragon", "baron", "herald", "grubs"):
                continue
            if t.status == "upcoming" and t.seconds_to_spawn is not None:
                for th in config.OBJECTIVE_WARN_SECS:
                    key = ("warn%d" % th, t.key, round(t.spawn_time or 0))
                    if t.seconds_to_spawn <= th and key not in self._announced:
                        self._announced.add(key)
                        # 너무 늦게 잡은 경우(이미 30초 미만)는 60초 알림 생략
                        if th == 60 and t.seconds_to_spawn <= 30 and ("warn30", t.key, round(t.spawn_time or 0)) not in self._announced:
                            pass
                        speak = th == 30 or t.key == "baron"
                        self._queue(gt, "%s %d초 전" % (t.name_ko, int(t.seconds_to_spawn)), "objective", speak, "오브젝트")
            if t.status == "spawned" and t.fresh:
                key = ("spawn", t.key, round(t.spawn_time or 0))
                if key not in self._announced:
                    self._announced.add(key)
                    # 처음 관측한 시점이 이미 스폰 후 한참이면(중간 합류) 알리지 않음
                    if (t.seconds_to_spawn or 0) >= -8:
                        self._queue(gt, "%s 스폰!" % t.name_ko, "objective", True, "오브젝트")
        # 2) 처치 이벤트
        dk = self.obj.dragon_kills
        if len(dk) > self._prev_dragon_n:
            for k in dk[self._prev_dragon_n:]:
                name = DRAGON_KO.get(k.get("type", ""), "드래곤")
                who = "우리 팀" if k.get("team") == snap.team else ("적 팀" if k.get("team") else "누군가")
                speak = k.get("type") == "Elder"
                nxt = config.ELDER_RESPAWN if k.get("type") == "Elder" else config.DRAGON_RESPAWN
                self._queue(gt, "%s %s 처치 — 다음 %s" % (who, name, config.fmt_time(nxt) + " 후"), "objective", speak, "오브젝트")
            self._prev_dragon_n = len(dk)
        hk = self.obj.herald_kills
        if len(hk) > self._prev_herald_n:
            for k in hk[self._prev_herald_n:]:
                who = "우리 팀" if k.get("team") == snap.team else "적 팀"
                self._queue(gt, "%s 전령 처치" % who, "objective", False, "오브젝트")
            self._prev_herald_n = len(hk)
        bk = self.obj.baron_kills
        if len(bk) > self._prev_baron_n:
            for k in bk[self._prev_baron_n:]:
                who = "우리 팀" if k.get("team") == snap.team else "적 팀"
                self._queue(gt, "%s 바론 획득 — %s 후 리스폰" % (who, config.fmt_time(config.BARON_RESPAWN)), "objective", True, "오브젝트")
            self._prev_baron_n = len(bk)

    # ------------------------------------------------------------ 싸움 판단 변화
    def _handle_call_change(self, key, label, call, gt):
        prev = self._call_prev[key]
        if call.kind == prev:
            return
        self._call_prev[key] = call.kind
        if call.kind not in ("FIGHT", "HOLD", "SETUP"):
            return
        # 알림(토스트) — 같은 판단이 12초 안에 깜빡이면 생략
        if gt - self._call_alerted_at[key] >= 12.0:
            self._call_alerted_at[key] = gt
            self._queue(gt, "[%s %s] %s — %s" % (label, call.numbers, call.label, call.reason), "fight", False, label)
        # 음성 — 중심 구도(14분 전 라인전, 이후 한타)만, 25초 간격
        primary = "lane" if gt < 14 * 60 else "team"
        if key == primary and gt - self._call_spoken_at[key] >= config.FIGHT_SPEAK_COOLDOWN:
            self._call_spoken_at[key] = gt
            self._queue(gt, "%s: %s" % (call.label, call.reason), "fight", True, label)

    # ------------------------------------------------------------ 아이템
    def _completed_ids(self, items):
        return set(it.item_id for it in items if self.data.is_completed_item(it.item_id))

    def _handle_enemy_items(self, snap, gt):
        for p in snap.enemies():
            pid = p.riot_id or p.summoner_name or p.champion_ko
            cur = self._completed_ids(p.items)
            prev = self._prev_enemy_items.get(pid)
            if prev is None:
                self._prev_enemy_items[pid] = cur
                continue
            new = cur - prev
            if new:
                for iid in new:
                    info = self.data.sr_completed.get(iid, {})
                    name = info.get("name", iid)
                    is_opp = snap.opp is not None and p is snap.opp
                    who = "상대 라이너 " if is_opp else "적 "
                    self._queue(gt, "%s%s — '%s' 완성! 파워스파이크 주의" % (who, p.champion_ko, name), "item", is_opp, "아이템")
            self._prev_enemy_items[pid] = cur

    def _handle_my_items(self, snap, gt, build):
        me = snap.me
        cur = self._completed_ids(me.items)
        new = cur - self._prev_my_items
        if new and self._prev_my_items:
            for iid in new:
                info = self.data.sr_completed.get(iid, {})
                self._queue(gt, "내 아이템 완성: %s" % info.get("name", iid), "item", False, "아이템")
        self._prev_my_items = cur
        nxt = build.next_item
        if nxt is not None:
            if snap.current_gold >= nxt.cost:
                if nxt.item_id not in self._afford_alerted:
                    self._afford_alerted.add(nxt.item_id)
                    self._queue(gt, "보유 골드 %d — '%s'(%d) 살 수 있음 (리콜해서 구매)" % (
                        int(snap.current_gold), nxt.name, nxt.cost), "item", False, "아이템")
            else:
                self._afford_alerted.discard(nxt.item_id)

    # ------------------------------------------------------------ 와드 / CS / 사망
    def _handle_ward(self, snap, gt):
        if gt < 90:
            return
        if self._last_ward_remind is None:
            self._last_ward_remind = gt - config.WARD_REMIND_INTERVAL + 20
        if gt - self._last_ward_remind >= config.WARD_REMIND_INTERVAL:
            self._last_ward_remind = gt
            self._queue(gt, "와드 갱신할 시간 — 강가/드래곤 핏", "ward", False, "와드")

    def _handle_cs(self, snap, gt, gd):
        if gd is None or gt < 300:
            return
        if abs(gd.cs_diff) >= config.CS_WARN_BEHIND and gt - self._last_cs_alert >= config.CS_WARN_COOLDOWN:
            self._last_cs_alert = gt
            if gd.cs_diff < 0:
                self._queue(gt, "CS가 상대보다 %d개 뒤짐 — 라스트힛 집중" % (-gd.cs_diff), "info", False, "CS")
            else:
                self._queue(gt, "CS가 상대보다 %d개 앞섬 — 이대로 유지" % gd.cs_diff, "info", False, "CS")

    def _handle_death(self, snap, gt, me):
        if me.is_dead and not self._me_dead_prev:
            self._queue(gt, "나 사망 — 부활 %d초" % int(me.respawn_timer), "info", True, "사망")
        elif not me.is_dead and self._me_dead_prev:
            self._queue(gt, "부활 완료 — 라인 복귀", "info", True, "부활")
        self._me_dead_prev = me.is_dead

    # ------------------------------------------------------------ 티어 조회(백그라운드)
    def _start_tier_lookup(self, snap):
        self._tier_requested = True
        svc = self.tier_service
        if svc is None or not getattr(svc, "has_key", False):
            self._tier_result = (
                "티어 정보 — Riot API 키가 필요합니다 (설정에서 입력)",
                "티어 정보 — Riot API 키가 필요합니다 (설정에서 입력)",
            )
            return

        def _work():
            try:
                mine = svc.lookup_players(
                    [{"game_name": p.game_name, "tag_line": p.tag_line} for p in snap.allies()]
                )
                theirs = svc.lookup_players(
                    [{"game_name": p.game_name, "tag_line": p.tag_line} for p in snap.enemies()]
                )
                self._tier_result = ("우리 팀 · " + mine.text, "적 팀 · " + theirs.text)
            except Exception as exc:  # noqa: BLE001
                self._tier_result = ("티어 조회 오류: %s" % exc, "티어 조회 오류: %s" % exc)

        self._tier_thread = threading.Thread(target=_work, daemon=True)
        self._tier_thread.start()
