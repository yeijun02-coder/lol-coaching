# -*- coding: utf-8 -*-
"""'지금 싸워라 / 지금은 참아라' 판단 (규칙 기반).

두 가지 구도를 구분해서 판단한다.
  1) 라인전 교환·킬각 (1:1)  -> decide_lane()
  2) 한타 구도 (팀 단위 5:5) -> decide_teamfight()

읽을 수 있는 값만 쓴다(Live Client Data):
  내 체력/마나/보유 골드/레벨/스탯(activePlayer.championStats)
  양 팀 레벨·CS·KDA·아이템·사망 여부·부활 시간(allPlayers)
  오브젝트 킬 이벤트(events)
  수동 표시(적 정글러 포착)
읽을 수 없는 값(적 현재 체력·마나, 위치, 스킬 쿨다운)은 판단에 쓰지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .champdata import ChampClass

LABEL = {
    "FIGHT": "싸워라",
    "HOLD": "참아라",
    "SETUP": "모여라",
    "NEUTRAL": "관망",
    "DEAD": "부활 대기",
}
TONE = {   # UI 색상 키
    "FIGHT": "green",
    "HOLD": "red",
    "SETUP": "amber",
    "NEUTRAL": "gray",
    "DEAD": "gray",
}


@dataclass
class FightCall:
    kind: str = "NEUTRAL"          # FIGHT | HOLD | SETUP | NEUTRAL | DEAD
    reason: str = ""               # 한 줄 이유
    numbers: str = ""              # "1:1", "5:5", "5:4" 등
    facts: List[str] = field(default_factory=list)   # 근거가 된 읽힌 값들

    @property
    def label(self):
        return LABEL.get(self.kind, self.kind)

    @property
    def tone(self):
        return TONE.get(self.kind, "gray")

    @property
    def speak(self):
        return self.kind in ("FIGHT", "HOLD", "SETUP")


@dataclass
class LaneContext:
    game_time: float = 0.0
    my_dead: bool = False
    my_respawn: float = 0.0
    hp_pct: float = 1.0
    mana_pct: float = 1.0
    has_mana: bool = True
    my_level: int = 1
    opp_level: int = 1
    level_diff: int = 0
    gold_diff: int = 0
    cs_diff: int = 0
    opp_dead: bool = False
    opp_respawn: float = 0.0
    gank_remaining: float = 0.0     # >0 이면 적 정글러 포착 후 갱 주의 창
    my_class: ChampClass = field(default_factory=lambda: ChampClass(id="", ko=""))
    opp_class: ChampClass = field(default_factory=lambda: ChampClass(id="", ko=""))
    ultimate_level: int = 0


@dataclass
class TeamContext:
    game_time: float = 0.0
    my_dead: bool = False
    my_respawn: float = 0.0
    hp_pct: float = 1.0
    mana_pct: float = 1.0
    has_mana: bool = True
    my_alive: int = 5
    enemy_alive: int = 5
    enemy_dead: List = field(default_factory=list)   # [(이름, 부활초)]
    ally_dead: List = field(default_factory=list)    # [(이름, 부활초)]
    team_gold_diff: int = 0
    objective: Optional[object] = None               # ObjectiveTimer (name_ko, seconds_to_spawn, status)
    soul_point_mine: bool = False
    soul_point_enemy: bool = False
    my_class: ChampClass = field(default_factory=lambda: ChampClass(id="", ko=""))


def _pct(x):
    return int(round(max(0.0, min(1.0, x)) * 100))


# --------------------------------------------------------------------------- 라인전
def decide_lane(c: LaneContext) -> FightCall:
    facts = [
        "내 체력 %d%%" % _pct(c.hp_pct),
        ("마나 %d%%" % _pct(c.mana_pct)) if c.has_mana else "마나 없음",
        "레벨 %+d" % c.level_diff,
        "예상 골드 %+d" % c.gold_diff,
    ]
    numbers = "1:1"

    if c.my_dead:
        return FightCall("DEAD", "내가 사망 — 부활 %d초 후" % int(c.my_respawn), numbers, facts)

    # 1) 상대 라이너가 죽어 있다 → 자유 파밍/압박
    if c.opp_dead and c.opp_respawn > 0:
        return FightCall(
            "FIGHT",
            "상대 라이너 사망(부활 %d초) — 지금 교환/압박해도 된다" % int(c.opp_respawn),
            numbers,
            facts,
        )

    # 2) 적 정글러가 방금 보였다 → 갱 위험
    if c.gank_remaining > 0:
        return FightCall(
            "HOLD",
            "적 정글러 포착 %d초 전 — 갱 위험이니 교환 참아라" % int(config.GANK_WINDOW_SEC - c.gank_remaining),
            numbers,
            facts,
        )

    # 3) 내 체력/마나가 부족
    if c.hp_pct < config.HP_CRITICAL:
        return FightCall("HOLD", "내 체력 %d%% — 사려라(교환 금지)" % _pct(c.hp_pct), numbers, facts)
    if c.has_mana and c.mana_pct < config.MANA_LOW and c.hp_pct < 0.6:
        return FightCall("HOLD", "마나 %d%%·체력 %d%% — 사거리 유지, 사려라" % (_pct(c.mana_pct), _pct(c.hp_pct)), numbers, facts)
    if c.hp_pct < config.HP_LOW:
        return FightCall("HOLD", "내 체력 %d%% — 사리며 CS만 챙겨라" % _pct(c.hp_pct), numbers, facts)

    # 4) 명확한 우위 → 교환해도 된다
    if c.level_diff >= 1 and c.gold_diff >= config.GOLD_AHEAD_FIGHT and c.hp_pct >= config.HP_HIGH:
        extra = " · 궁 있어 킬각" if (c.ultimate_level > 0 and c.my_level >= 6) else ""
        return FightCall(
            "FIGHT",
            "레벨 +%d·예상 골드 +%d·체력 %d%% — 교환 걸어도 된다%s" % (c.level_diff, c.gold_diff, _pct(c.hp_pct), extra),
            numbers,
            facts,
        )
    if c.gold_diff >= config.GOLD_AHEAD_FIGHT and c.hp_pct >= config.HP_HIGH and c.cs_diff >= 0:
        return FightCall(
            "FIGHT",
            "예상 골드 +%d·체력 %d%% 우위 — 짧은 교환 걸어도 된다" % (c.gold_diff, _pct(c.hp_pct)),
            numbers,
            facts,
        )

    # 5) 명확한 열세 → 참아라
    if c.gold_diff <= config.GOLD_BEHIND_HOLD or c.level_diff <= -1:
        return FightCall(
            "HOLD",
            "예상 골드 %+d·레벨 %+d 뒤짐 — 교환 참고 사려라" % (c.gold_diff, c.level_diff),
            numbers,
            facts,
        )

    # 6) 상대 유형별
    if c.opp_class.is_assassin and c.my_class.is_squishy and c.level_diff <= 0:
        return FightCall("HOLD", "상대가 암살자 — 먼저 들어가면 킬각, 사거리 유지하며 사려라", numbers, facts)
    if c.opp_class.ranged and not c.my_class.ranged and c.level_diff <= 0 and c.hp_pct < config.HP_HIGH:
        return FightCall("HOLD", "원거리 견제 상대 — 미니언 뒤에서 사리며 CS만", numbers, facts)

    # 7) 반반 구도
    if c.hp_pct >= config.HP_HIGH and c.level_diff >= 0 and c.gold_diff >= 150 and c.cs_diff >= 0:
        return FightCall("FIGHT", "체력 %d%%·예상 골드 +%d — 짧게 견제 교환 정도는 된다" % (_pct(c.hp_pct), c.gold_diff), numbers, facts)
    return FightCall("HOLD", "반반 구도 — 먼저 들어가지 말고 파밍 위주", numbers, facts)


# --------------------------------------------------------------------------- 한타
def _obj_text(obj):
    if obj is None:
        return None
    return getattr(obj, "name_ko", None) or getattr(obj, "name", "오브젝트")


def decide_teamfight(c: TeamContext) -> FightCall:
    facts = [
        "우리 %d명 / 적 %d명 생존" % (c.my_alive, c.enemy_alive),
        "팀 예상 골드 %+d" % c.team_gold_diff,
        "내 체력 %d%%" % _pct(c.hp_pct),
    ]
    numbers = "%d:%d" % (c.my_alive, c.enemy_alive)
    obj = c.objective
    obj_name = _obj_text(obj) if obj is not None else None
    obj_secs = getattr(obj, "seconds_to_spawn", None) if obj is not None else None
    obj_status = getattr(obj, "status", None) if obj is not None else None

    if c.my_dead:
        return FightCall("DEAD", "내가 사망 — 부활 %d초 후 합류" % int(c.my_respawn), numbers, facts)

    imminent = obj is not None and obj_status == "upcoming" and obj_secs is not None and 0 <= obj_secs <= config.OBJECTIVE_APPROACH_SEC
    up_now = bool(obj is not None and getattr(obj, "fresh", False))

    # 1) 오브젝트 임박(45초 이내)
    if imminent:
        if c.my_alive < c.enemy_alive:
            return FightCall(
                "HOLD",
                "%s %d초 전 · 인원 %d:%d 열세 — 오브젝트는 포기하고 파밍/시야" % (obj_name, int(obj_secs), c.my_alive, c.enemy_alive),
                numbers,
                facts,
            )
        if c.my_alive > c.enemy_alive:
            return FightCall(
                "FIGHT",
                "%s %d초 전 · 인원 %d:%d 우세 — 모여서 싸워도 된다" % (obj_name, int(obj_secs), c.my_alive, c.enemy_alive),
                numbers,
                facts,
            )
        if c.hp_pct < config.HP_LOW:
            return FightCall(
                "HOLD",
                "%s %d초 전이지만 내 체력 %d%% — 먼저 회복하고 늦게 합류" % (obj_name, int(obj_secs), _pct(c.hp_pct)),
                numbers,
                facts,
            )
        return FightCall(
            "SETUP",
            "%s %d초 전 — 모여서 시야 잡고 자리 잡아라 (%d:%d)" % (obj_name, int(obj_secs), c.my_alive, c.enemy_alive),
            numbers,
            facts,
        )

    # 2) 적이 죽어 있다 → 수적 우세로 싸움 걸기
    big_dead = [(n, r) for (n, r) in c.enemy_dead if r >= config.DEAD_RESPAWN_SIGNIFICANT]
    if big_dead and c.my_alive > c.enemy_alive:
        name, resp = max(big_dead, key=lambda x: x[1])
        tail = " · 지금 오브젝트/타워를 챙겨라" if (obj_name and (up_now or (obj_secs is not None and obj_secs <= 90))) else ""
        return FightCall(
            "FIGHT",
            "적 %d명 사망(부활 %d초) · %d:%d — 지금 싸움 걸어도 된다%s" % (len(big_dead), int(resp), c.my_alive, c.enemy_alive, tail),
            numbers,
            facts,
        )

    # 3) 아군이 빠져 있다 → 싸우지 마라
    ally_gone = [(n, r) for (n, r) in c.ally_dead if r >= 8]
    if ally_gone:
        name, resp = max(ally_gone, key=lambda x: x[1])
        return FightCall(
            "HOLD",
            "아군 %d명 부활 전(최대 %d초) — 지금은 싸우지 마라" % (len(ally_gone), int(resp)),
            numbers,
            facts,
        )

    # 4) 오브젝트가 지금 떠 있다
    if up_now:
        if c.my_alive >= c.enemy_alive and c.hp_pct >= 0.5:
            return FightCall(
                "FIGHT",
                "%s 스폰 중 · %d:%d — 먼저 자리 잡았으면 싸워도 된다" % (obj_name, c.my_alive, c.enemy_alive),
                numbers,
                facts,
            )
        return FightCall(
            "HOLD",
            "%s 스폰 중이지만 인원/체력이 불리(%d:%d, 내 체력 %d%%) — 억지로 싸우지 마라" % (obj_name, c.my_alive, c.enemy_alive, _pct(c.hp_pct)),
            numbers,
            facts,
        )

    # 5) 내 체력이 낮다
    if c.hp_pct < config.HP_LOW:
        return FightCall("HOLD", "내 체력 %d%% — 먼저 귀환/회복, 한타 보류" % _pct(c.hp_pct), numbers, facts)

    # 6) 5:5 팀 골드 비교 (라인전 단계인 10분 전에는 팀 골드로 한타 판단을 하지 않음)
    if c.game_time >= 600 and c.team_gold_diff >= config.TEAM_GOLD_FIGHT:
        extra = " (용 영혼 포인트)" if c.soul_point_mine else ""
        return FightCall("FIGHT", "팀 예상 골드 +%d 우세 — 5:5 한타 싸워도 된다%s" % (c.team_gold_diff, extra), numbers, facts)
    if c.game_time >= 600 and c.team_gold_diff <= config.TEAM_GOLD_HOLD:
        return FightCall("HOLD", "팀 예상 골드 %+d 뒤짐 — 5:5 한타 피하고 파밍/시야" % c.team_gold_diff, numbers, facts)

    # 7) 기본: 관망(참아라)
    return FightCall("HOLD", "한타 각은 아니다 — 파밍·시야 작업, 먼저 들어가지 마라", numbers, facts)


def combine_voice_text(lane: FightCall, team: FightCall, game_time: float):
    """음성으로 읽을 짧은 문장(어느 구도가 중심인지에 따라 하나만)."""
    lane_phase = game_time < 14 * 60
    main, sub = (lane, team) if lane_phase else (team, lane)
    if main.kind in ("DEAD", "NEUTRAL"):
        if sub.kind in ("FIGHT", "HOLD", "SETUP"):
            main = sub
        else:
            return ""
    return main.reason
