# -*- coding: utf-8 -*-
"""오브젝트(드래곤·장로·바론·전령·공허유충) 타이머.

Live Client Data의 events(EventName: DragonKill, HeraldKill, BaronKill ...)와
표준 스폰 시간(coach/config.py)을 조합한다.
  - 이벤트에 있는 것: 드래곤/장로/전령/바론 처치 시각, 드래곤 종류(Earth, Infernal ...), 처치자
  - 이벤트에 없는 것: 공허유충 처치 여부(킬 이벤트가 공식 목록에 없음) -> 시간대(8:00~14:45)로만 표시
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from . import config

DRAGON_KO = {
    "Earth": "대지 드래곤",
    "Infernal": "화염 드래곤",
    "Water": "바다 드래곤",
    "Air": "바람 드래곤",
    "Hextech": "마공학 드래곤",
    "Chemtech": "화학공학 드래곤",
    "Elder": "장로 드래곤",
}


@dataclass
class ObjectiveTimer:
    key: str                       # dragon | baron | herald | grubs
    name_ko: str
    status: str                    # upcoming | spawned | despawned | done | unknown
    spawn_time: Optional[float] = None
    seconds_to_spawn: Optional[float] = None   # 양수: 남은 시간, 0 이하: 스폰 후 지난 시간
    note: str = ""
    priority: int = 0              # 3 baron, 2 elder(dragon), 1 dragon/herald, 0 grubs

    @property
    def fresh(self):
        """막 스폰된 직후(2분 이내) — '지금 떠 있다'로 볼 수 있는 구간."""
        return self.status == "spawned" and self.seconds_to_spawn is not None and -120 <= self.seconds_to_spawn <= 0

    @property
    def display(self):
        if self.status == "upcoming" and self.seconds_to_spawn is not None:
            return "%s %s 후" % (self.name_ko, config.fmt_time(self.seconds_to_spawn))
        if self.status == "spawned":
            return "%s 스폰됨" % self.name_ko
        if self.status == "despawned":
            return "%s 시간 종료" % self.name_ko
        if self.status == "done":
            return "%s 처치됨" % self.name_ko
        return "%s —" % self.name_ko


def _killer_team(events, players):
    """이벤트 KillerName -> 팀(ORDER/CHAOS). 플레이어 이름/라이엇ID를 비교."""
    lookup = {}
    for p in players:
        for nm in (p.summoner_name, p.riot_id, p.game_name, "%s#%s" % (p.game_name, p.tag_line)):
            if nm:
                lookup[nm.strip().lower()] = p.team
    return lookup


class ObjectiveTracker:
    def __init__(self):
        self.seen_event_keys = set()
        self.dragon_kills = []     # [{time, type, team, killer}]
        self.herald_kills = []
        self.baron_kills = []
        self._event_index = 0

    def reset(self):
        self.__init__()

    def _ingest(self, events, players):
        lookup = _killer_team(events, players)
        for ev in events or []:
            name = ev.get("EventName", "")
            if name not in ("DragonKill", "HeraldKill", "BaronKill"):
                continue
            t = float(ev.get("EventTime", 0.0) or 0.0)
            killer = str(ev.get("KillerName", "") or "")
            key = (name, round(t, 1), killer, ev.get("DragonType", ""))
            if key in self.seen_event_keys:
                continue
            self.seen_event_keys.add(key)
            team = lookup.get(killer.strip().lower(), "")
            rec = {"time": t, "team": team, "killer": killer}
            if name == "DragonKill":
                rec["type"] = ev.get("DragonType", "") or ""
                self.dragon_kills.append(rec)
            elif name == "HeraldKill":
                self.herald_kills.append(rec)
            elif name == "BaronKill":
                self.baron_kills.append(rec)
        self.dragon_kills.sort(key=lambda r: r["time"])
        self.herald_kills.sort(key=lambda r: r["time"])
        self.baron_kills.sort(key=lambda r: r["time"])

    def team_dragon_counts(self) -> Dict[str, int]:
        counts = {"ORDER": 0, "CHAOS": 0}
        for k in self.dragon_kills:
            if k.get("type") == "Elder":
                continue
            if k.get("team") in counts:
                counts[k["team"]] += 1
        return counts

    def update(self, snap) -> List[ObjectiveTimer]:
        now = float(snap.game_time)
        self._ingest(snap.events, snap.players)
        timers: List[ObjectiveTimer] = []

        # ---------------- 드래곤 / 장로
        elem = [k for k in self.dragon_kills if k.get("type") != "Elder"]
        elders = [k for k in self.dragon_kills if k.get("type") == "Elder"]
        counts = self.team_dragon_counts()
        soul_team = next((t for t, n in counts.items() if n >= config.SOUL_DRAGONS), None)
        if elders:
            last = elders[-1]
            sp = last["time"] + config.ELDER_RESPAWN
            timers.append(self._mk("dragon", "장로 드래곤", sp, now, 2))
        elif soul_team:
            fourth = elem[config.SOUL_DRAGONS - 1]["time"]
            sp = fourth + config.ELDER_RESPAWN
            note = "드래곤 영혼 획득 — 장로 드래곤 스폰" if soul_team == snap.team else "적 드래곤 영혼 — 장로 드래곤 스폰"
            timers.append(self._mk("dragon", "장로 드래곤", sp, now, 2, note))
        else:
            if elem:
                last = elem[-1]
                sp = last["time"] + config.DRAGON_RESPAWN
                last_name = DRAGON_KO.get(last.get("type", ""), "드래곤")
                note = "%s 처치(%s)" % (last_name, config.fmt_time(last["time"]))
                if counts.get(snap.team, 0) == config.SOUL_DRAGONS - 1 or counts.get(snap.enemy_team, 0) == config.SOUL_DRAGONS - 1:
                    note += " · 다음 드래곤 = 영혼 포인트"
            else:
                sp = config.DRAGON_FIRST_SPAWN
                note = "첫 드래곤"
            timers.append(self._mk("dragon", "드래곤", sp, now, 1, note))

        # ---------------- 바론
        if self.baron_kills:
            sp = self.baron_kills[-1]["time"] + config.BARON_RESPAWN
            timers.append(self._mk("baron", "바론", sp, now, 3, "직전 바론 처치 %s" % config.fmt_time(self.baron_kills[-1]["time"])))
        else:
            timers.append(self._mk("baron", "바론", config.BARON_FIRST_SPAWN, now, 3, "첫 바론"))

        # ---------------- 전령
        if self.herald_kills:
            timers.append(
                ObjectiveTimer("herald", "전령", "done", None, None, "처치됨 (%s)" % config.fmt_time(self.herald_kills[-1]["time"]), 1)
            )
        elif now < config.HERALD_FIRST_SPAWN:
            timers.append(self._mk("herald", "전령", config.HERALD_FIRST_SPAWN, now, 1))
        elif now <= config.HERALD_DESPAWN:
            timers.append(ObjectiveTimer("herald", "전령", "spawned", config.HERALD_FIRST_SPAWN, config.HERALD_FIRST_SPAWN - now, "스폰됨 (19:45 사라짐)", 1))
        else:
            timers.append(ObjectiveTimer("herald", "전령", "despawned", None, None, "전령 시간 종료", 1))

        # ---------------- 공허유충 (처치 여부는 API 이벤트에 없음)
        if now < config.VOIDGRUBS_FIRST_SPAWN:
            timers.append(self._mk("grubs", "공허유충", config.VOIDGRUBS_FIRST_SPAWN, now, 0, "처치 여부는 API에 없음"))
        elif now <= config.VOIDGRUBS_DESPAWN:
            timers.append(
                ObjectiveTimer("grubs", "공허유충", "spawned", config.VOIDGRUBS_FIRST_SPAWN, config.VOIDGRUBS_FIRST_SPAWN - now, "스폰 시간대 (처치 여부는 API에 없음)", 0)
            )
        else:
            timers.append(ObjectiveTimer("grubs", "공허유충", "despawned", None, None, "유충 시간 종료(14:45)", 0))

        timers.sort(key=lambda t: t.priority, reverse=True)
        return timers

    @staticmethod
    def _mk(key, name_ko, spawn_time, now, priority, note=""):
        delta = spawn_time - now
        if delta > 0:
            return ObjectiveTimer(key, name_ko, "upcoming", spawn_time, delta, note, priority)
        return ObjectiveTimer(key, name_ko, "spawned", spawn_time, delta, note, priority)


def focus_objective(timers: List[ObjectiveTimer]):
    """한타 판단에 넘길 '지금 신경 쓸' 오브젝트 하나 (막 스폰됐거나 90초 내 스폰)."""
    best = None
    best_score = None
    for t in timers:
        if t.fresh:
            score = (0, t.priority * -1, t.seconds_to_spawn if t.seconds_to_spawn is not None else 0)
        elif t.status == "upcoming" and t.seconds_to_spawn is not None and t.seconds_to_spawn <= 90:
            score = (1, t.seconds_to_spawn, t.priority * -1)
        else:
            continue
        if best_score is None or score < best_score:
            best, best_score = t, score
    return best
