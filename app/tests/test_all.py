# -*- coding: utf-8 -*-
"""라인코치 단위/통합 테스트 (표준 라이브러리 unittest만 사용).

실행:  python -m unittest discover -s tests -v     (또는  python tests/test_all.py)
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from coach import config, fight, gold, items_build, llm, qa, tips  # noqa: E402
from coach.auth import AuthManager, SupabaseAuth, SupabaseError, hash_password, verify_password  # noqa: E402
from coach.champdata import ChampData  # noqa: E402
from coach.coach_engine import CoachEngine  # noqa: E402
from coach.license import LicenseManager, gumroad_verify  # noqa: E402
from coach.lcu import parse_champ_select  # noqa: E402
from coach.mock_source import demo_frames, demo_raw, load_replay_frames  # noqa: E402
from coach.model import parse_snapshot  # noqa: E402
from coach.objectives import ObjectiveTimer, ObjectiveTracker, focus_objective  # noqa: E402
from coach.tier_lookup import TeamTierSummary, TierService, estimate_score  # noqa: E402
from coach.tts import NullTTS  # noqa: E402
from coach.ui_headless import run_mock_headless  # noqa: E402
from coach.voice import VoiceListener  # noqa: E402


def _tmpdir():
    d = tempfile.mkdtemp(prefix="linecoach_test_")
    return d


# ====================================================================== 데이터/분류
class TestChampData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()

    def test_resolve_names(self):
        d = self.data
        self.assertEqual(d.resolve("아리"), "Ahri")
        self.assertEqual(d.resolve("ahri"), "Ahri")
        self.assertEqual(d.resolve("제드"), "Zed")
        self.assertEqual(d.resolve("103"), "Ahri")          # 숫자 key
        self.assertEqual(d.resolve("다리우스"), "Darius")
        self.assertIsNone(d.resolve("없는챔프"))
        self.assertIsNone(d.resolve(""))

    def test_classify(self):
        d = self.data
        ahri = d.classify("Ahri")
        self.assertEqual(ahri.damage, "AP")
        self.assertTrue(ahri.ranged)
        self.assertTrue(ahri.is_squishy)
        self.assertEqual(ahri.primary_class, "mage")
        garen = d.classify("Garen")
        self.assertEqual(garen.damage, "AD")
        self.assertFalse(garen.ranged)
        self.assertEqual(garen.primary_class, "fighter")
        zed = d.classify("Zed")
        self.assertTrue(zed.is_assassin)
        self.assertFalse(zed.ranged)
        thresh = d.classify("Thresh")
        self.assertEqual(thresh.primary_class, "support")
        malph = d.classify("Malphite")
        self.assertTrue(malph.is_tank)
        self.assertEqual(malph.primary_class, "tank")

    def test_counters(self):
        d = self.data
        c = d.counter_for("Darius")
        self.assertEqual(c["source"], "specific")
        self.assertIn("Quinn", [p for p, _ in c["picks"]])
        self.assertTrue(c["why"])
        # 표에 없는 챔프는 태그 규칙으로 폴백
        c2 = d.counter_for("Skarner")
        self.assertIn(c2["source"], ("tag", None))
        self.assertEqual(d.counter_for("없음")["picks"], [])

    def test_items_loaded(self):
        self.assertIn("3143", self.data.items)            # 란두인
        self.assertEqual(self.data.items["3143"]["name"], "란두인의 예언")
        self.assertTrue(self.data.is_completed_item("3143"))
        self.assertGreater(len(self.data.sr_completed), 50)
        self.assertEqual(self.data.version[:2], "16")


# ====================================================================== 파싱
class TestModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()

    def test_official_sample(self):
        path = os.path.join(config.FIXTURES_DIR, "liveclientdata_sample.json")
        raw = json.load(open(path, encoding="utf-8-sig"))
        snap = parse_snapshot(raw, self.data)
        self.assertIsNotNone(snap.me)
        self.assertEqual(snap.me.champion, "Annie")
        self.assertEqual(snap.me.team, "ORDER")
        self.assertEqual(snap.game_time, 0.0)
        self.assertEqual(snap.max_hp, 0.0)

    def test_demo_parse(self):
        snap = parse_snapshot(demo_raw(120, self.data), self.data)
        self.assertEqual(snap.me.champion, "Ahri")
        self.assertEqual(snap.me.position, "MIDDLE")
        self.assertIsNotNone(snap.opp)
        self.assertEqual(snap.opp.champion, "Zed")
        self.assertFalse(snap.opp_inferred)
        self.assertEqual(snap.me.riot_id, "데모유저#KR1")
        self.assertAlmostEqual(snap.game_time, 120.0)
        self.assertEqual(len(snap.allies()), 5)
        self.assertEqual(len(snap.enemies()), 5)
        self.assertTrue(snap.has_mana)

    def test_opponent_inferred_when_positions_missing(self):
        raw = demo_raw(60, self.data)
        for p in raw["allPlayers"]:
            p["position"] = ""
        snap = parse_snapshot(raw, self.data)
        self.assertIsNotNone(snap.opp)
        self.assertTrue(snap.opp_inferred)

    def test_korean_localized_champion_name(self):
        raw = demo_raw(60, self.data)
        for p in raw["allPlayers"]:
            if p["rawChampionName"].endswith("_Zed"):
                p["championName"] = "제드"
        snap = parse_snapshot(raw, self.data)
        self.assertEqual(snap.opp.champion, "Zed")


# ====================================================================== 골드
class TestGold(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()

    def test_lane_gold_diff_demo(self):
        snap = parse_snapshot(demo_raw(120, self.data), self.data)
        gd = gold.lane_gold_diff(snap)
        self.assertIsNotNone(gd)
        self.assertEqual(gd.diff, gd.my_est - gd.opp_est)
        self.assertGreater(gd.diff, 0)
        self.assertIn("예상·오차 ±", gd.summary)
        self.assertIn("CS +", gd.summary)
        self.assertGreaterEqual(gd.my_est, int(snap.current_gold))

    def test_item_value_counts_consumables(self):
        snap = parse_snapshot(demo_raw(10, self.data), self.data)
        me = snap.me
        # 도란의 반지(400) + 체력 물약 1개(50) → 450
        self.assertEqual(gold.item_value(me.items), 450)

    def test_no_opp_returns_none(self):
        raw = demo_raw(10, self.data)
        raw["allPlayers"] = [p for p in raw["allPlayers"] if p["team"] == "ORDER"] + [
            dict(p, position="TOP") for p in raw["allPlayers"] if p["team"] == "CHAOS"
        ]
        snap = parse_snapshot(raw, self.data)
        snap.opp = None
        self.assertIsNone(gold.lane_gold_diff(snap))


# ====================================================================== 싸움 판단
class TestLaneDecision(unittest.TestCase):
    def _ctx(self, **kw):
        base = dict(game_time=120, hp_pct=0.8, mana_pct=0.7, has_mana=True, my_level=5, opp_level=5,
                    level_diff=0, gold_diff=0, cs_diff=0, opp_dead=False, opp_respawn=0.0, gank_remaining=0.0,
                    my_class=ChampData().classify("Ahri"), opp_class=ChampData().classify("Zed"))
        base.update(kw)
        return fight.LaneContext(**base)

    def test_ahead_is_fight(self):
        c = fight.decide_lane(self._ctx(level_diff=1, gold_diff=450, hp_pct=0.8))
        self.assertEqual(c.kind, "FIGHT")
        self.assertEqual(c.label, "싸워라")
        self.assertEqual(c.numbers, "1:1")

    def test_low_hp_is_hold(self):
        self.assertEqual(fight.decide_lane(self._ctx(hp_pct=0.3)).kind, "HOLD")

    def test_low_mana_is_hold(self):
        self.assertEqual(fight.decide_lane(self._ctx(mana_pct=0.15, hp_pct=0.5)).kind, "HOLD")

    def test_gank_risk_is_hold(self):
        c = fight.decide_lane(self._ctx(level_diff=1, gold_diff=500, gank_remaining=20))
        self.assertEqual(c.kind, "HOLD")
        self.assertIn("정글러", c.reason)

    def test_opp_dead_is_fight(self):
        c = fight.decide_lane(self._ctx(opp_dead=True, opp_respawn=15, hp_pct=0.5))
        self.assertEqual(c.kind, "FIGHT")
        self.assertIn("사망", c.reason)

    def test_behind_is_hold(self):
        self.assertEqual(fight.decide_lane(self._ctx(gold_diff=-700)).kind, "HOLD")
        self.assertEqual(fight.decide_lane(self._ctx(level_diff=-1)).kind, "HOLD")

    def test_assassin_vs_squishy_is_hold(self):
        c = fight.decide_lane(self._ctx())
        self.assertEqual(c.kind, "HOLD")
        self.assertIn("암살자", c.reason)

    def test_dead_is_dead(self):
        self.assertEqual(fight.decide_lane(self._ctx(my_dead=True, my_respawn=12)).kind, "DEAD")

    def test_balanced_is_hold(self):
        c = fight.decide_lane(self._ctx(my_class=ChampData().classify("Garen"), opp_class=ChampData().classify("Darius"), level_diff=1, gold_diff=200, hp_pct=0.85))
        self.assertIn(c.kind, ("FIGHT", "HOLD"))
        c2 = fight.decide_lane(self._ctx(my_class=ChampData().classify("Garen"), opp_class=ChampData().classify("Darius"), level_diff=0, gold_diff=50, hp_pct=0.85))
        self.assertEqual(c2.kind, "HOLD")


class TestTeamDecision(unittest.TestCase):
    def _ctx(self, **kw):
        base = dict(game_time=900, hp_pct=0.8, mana_pct=0.7, has_mana=True, my_alive=5, enemy_alive=5,
                    enemy_dead=[], ally_dead=[], team_gold_diff=0, objective=None,
                    my_class=ChampData().classify("Ahri"))
        base.update(kw)
        return fight.TeamContext(**base)

    def test_objective_soon_equal_is_setup(self):
        obj = ObjectiveTimer("dragon", "드래곤", "upcoming", 930, 30, "", 1)
        c = fight.decide_teamfight(self._ctx(objective=obj))
        self.assertEqual(c.kind, "SETUP")
        self.assertIn("모여", c.reason)

    def test_objective_soon_with_number_advantage_is_fight(self):
        obj = ObjectiveTimer("dragon", "드래곤", "upcoming", 930, 30, "", 1)
        c = fight.decide_teamfight(self._ctx(objective=obj, my_alive=5, enemy_alive=4, enemy_dead=[("제드", 18)]))
        self.assertEqual(c.kind, "FIGHT")

    def test_objective_soon_with_number_disadvantage_is_hold(self):
        obj = ObjectiveTimer("baron", "바론", "upcoming", 930, 30, "", 3)
        c = fight.decide_teamfight(self._ctx(objective=obj, my_alive=4, enemy_alive=5, ally_dead=[("징크스", 25)]))
        self.assertEqual(c.kind, "HOLD")
        self.assertIn("포기", c.reason)

    def test_enemy_dead_is_fight(self):
        c = fight.decide_teamfight(self._ctx(enemy_dead=[("케이틀린", 22)], enemy_alive=4))
        self.assertEqual(c.kind, "FIGHT")
        self.assertEqual(c.numbers, "5:4")

    def test_ally_dead_is_hold(self):
        c = fight.decide_teamfight(self._ctx(ally_dead=[("징크스", 20)], my_alive=4))
        self.assertEqual(c.kind, "HOLD")
        self.assertIn("부활", c.reason)

    def test_team_gold_lead_is_fight_after_10min(self):
        c = fight.decide_teamfight(self._ctx(team_gold_diff=2500, game_time=900))
        self.assertEqual(c.kind, "FIGHT")
        c_early = fight.decide_teamfight(self._ctx(team_gold_diff=2500, game_time=300))
        self.assertEqual(c_early.kind, "HOLD")

    def test_team_gold_deficit_is_hold(self):
        c = fight.decide_teamfight(self._ctx(team_gold_diff=-2500))
        self.assertEqual(c.kind, "HOLD")

    def test_fresh_objective_spawn(self):
        obj = ObjectiveTimer("dragon", "드래곤", "spawned", 1200, -20, "", 1)
        c = fight.decide_teamfight(self._ctx(objective=obj, team_gold_diff=0))
        self.assertEqual(c.kind, "FIGHT")
        self.assertIn("드래곤", c.reason)

    def test_low_hp_is_hold(self):
        c = fight.decide_teamfight(self._ctx(hp_pct=0.3))
        self.assertEqual(c.kind, "HOLD")

    def test_my_dead(self):
        self.assertEqual(fight.decide_teamfight(self._ctx(my_dead=True, my_respawn=10)).kind, "DEAD")

    def test_voice_text(self):
        lane = fight.FightCall("HOLD", "이유1")
        team = fight.FightCall("FIGHT", "이유2")
        self.assertEqual(fight.combine_voice_text(lane, team, 300), "이유1")
        self.assertEqual(fight.combine_voice_text(lane, team, 1000), "이유2")


# ====================================================================== 오브젝트
class TestObjectives(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()

    def test_demo_timeline(self):
        tr = ObjectiveTracker()
        snap = parse_snapshot(demo_raw(300, self.data), self.data)
        timers = {t.key: t for t in tr.update(snap)}
        self.assertEqual(timers["dragon"].status, "spawned")
        self.assertEqual(timers["baron"].status, "upcoming")
        self.assertEqual(timers["herald"].status, "upcoming")
        self.assertEqual(timers["grubs"].status, "upcoming")
        # 드래곤 처치(420) 후 다음 드래곤 720
        for t in (420, 421, 500):
            snap = parse_snapshot(demo_raw(t, self.data), self.data)
            timers = {x.key: x for x in tr.update(snap)}
        self.assertEqual(timers["dragon"].status, "upcoming")
        self.assertAlmostEqual(timers["dragon"].spawn_time, 720, places=1)
        # 1000 전령 처치 후 done
        snap = parse_snapshot(demo_raw(1005, self.data), self.data)
        timers = {x.key: x for x in tr.update(snap)}
        self.assertEqual(timers["herald"].status, "done")
        # 1330 바론 처치 후 1690 리스폰
        snap = parse_snapshot(demo_raw(1335, self.data), self.data)
        timers = {x.key: x for x in tr.update(snap)}
        self.assertEqual(timers["baron"].status, "upcoming")
        self.assertAlmostEqual(timers["baron"].spawn_time, 1330 + 360, places=1)

    def test_soul_into_elder(self):
        tr = ObjectiveTracker()
        snap = parse_snapshot(demo_raw(10, self.data), self.data)
        events = [{"EventName": "DragonKill", "EventTime": t, "DragonType": "Infernal", "KillerName": "데모유저#KR1"}
                  for t in (300, 600, 900, 1200)]
        snap.events = events
        snap.game_time = 1205
        timers = {x.key: x for x in tr.update(snap)}
        self.assertEqual(timers["dragon"].name_ko, "장로 드래곤")
        self.assertAlmostEqual(timers["dragon"].spawn_time, 1200 + 360, places=1)
        self.assertEqual(tr.team_dragon_counts()["ORDER"], 4)

    def test_focus_objective(self):
        soon = ObjectiveTimer("dragon", "드래곤", "upcoming", 900, 20, "", 1)
        far = ObjectiveTimer("baron", "바론", "upcoming", 1500, 620, "", 3)
        old = ObjectiveTimer("grubs", "공허유충", "spawned", 480, -300, "", 0)
        f = focus_objective([soon, far, old])
        self.assertIs(f, soon)


# ====================================================================== 빌드 추천
class TestBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()

    def test_ad_heavy_gives_armor(self):
        data = self.data
        enemies = [data.classify(x) for x in ("Darius", "LeeSin", "Zed", "Caitlyn", "Lux")]
        rec = items_build.recommend_build(data, data.classify("Ahri"), enemies, [])
        self.assertIn("AD 4", rec.summary)
        self.assertTrue(rec.picks)
        self.assertTrue(any(p.kind == "armor" for p in rec.picks))
        self.assertIn("통계", rec.note)

    def test_ap_heavy_and_heal_and_tank(self):
        data = self.data
        enemies = [data.classify(x) for x in ("Vladimir", "Swain", "Zyra", "Sona", "Malphite")]
        rec = items_build.recommend_build(data, data.classify("Garen"), enemies, [])
        kinds = [p.kind for p in rec.picks]
        self.assertTrue(any(k in ("mr", "antiheal", "hybrid") for k in kinds))

    def test_owned_items_excluded(self):
        data = self.data
        enemies = [data.classify(x) for x in ("Darius", "LeeSin", "Zed", "Caitlyn", "Lux")]
        rec = items_build.recommend_build(data, data.classify("Ahri"), enemies, ["3157"])
        for p in rec.picks:
            self.assertNotEqual(p.item_id, "3157")

    def test_cheapest_unowned(self):
        data = self.data
        enemies = [data.classify(x) for x in ("Darius", "LeeSin", "Zed", "Caitlyn", "Lux")]
        rec = items_build.recommend_build(data, data.classify("Ahri"), enemies, [])
        nxt = rec.next_item
        self.assertIsNotNone(nxt)
        cheap = rec.cheapest_unowned(99999)
        self.assertIsNotNone(cheap)
        self.assertIsNone(rec.cheapest_unowned(0))


# ====================================================================== Q&A
class TestQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = ChampData()
        cls.res = run_mock_headless(
            _make_engine(), list(demo_frames(step=5, duration=1300, data=cls.data)), status_every=9999, out=None
        )

    def test_answers_in_demo(self):
        asked = {q: a for _, q, a in self.res.answers}
        self.assertIn("뭐 사요?", asked)
        self.assertIn("존야의 모래시계", asked["뭐 사요?"])
        self.assertIn("정글러", asked["갱 조심해?"])
        self.assertIn("드래곤", asked["용 언제?"])
        self.assertIn("라인전(1:1)", asked["지금 싸워?"])
        self.assertIn("한타", asked["지금 싸워?"])
        self.assertIn("추정", asked["골드 차이?"])
        self.assertIn("자리", asked["어디 서?"])
        self.assertIn("바론", asked["바론 언제?"])
        self.assertIn("추천", asked["상성 픽?"])

    def test_fallback(self):
        ctx = qa.QAContext()
        ans = qa.answer("오늘 날씨 어때", ctx)
        self.assertIn("예:", ans)
        self.assertIn("게임 데이터가 없어", qa.answer("지금 싸워?", ctx))


# ====================================================================== 엔진(목 데모)
def _make_engine(cfg=None, state_dir=None):
    cfg = cfg or config.load_config()
    data = ChampData()
    state_dir = state_dir or _tmpdir()
    lic = LicenseManager(cfg, state_path=os.path.join(state_dir, "license.json"))
    tts = NullTTS(enabled=True, echo=False)
    return CoachEngine(data, tts, lic, cfg)


class TestEngineDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.state_dir = _tmpdir()
        cls.engine = _make_engine(state_dir=cls.state_dir)
        frames = list(demo_frames(step=1, duration=1500, data=cls.engine.data))
        cls.res = run_mock_headless(cls.engine, frames, out=None, status_every=60)

    def test_ticks_and_no_crash(self):
        self.assertEqual(self.res.ticks, 1501)

    def test_briefing(self):
        texts = [a.text for a in self.res.alerts]
        self.assertTrue(any("아리 vs 제드 미드전 시작" in t for t in texts))

    def test_all_alert_kinds(self):
        kinds = {a.kind for a in self.res.alerts}
        for k in ("info", "objective", "fight", "item", "ward", "qa"):
            self.assertIn(k, kinds)

    def test_lane_and_team_calls_variety(self):
        lane_kinds = {k for _, k, _ in self.res.lane_calls}
        team_kinds = {k for _, k, _ in self.res.team_calls}
        self.assertIn("FIGHT", lane_kinds)
        self.assertIn("HOLD", lane_kinds)
        self.assertIn("DEAD", lane_kinds)
        self.assertIn("FIGHT", team_kinds)
        self.assertIn("HOLD", team_kinds)
        self.assertIn("SETUP", team_kinds)

    def test_gold_lines(self):
        self.assertTrue(any("오차 ±500" in s for _, s in self.res.gold_lines))

    def test_power_spike_and_affordable(self):
        texts = [a.text for a in self.res.alerts]
        self.assertTrue(any("파워스파이크" in t for t in texts))
        self.assertTrue(any("살 수 있음" in t for t in texts))
        self.assertTrue(any("적 정글러 포착" in t for t in texts))

    def test_objective_alerts(self):
        texts = [a.text for a in self.res.alerts]
        self.assertTrue(any("드래곤 60초 전" in t for t in texts))
        self.assertTrue(any("드래곤 30초 전" in t for t in texts))
        self.assertTrue(any("드래곤 스폰" in t for t in texts))
        self.assertTrue(any("바론 30초 전" in t or "바론 60초 전" in t for t in texts))
        self.assertTrue(any("전령" in t for t in texts))
        self.assertTrue(any("공허유충" in t for t in texts))

    def test_tts_spoken(self):
        spoken = " ".join(self.res.spoken)
        self.assertIn("싸워라", spoken)
        self.assertIn("참아라", spoken)
        self.assertIn("드래곤 30초 전", spoken)

    def test_combine_voice_only_important(self):
        # 음성으로 말한 알림은 speak=True 인 것만
        self.assertTrue(all(hasattr(a, "speak") for a in self.res.alerts))
        self.assertLess(len(self.res.spoken), len(self.res.alerts))


# ====================================================================== 라이선스
class TestLicense(unittest.TestCase):
    def _now(self, day_offset=0.0):
        base = datetime.datetime(2026, 12, 26, 12, 0, 0)
        return lambda: base + datetime.timedelta(days=day_offset)

    def test_trial_three_days(self):
        d = _tmpdir()
        path = os.path.join(d, "license.json")
        lic = LicenseManager({"trial_days": 3, "product_id": "p1"}, state_path=path, now_fn=self._now(0))
        st = lic.status()
        self.assertEqual(st["state"], "trial")
        self.assertTrue(st["full_access"])
        self.assertEqual(st["trial_label"], "무료 체험 D-3")
        lic2 = LicenseManager({"trial_days": 3, "product_id": "p1"}, state_path=path, now_fn=self._now(1.2))
        self.assertEqual(lic2.status()["trial_label"], "무료 체험 D-2")
        lic3 = LicenseManager({"trial_days": 3, "product_id": "p1"}, state_path=path, now_fn=self._now(3.1))
        st3 = lic3.status()
        self.assertFalse(st3["full_access"])
        self.assertEqual(st3["state"], "trial_expired")

    def test_activate_ok_invalid_offline(self):
        d = _tmpdir()
        path = os.path.join(d, "license.json")
        calls = []

        def fake_ok(pid, key):
            calls.append((pid, key))
            return True, "ok", "확인"

        lic = LicenseManager({"product_id": "p1"}, state_path=path, verify_fn=fake_ok, now_fn=self._now(5))
        ok, msg, off = lic.activate("KEY-123")
        self.assertTrue(ok)
        self.assertEqual(calls, [("p1", "KEY-123")])
        st = lic.status()
        self.assertEqual(st["state"], "licensed")
        self.assertTrue(st["full_access"])
        # 파일에 저장됨
        saved = json.load(open(path, encoding="utf-8"))
        self.assertEqual(saved["license_key"], "KEY-123")

        def fake_invalid(pid, key):
            return False, "invalid", "유효하지 않은 키"

        lic2 = LicenseManager({"product_id": "p1"}, state_path=os.path.join(d, "l2.json"), verify_fn=fake_invalid, now_fn=self._now(5))
        ok, msg, off = lic2.activate("BAD")
        self.assertFalse(ok)
        self.assertFalse(off)

        def fake_offline(pid, key):
            return False, "offline", "인터넷 연결 실패"

        lic3 = LicenseManager({"product_id": "p1"}, state_path=os.path.join(d, "l3.json"), verify_fn=fake_offline, now_fn=self._now(5))
        ok, msg, off = lic3.activate("KEY-OFF")
        self.assertFalse(ok)
        self.assertTrue(off)
        st3 = lic3.status()
        self.assertTrue(st3["full_access"])
        self.assertEqual(st3["state"], "offline_grace")

    def test_verify_with_fake_opener(self):
        class R:
            def __init__(self, doc):
                self.doc = doc

            def read(self):
                return json.dumps(self.doc).encode()

        class O:
            def __init__(self, doc):
                self.doc = doc
                self.req = None

            def open(self, req, timeout=None):
                self.req = req
                return R(self.doc)

        o = O({"success": True, "purchase": {"recurrence": "monthly"}})
        ok, kind, msg = gumroad_verify("pid", "key", opener=o)
        self.assertTrue(ok)
        self.assertIn(b"product_id=pid", o.req.data)
        self.assertIn(b"license_key=key", o.req.data)

        o2 = O({"success": True, "purchase": {"refunded": True}})
        ok, kind, msg = gumroad_verify("pid", "key", opener=o2)
        self.assertFalse(ok)
        self.assertEqual(kind, "invalid")

        o3 = O({"success": False, "message": "That license does not exist for the provided product."})
        ok, kind, msg = gumroad_verify("pid", "key", opener=o3)
        self.assertFalse(ok)

        ok, kind, msg = gumroad_verify("", "key")
        self.assertEqual(kind, "config")


# ====================================================================== 로그인/회원가입 (로컬)
class TestAuthLocal(unittest.TestCase):
    def _mgr(self):
        d = _tmpdir()
        lic = LicenseManager({"trial_days": 3, "product_id": ""}, state_path=os.path.join(d, "license.json"))
        auth = AuthManager(lic, accounts_path=os.path.join(d, "accounts.json"))
        return auth, lic, d

    def test_password_hash(self):
        salt, digest, iters = hash_password("secret1")
        self.assertNotIn("secret1", digest)
        self.assertTrue(verify_password("secret1", salt, digest, iters))
        self.assertFalse(verify_password("wrong", salt, digest, iters))

    def test_signup_validation_and_success(self):
        auth, lic, d = self._mgr()
        self.assertFalse(auth.signup("bad-email", "secret1", "secret1").ok)
        self.assertFalse(auth.signup("a@b.com", "123", "123").ok)
        self.assertFalse(auth.signup("a@b.com", "secret1", "secret2").ok)
        res = auth.signup("a@b.com", "secret1", "secret1", auto_login=True)
        self.assertTrue(res.ok, res.message)
        self.assertTrue(res.full_access)          # 체험 중
        self.assertFalse(auth.signup("a@b.com", "secret1", "secret1").ok)   # 중복
        # 평문 비밀번호가 파일에 없어야 함
        raw = open(os.path.join(d, "accounts.json"), encoding="utf-8").read()
        self.assertNotIn("secret1", raw)
        self.assertIn("a@b.com", raw)
        self.assertTrue(auth.auto_login().ok)

    def test_login_local(self):
        auth, lic, d = self._mgr()
        auth.signup("a@b.com", "secret1", "secret1")
        auth.logout()
        self.assertFalse(auth.login(email="a@b.com", password="wrong").ok)
        res = auth.login(email="a@b.com", password="secret1")
        self.assertTrue(res.ok, res.message)
        self.assertEqual(res.email, "a@b.com")
        self.assertIsNotNone(auth.auto_login())

    def test_login_with_license_key(self):
        auth, lic, d = self._mgr()
        lic.verify_fn = lambda pid, key: (True, "ok", "ok") if key == "GOOD-KEY" else (False, "invalid", "나쁜 키")
        res = auth.login(email="x@y.com", license_key="GOOD-KEY")
        self.assertTrue(res.ok, res.message)
        self.assertEqual(lic.status()["state"], "licensed")
        res2 = auth.login(email="x@y.com", license_key="BAD")
        self.assertFalse(res2.ok)

    def test_trial_start_and_expired(self):
        auth, lic, d = self._mgr()
        res = auth.start_trial()
        self.assertTrue(res.ok)
        self.assertTrue(auth.auto_login().ok)   # trial_started → 다음 실행 자동 진입
        # 4일 뒤
        lic.now_fn = lambda: datetime.datetime.now() + datetime.timedelta(days=4)
        st = lic.status()
        self.assertFalse(st["full_access"])
        self.assertFalse(auth.start_trial().ok)
        self.assertIsNone(auth.auto_login())


# ====================================================================== 로그인/회원가입 (Supabase 모드)
class FakeSupabase:
    """Supabase Auth REST를 흉내내는 fetch 함수."""

    def __init__(self):
        self.users = {}       # email -> password
        self.tokens = {}      # token -> email
        self.calls = []

    def __call__(self, method, path, payload=None, token=None):
        self.calls.append((method, path))
        if path == "/auth/v1/signup":
            email, pw = payload["email"], payload["password"]
            if email in self.users:
                raise SupabaseError("User already registered", 422)
            self.users[email] = pw
            tok = "tok-" + email
            self.tokens[tok] = email
            return {"access_token": tok, "refresh_token": "r-" + email, "user": {"email": email}}
        if path.startswith("/auth/v1/token?grant_type=password"):
            email, pw = payload["email"], payload["password"]
            if self.users.get(email) != pw:
                raise SupabaseError("Invalid login credentials", 400)
            tok = "tok2-" + email
            self.tokens[tok] = email
            return {"access_token": tok, "refresh_token": "r2-" + email, "user": {"email": email}}
        if path == "/auth/v1/user":
            email = self.tokens.get(token)
            if not email:
                raise SupabaseError("invalid token", 401)
            return {"email": email}
        if path == "/auth/v1/logout":
            self.tokens.pop(token, None)
            return {}
        if path.startswith("/auth/v1/token?grant_type=refresh_token"):
            return {"access_token": "tok3", "refresh_token": "r3"}
        raise SupabaseError("unknown path", 404)


class TestAuthSupabase(unittest.TestCase):
    def _mgr(self):
        d = _tmpdir()
        cfg = {"trial_days": 3, "product_id": "", "auth": {"mode": "supabase", "supabase_url": "https://x.supabase.co", "supabase_anon_key": "anon"}}
        lic = LicenseManager(cfg, state_path=os.path.join(d, "license.json"))
        auth = AuthManager(lic, accounts_path=os.path.join(d, "accounts.json"))
        fake = FakeSupabase()
        auth.sb = SupabaseAuth("https://x.supabase.co", "anon", fetch=fake)
        return auth, lic, fake

    def test_server_mode_detected(self):
        auth, lic, fake = self._mgr()
        self.assertTrue(auth.server_mode)
        self.assertEqual(auth.mode, "supabase")

    def test_signup_login_logout(self):
        auth, lic, fake = self._mgr()
        res = auth.signup("s@b.com", "secret1", "secret1")
        self.assertTrue(res.ok, res.message)
        self.assertEqual(lic.state.get("sb_access_token"), "tok-s@b.com")
        self.assertIn(("POST", "/auth/v1/signup"), fake.calls)
        self.assertTrue(auth.auto_login().ok)
        auth.logout()
        self.assertNotIn("sb_access_token", lic.state)
        self.assertIn(("POST", "/auth/v1/logout"), fake.calls)
        bad = auth.login(email="s@b.com", password="nope")
        self.assertFalse(bad.ok)
        self.assertIn("일치하지 않습니다", bad.message)
        good = auth.login(email="s@b.com", password="secret1")
        self.assertTrue(good.ok, good.message)
        self.assertEqual(lic.state.get("sb_access_token"), "tok2-s@b.com")

    def test_signup_duplicate(self):
        auth, lic, fake = self._mgr()
        auth.signup("s@b.com", "secret1", "secret1")
        res = auth.signup("s@b.com", "secret1", "secret1")
        self.assertFalse(res.ok)
        self.assertIn("이미 가입", res.message)

    def test_offline_error(self):
        auth, lic, fake = self._mgr()

        def offline(*a, **k):
            raise SupabaseError("연결 실패", 0)

        auth.sb.fetch = offline
        res = auth.login(email="a@b.com", password="secret1")
        self.assertFalse(res.ok)
        self.assertIn("오프라인", res.message)

    def test_local_fallback_without_supabase(self):
        d = _tmpdir()
        lic = LicenseManager({"trial_days": 3, "auth": {"supabase_url": "", "supabase_anon_key": ""}}, state_path=os.path.join(d, "l.json"))
        auth = AuthManager(lic, accounts_path=os.path.join(d, "a.json"))
        self.assertFalse(auth.server_mode)
        self.assertEqual(auth.mode, "local")


# ====================================================================== 티어 조회
class TestTierLookup(unittest.TestCase):
    def test_estimate_score(self):
        self.assertEqual(estimate_score("IRON", "IV", 0), 0)
        self.assertEqual(estimate_score("GOLD", "IV", 42), 1242)
        self.assertEqual(estimate_score("GOLD", "I", 0), 1500)
        self.assertEqual(estimate_score("MASTER", "", 300), 3100)
        self.assertIsNone(estimate_score("", "", 0))

    def test_service_with_fake_fetch(self):
        def fake(url, headers):
            self.assertEqual(headers["X-Riot-Token"], "KEY")
            if "/riot/account/v1/" in url:
                return {"puuid": "P1"}
            return [{"queueType": "RANKED_SOLO_5x5", "tier": "GOLD", "rank": "II", "leaguePoints": 55}]

        svc = TierService(api_key="KEY", region="kr", fetch_json=fake)
        info = svc.lookup_player("이름", "KR1")
        self.assertTrue(info.ok)
        self.assertEqual(info.text, "골드 II 55LP")
        self.assertEqual(info.score, 1455)
        summary = svc.lookup_players([{"game_name": "이름", "tag_line": "KR1"}])
        self.assertEqual(summary.status, "ok")
        self.assertIn("평균 MMR 추정 1455", summary.text)

    def test_no_key_message(self):
        svc = TierService(api_key="")
        s = svc.lookup_players([{"game_name": "a", "tag_line": "b"}])
        self.assertEqual(s.status, "no_key")
        self.assertIn("Riot API 키", s.text)


# ====================================================================== LCU 챔프 셀렉트
class TestLcu(unittest.TestCase):
    def test_parse_session(self):
        data = ChampData()
        session = {
            "localPlayerCellId": 2,
            "myTeam": [
                {"cellId": 0, "championId": 86, "assignedPosition": "top", "championPickIntent": 0},
                {"cellId": 1, "championId": 0, "assignedPosition": "jungle", "championPickIntent": 254},
                {"cellId": 2, "championId": 103, "assignedPosition": "middle", "championPickIntent": 0},
                {"cellId": 3, "championId": 0, "assignedPosition": "bottom", "championPickIntent": 0},
                {"cellId": 4, "championId": 0, "assignedPosition": "utility", "championPickIntent": 0},
            ],
            "theirTeam": [
                {"cellId": 5, "championId": 0, "assignedPosition": "middle"},
                {"cellId": 6, "championId": 238, "assignedPosition": "middle"},
            ],
            "actions": [[{"actorCellId": 5, "type": "pick", "championId": 238, "completed": True, "isInProgress": False}]],
            "bans": [{"championId": 24}],
            "timer": {"adjustedTimeLeftInPhase": 12000},
        }
        st = parse_champ_select(session, data)
        self.assertEqual(st.my_champion_key, "Ahri")
        self.assertEqual(st.my_position, "MIDDLE")
        self.assertEqual(st.ally_champions, ["Garen", "Vi", "Ahri"])
        self.assertEqual(st.enemy_champions, ["Zed"])
        self.assertEqual(st.bans, [data.from_numkey(24)])
        self.assertEqual(st.timer_left, 12)


# ====================================================================== LLM
class TestLLM(unittest.TestCase):
    class Resp:
        def __init__(self, doc):
            self.doc = doc

        def read(self):
            return json.dumps(self.doc).encode()

    class Op:
        def __init__(self, doc, fail=False):
            self.doc = doc
            self.fail = fail
            self.req = None

        def open(self, req, timeout=None):
            self.req = req
            if self.fail:
                import urllib.error

                raise urllib.error.URLError("off")
            return TestLLM.Resp(self.doc)

    def test_disabled_without_key(self):
        c = llm.LLMClient({"llm_api_key": ""})
        c.cfg["llm_api_key"] = ""
        old = os.environ.pop("GEMINI_API_KEY", None)
        try:
            self.assertFalse(c.enabled)
            ok, txt = c.ask("뭐 사요?", "상태")
            self.assertFalse(ok)
        finally:
            if old is not None:
                os.environ["GEMINI_API_KEY"] = old

    def test_gemini_request(self):
        op = self.Op({"candidates": [{"content": {"parts": [{"text": "존야 사세요."}]}}]})
        c = llm.LLMClient({"llm_provider": "gemini", "llm_model": "gemini-2.5-flash", "llm_api_key": "K"}, opener=op)
        ok, txt = c.ask("뭐 사요?", "게임 시간 10:00, 예상 골드차 +300")
        self.assertTrue(ok)
        self.assertEqual(txt, "존야 사세요.")
        body = json.loads(op.req.data.decode("utf-8"))
        self.assertIn("게임 시간 10:00", body["system_instruction"]["parts"][0]["text"])
        self.assertIn("x-goog-api-key", {k.lower() for k in op.req.headers})

    def test_openai_compatible_request(self):
        op = self.Op({"choices": [{"message": {"content": "참으세요."}}]})
        c = llm.LLMClient({"llm_provider": "openai", "llm_api_key": "K", "llm_base_url": "https://example.com/v1", "llm_model": "m"}, opener=op)
        ok, txt = c.ask("싸워?", "상태")
        self.assertTrue(ok)
        self.assertEqual(txt, "참으세요.")
        self.assertTrue(op.req.full_url.endswith("/chat/completions"))
        self.assertEqual(op.req.headers.get("Authorization"), "Bearer K")

    def test_offline_error(self):
        op = self.Op({}, fail=True)
        c = llm.LLMClient({"llm_provider": "gemini", "llm_api_key": "K"}, opener=op)
        ok, txt = c.ask("q", "s")
        self.assertFalse(ok)
        self.assertIn("연결 실패", txt)

    def test_ask_smart_falls_back(self):
        eng = _make_engine()
        eng.on_snapshot(demo_raw(120, eng.data))
        ans, source = eng.ask_smart("뭐 사요?")
        self.assertEqual(source, "규칙")
        self.assertIn("존야", ans)

        class FakeLLM:
            enabled = True

            def ask(self, q, ctx):
                self.ctx = ctx
                return True, "AI 답변입니다."

        eng.llm = FakeLLM()
        ans, source = eng.ask_smart("뭐 사요?")
        self.assertEqual(source, "AI")
        self.assertEqual(ans, "AI 답변입니다.")
        self.assertIn("예상 골드차", eng.llm.ctx)


# ====================================================================== 음성(모의)
class TestVoice(unittest.TestCase):
    def test_runner_paths(self):
        got = []
        status = []
        v = VoiceListener(on_text=got.append, on_status=status.append, runner=lambda: "용 언제?")
        v.start()
        import time

        for _ in range(50):
            if got:
                break
            time.sleep(0.01)
        self.assertEqual(got, ["용 언제?"])

        status.clear()
        v2 = VoiceListener(on_text=lambda t: None, on_status=status.append, runner=lambda: "__NO_KO__")
        v2.start()
        for _ in range(50):
            if status:
                break
            time.sleep(0.01)
        self.assertTrue(any("한국어 음성 인식 팩" in s for s in status))

        status.clear()
        v3 = VoiceListener(on_text=lambda t: None, on_status=status.append, runner=lambda: "__EMPTY__")
        v3.start()
        for _ in range(50):
            if status:
                break
            time.sleep(0.01)
        self.assertTrue(any("못 들었어요" in s for s in status))


# ====================================================================== 리플레이/기타
class TestReplayAndMisc(unittest.TestCase):
    def test_load_replay_sample(self):
        fx = os.path.join(config.FIXTURES_DIR, "liveclientdata_sample.json")
        frames = load_replay_frames(fx)
        self.assertEqual(len(frames), 1)
        eng = _make_engine()
        upd = eng.on_snapshot(frames[0].raw)
        self.assertTrue(upd.connected)
        self.assertIsNotNone(upd.snap)
        # 싱글 플레이(연습 모드) 샘플: 상대 없음 → 크래시 없이 처리
        self.assertIsNotNone(upd.lane_call)

    def test_replay_events_only_file_no_crash(self):
        fx = os.path.join(config.FIXTURES_DIR, "liveclientdata_events.json")
        frames = load_replay_frames(fx)
        eng = _make_engine()
        upd = eng.on_snapshot(frames[0].raw)
        self.assertTrue(upd.connected)
        self.assertIsNotNone(upd.message or upd.lane_call)

    def test_stance_and_tips(self):
        data = ChampData()
        ahri = data.classify("Ahri")
        s = tips.lane_stance(ahri, "MIDDLE", data.classify("Zed"))
        self.assertIn("암살자", s)
        self.assertIn("뒤라인", tips.team_stance(data.classify("Caitlyn")))
        self.assertIn("앞라인", tips.team_stance(data.classify("Malphite")))
        self.assertIn("플랭", tips.team_stance(data.classify("Zed")))
        self.assertTrue(tips.pick_tip("MIDDLE", 100))
        self.assertIn("vs", tips.opening_brief("아리", "제드", "MIDDLE"))

    def test_license_gate_locks_coaching(self):
        d = _tmpdir()
        cfg = {"trial_days": 3, "product_id": ""}
        lic = LicenseManager(cfg, state_path=os.path.join(d, "license.json"))
        lic.state["first_run"] = "2026-01-01T00:00:00"
        lic._save()
        eng = CoachEngine(ChampData(), NullTTS(), lic, cfg)
        upd = eng.on_snapshot(demo_raw(120, eng.data))
        self.assertTrue(upd.locked)
        self.assertEqual(upd.lane_call.kind, "NEUTRAL")
        self.assertIn("체험", upd.lane_call.reason)
        self.assertEqual(eng.tts.spoken, [])      # 잠금 상태에서는 음성을 말하지 않음
        ans, src = eng.ask_smart("뭐 사요?")      # 락 상태에서도 예외 없이 답변(규칙)
        self.assertTrue(ans)

    def test_ask_requires_no_crash_on_empty_snapshot(self):
        eng = _make_engine()
        self.assertIn("게임 데이터가 없어", eng.ask("뭐 사요?"))
        eng.mark_enemy_jungler()
        self.assertGreaterEqual(eng.gank_remaining(0), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
