# -*- coding: utf-8 -*-
"""목(mock) 데이터 모드 — Windows·LoL 클라이언트 없이 전체 로직을 돌려 보기 위한 소스.

두 가지:
  1) demo: 25분 게임(0:00~25:00)을 가상으로 생성. 라인전 우위/열세, 체력 30%, 적 정글러 포착,
     적 라이너 사망, 적 아이템 완성, 드래곤/전령/바론 이벤트, 한타 인원 우세/열세 등을 스크립트로 재생.
  2) replay: 저장해 둔 allgamedata JSON(프레임 목록)을 그대로 재생.
모든 프레임은 실제 allgamedata와 같은 구조의 dict라서 model.parse_snapshot 경로를 그대로 탄다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .champdata import ChampData


@dataclass
class Frame:
    t: float                   # 재생 타임라인(초)
    raw: dict
    actions: List[str] = field(default_factory=list)   # 'mark_jungler' 등
    asks: List[str] = field(default_factory=list)      # 데모에서 자동으로 물어볼 질문


# ---------------------------------------------------------------- 데모 게임 스크립트
DEMO_ME = ("데모유저", "KR1")
EXTRA_ITEM_PRICES = {
    "1056": ("도란의 반지", 400), "1055": ("도란의 검", 450), "2003": ("체력 물약", 50),
    "3340": ("투명 와드", 0), "3364": ("예언자의 렌즈", 0), "1036": ("롱소드", 350),
    "1052": ("증폭의 고서", 435), "3133": ("콜필드의 전투 망치", 1200), "3802": ("사라진 양피지", 900),
}
DEMO_ALLIES = [
    ("데모탑", "TOP", "Garen", "데모탑", "KR1"),
    ("데모정글", "JUNGLE", "Vi", "데모정글", "KR1"),
    ("__ME__", "MIDDLE", "Ahri", "__ME__", None),
    ("데모원딜", "BOTTOM", "Jinx", "데모원딜", "KR1"),
    ("데모서폿", "UTILITY", "Thresh", "데모서폿", "KR1"),
]
DEMO_ENEMIES = [
    ("데모탑상대", "TOP", "Darius", "데모탑상대", "KR1"),
    ("데모정글상대", "JUNGLE", "LeeSin", "데모정글상대", "KR1"),
    ("데모미드상대", "MIDDLE", "Zed", "데모미드상대", "KR1"),
    ("데모원딜상대", "BOTTOM", "Caitlyn", "데모원딜상대", "KR1"),
    ("데모서폿상대", "UTILITY", "Lux", "데모서폿상대", "KR1"),
]


def _item(data: ChampData, item_id, count=1, slot=-1):
    info = data.sr_completed.get(item_id) or data.items.get(item_id)
    if info:
        name, cost = info["name"], info["cost"]
    else:
        name, cost = EXTRA_ITEM_PRICES.get(item_id, (item_id, 0))
    return {
        "itemID": int(item_id), "displayName": name, "price": int(cost), "count": count,
        "slot": slot, "consumable": count > 1 and cost <= 50, "canUse": False,
    }


def _player(team, name, tag, champ_id, position, level, cs, k, d, a, items, dead=False, respawn=0.0, ward=0.0, spells=None):
    riot = "%s#%s" % (name, tag) if tag else name
    return {
        "championName": champ_id,              # 한글 클라이언트에서는 한글 이름이 오지만 mock은 ID로 둠(resolve가 처리)
        "rawChampionName": "game_character_displayname_%s" % champ_id,
        "isBot": False, "isDead": dead, "items": items, "level": level,
        "position": position, "respawnTimer": float(respawn), "team": team,
        "summonerName": riot, "riotId": riot, "riotIdGameName": name, "riotIdTagLine": tag,
        "scores": {"kills": k, "deaths": d, "assists": a, "creepScore": cs, "wardScore": ward},
        "summonerSpells": {
            "summonerSpellOne": {"displayName": (spells or ["점멸", "점화"])[0]},
            "summonerSpellTwo": {"displayName": (spells or ["점멸", "점화"])[1]},
        },
        "runes": {"keystone": {"displayName": "감전"}},
        "skinID": 0,
    }


def _events(t):
    """지금까지 누적된 이벤트 목록(게임 시간 t까지)."""
    ev = [
        {"EventID": 0, "EventName": "GameStart", "EventTime": 0.0},
        {"EventID": 1, "EventName": "MinionsSpawning", "EventTime": 30.0},
    ]
    eid = 2
    if t >= 420:   # 우리 팀이 첫 드래곤 처치
        ev.append({"EventID": eid, "EventName": "DragonKill", "EventTime": 420.0, "DragonType": "Earth",
                   "Stolen": "False", "KillerName": "%s#%s" % DEMO_ME, "Assisters": []}); eid += 1
    if t >= 800:   # 적 팀 드래곤
        ev.append({"EventID": eid, "EventName": "DragonKill", "EventTime": 800.0, "DragonType": "Infernal",
                   "Stolen": "False", "KillerName": "데모정글상대#KR1", "Assisters": []}); eid += 1
    if t >= 1000:  # 적이 전령 처치
        ev.append({"EventID": eid, "EventName": "HeraldKill", "EventTime": 1000.0, "Stolen": "False",
                   "KillerName": "데모정글상대#KR1", "Assisters": []}); eid += 1
    if t >= 1150:  # 우리 팀 두 번째 드래곤
        ev.append({"EventID": eid, "EventName": "DragonKill", "EventTime": 1150.0, "DragonType": "Air",
                   "Stolen": "False", "KillerName": "%s#%s" % DEMO_ME, "Assisters": []}); eid += 1
    if t >= 1330:  # 적이 바론 처치
        ev.append({"EventID": eid, "EventName": "BaronKill", "EventTime": 1330.0, "Stolen": "False",
                   "KillerName": "데모정글상대#KR1", "Assisters": []}); eid += 1
    return {"Events": ev}


def _lane_script(t):
    """(hp_pct, mana_pct, level_delta(me-opp), opp_dead, me_dead) — 데모 시나리오."""
    if t < 90:
        return 1.0, 0.95, 0, False, False
    if t < 240:
        return 0.82, 0.72, 1, False, False          # 앞서는 라인전 → 싸워라
    if t < 262:
        return 0.82, 0.55, 1, True, False           # 적 라이너 사망 → 자유 파밍
    if t < 300:
        return 0.62, 0.45, 1, False, False
    if t < 360:
        return 0.32, 0.30, 0, False, False          # 체력 32% → 사려라
    if t < 560:
        return 0.74, 0.62, 1, False, False          # 체력 74%·레벨+1 → 싸워라 (400~430초는 정글러 포착)
    if t < 640:
        return 0.45, 0.40, 0, False, False
    if t < 700:
        return 0.52, 0.15, 0, False, False          # 마나 15% → 사려라
    if t < 732:
        return 0.0, 0.0, 0, False, True             # 내가 사망
    return 0.80, 0.70, 1, False, False              # 부활 후 우위 유지


def _team_deaths(t):
    """(jinx_dead_respawn, thresh_dead_respawn, cait_dead_respawn)."""
    cait = 0.0
    jinx = 0.0
    thresh = 0.0
    if 845 <= t < 880:          # 적 원딜 사망 → 5:4 싸워라
        cait = 880 - t
    if 900 <= t < 930:          # 아군 원딜 사망 → 참아라
        jinx = 930 - t
    if 1240 <= t < 1300:        # 아군 2명 사망 → 참아라
        jinx = 1300 - t
        thresh = 1300 - t
    return jinx, thresh, cait


def demo_raw(t: float, data: ChampData) -> dict:
    hp_pct, mana_pct, lvl_delta, opp_dead, me_dead = _lane_script(t)
    jinx_r, thresh_r, cait_r = _team_deaths(t)

    my_level = min(18, 1 + int(t // 150))
    opp_level = max(1, my_level - lvl_delta)
    my_cs = int(t * 0.135)
    opp_cs = int(t * 0.128)
    my_kills = 1 if t >= 255 else 0
    my_deaths = 1 if t >= 705 else 0
    opp_kills = 1 if t >= 705 else 0
    opp_deaths = 1 if t >= 248 else 0

    # 내 아이템
    my_items = [_item(data, "1056", slot=0, count=1), _item(data, "2003", slot=6, count=1)]
    if t >= 212:
        my_items.append(_item(data, "3020", slot=1))
    if t >= 905:
        my_items.append(_item(data, "4645", slot=2))
    # 내 보유 골드(주기적으로 상승 후 리콜로 소비)
    my_gold = 5.2 * t if t < 212 else (5.2 * (t - 212) if t < 905 else 403 + 1.5 * (t - 905))
    if me_dead:
        my_gold = 120.0

    # 상대(제드)
    zed_items = [_item(data, "1055", slot=0), _item(data, "2003", slot=6, count=2)]
    if t >= 130:
        zed_items.append(_item(data, "3158", slot=1))
    if t >= 600:
        zed_items.append(_item(data, "3142", slot=2))       # 요우무 완성 → 파워스파이크 알림
    if t >= 1100:
        zed_items.append(_item(data, "1036", slot=3))

    max_hp = 520 + my_level * 95.0
    max_mana = 380 + my_level * 45.0

    order_players = []
    # 탑 가렌
    garen_items = [_item(data, "1055", slot=0)]
    if t >= 480:
        garen_items.append(_item(data, "3068", slot=1))
    if t >= 1000:
        garen_items.append(_item(data, "3075", slot=2))
    if t >= 1160:
        garen_items.append(_item(data, "3143", slot=3))
    order_players.append(_player("ORDER", "데모탑", "KR1", "Garen", "TOP", my_level - (0 if t < 300 else 1), int(t * 0.125), 1, 2, 1, garen_items, ward=8.0))

    # 정글 바이
    vi_items = [_item(data, "1055", slot=0)]
    if t >= 600:
        vi_items.append(_item(data, "3071", slot=1))
    if t >= 1000:
        vi_items.append(_item(data, "3068", slot=2))
    order_players.append(_player("ORDER", "데모정글", "KR1", "Vi", "JUNGLE", my_level, int(t * 0.115), 2, 1, 3, vi_items, ward=14.0))

    # 나(아리)
    order_players.append(_player(
        "ORDER", DEMO_ME[0], DEMO_ME[1], "Ahri", "MIDDLE", my_level, my_cs, my_kills, my_deaths, 2,
        my_items, dead=me_dead, respawn=(732 - t) if me_dead else 0.0, ward=5.0, spells=["점멸", "점화"],
    ))

    # 원딜 징크스
    jinx_items = [_item(data, "1055", slot=0), _item(data, "2003", slot=6, count=2)]
    if t >= 450:
        jinx_items.append(_item(data, "3031", slot=1))
    if t >= 1000:
        jinx_items.append(_item(data, "3087", slot=2))
    if t >= 1160:
        jinx_items.append(_item(data, "3046", slot=3))
    order_players.append(_player("ORDER", "데모원딜", "KR1", "Jinx", "BOTTOM", my_level, int(t * 0.130), 2, 2 if jinx_r > 0 or t >= 705 else 0, 2, jinx_items, dead=jinx_r > 0, respawn=jinx_r, ward=4.0, spells=["점멸", "정화"]))

    # 서폿 쓰레쉬
    thresh_items = [_item(data, "3364", slot=6)]
    if t >= 700:
        thresh_items.append(_item(data, "3190", slot=1))
    if t >= 1160:
        thresh_items.append(_item(data, "3110", slot=2))
    order_players.append(_player("ORDER", "데모서폿", "KR1", "Thresh", "UTILITY", max(1, my_level - 1), int(t * 0.030), 1, 2 if thresh_r > 0 or t >= 705 else 0, 5, thresh_items, dead=thresh_r > 0, respawn=thresh_r, ward=42.0, spells=["점멸", "점화"]))

    chaos_players = []
    # 탑 다리우스
    darius_items = [_item(data, "1055", slot=0), _item(data, "2003", slot=6, count=2)]
    if t >= 500:
        darius_items.append(_item(data, "3071", slot=1))
    if t >= 1000:
        darius_items.append(_item(data, "3068", slot=2))
    if t >= 1160:
        darius_items.append(_item(data, "3143", slot=3))
    chaos_players.append(_player("CHAOS", "데모탑상대", "KR1", "Darius", "TOP", my_level, int(t * 0.120), 2, 1, 0, darius_items, ward=3.0))

    # 정글 리신
    lee_items = [_item(data, "1055", slot=0)]
    if t >= 480:
        lee_items.append(_item(data, "3071", slot=1))
    if t >= 1000:
        lee_items.append(_item(data, "3053", slot=2))
    chaos_players.append(_player("CHAOS", "데모정글상대", "KR1", "LeeSin", "JUNGLE", my_level, int(t * 0.110), 1, 1, 2, lee_items, ward=11.0))

    # 미드 제드
    chaos_players.append(_player("CHAOS", "데모미드상대", "KR1", "Zed", "MIDDLE", opp_level, opp_cs, opp_kills, opp_deaths, 0, zed_items, dead=opp_dead, respawn=(262 - t) if opp_dead else 0.0, ward=2.0, spells=["점멸", "점화"]))

    # 원딜 케이틀린
    cait_items = [_item(data, "1055", slot=0), _item(data, "2003", slot=6, count=2)]
    if t >= 430:
        cait_items.append(_item(data, "3031", slot=1))
    if t >= 1000:
        cait_items.append(_item(data, "3036", slot=2))
    if t >= 1160:
        cait_items.append(_item(data, "3046", slot=3))
    chaos_players.append(_player("CHAOS", "데모원딜상대", "KR1", "Caitlyn", "BOTTOM", my_level, int(t * 0.125), 2, 1, 2, cait_items, dead=cait_r > 0, respawn=cait_r, ward=3.0, spells=["점멸", "정화"]))

    # 서폿 럭스
    lux_items = [_item(data, "3364", slot=6)]
    if t >= 700:
        lux_items.append(_item(data, "3050", slot=1))
    if t >= 1160:
        lux_items.append(_item(data, "3190", slot=2))
    chaos_players.append(_player("CHAOS", "데모서폿상대", "KR1", "Lux", "UTILITY", max(1, my_level - 1), int(t * 0.028), 0, 2, 4, lux_items, ward=30.0, spells=["점멸", "점화"]))

    all_players = order_players + chaos_players

    active = {
        "abilities": {
            "Q": {"abilityLevel": min(5, max(0, my_level // 2)), "id": "AhriQ", "displayName": "여우불"},
            "W": {"abilityLevel": min(5, my_level // 3), "id": "AhriW", "displayName": "여우불꽃"},
            "E": {"abilityLevel": min(5, max(0, (my_level - 1) // 3)), "id": "AhriE", "displayName": "매혹"},
            "R": {"abilityLevel": 1 if my_level >= 6 else 0, "id": "AhriR", "displayName": "구체 강탈"},
            "Passive": {"abilityLevel": 1, "id": "AhriPassive"},
        },
        "championStats": {
            "currentHealth": round(max_hp * hp_pct, 1), "maxHealth": max_hp,
            "resourceType": "MANA", "resourceValue": round(max_mana * mana_pct, 1), "resourceMax": max_mana,
            "attackDamage": 60 + my_level * 3.5, "abilityPower": 15 + (120 if t >= 150 else 0) + (160 if t >= 1000 else 0),
            "armor": 21 + my_level * 4.2, "magicResist": 30 + my_level * 1.5, "moveSpeed": 330.0,
        },
        "currentGold": round(my_gold, 1),
        "level": my_level,
        "summonerName": "%s#%s" % DEMO_ME,
        "riotId": "%s#%s" % DEMO_ME,
        "riotIdGameName": DEMO_ME[0],
        "riotIdTagLine": DEMO_ME[1],
    }
    return {
        "activePlayer": active,
        "allPlayers": all_players,
        "events": _events(t),
        "gameData": {"gameMode": "CLASSIC", "gameTime": float(t), "mapName": "Map11", "mapNumber": 11, "mapTerrain": "Default"},
    }


DEMO_ACTIONS = {
    400: ["mark_jungler"],          # 적 정글러 포착 → 30초 갱 주의
    985: ["mark_jungler"],
}
DEMO_ASKS = {
    120: ["뭐 사요?"],
    395: ["갱 조심해?"],
    470: ["용 언제?"],
    620: ["지금 싸워?"],
    900: ["골드 차이?"],
    1100: ["어디 서?"],
    1210: ["바론 언제?"],
    1260: ["상성 픽?"],
}


def demo_frames(step=1, duration=1500, data=None, speed_actions=True):
    """데모 프레임 제너레이터. step초 간격."""
    data = data or ChampData()
    t = 0.0
    while t <= duration + 1e-6:
        actions = DEMO_ACTIONS.get(int(t), []) if speed_actions else []
        asks = DEMO_ASKS.get(int(t), []) if speed_actions else []
        yield Frame(t=float(t), raw=demo_raw(t, data), actions=list(actions), asks=list(asks))
        t += step


# ---------------------------------------------------------------- 저장된 프레임 재생
def load_replay_frames(path, data=None, step=1.0):
    """JSON 파일에서 프레임 목록을 읽어 Frame 리스트로."""
    with open(path, "r", encoding="utf-8-sig") as f:
        doc = json.load(f)
    frames = []
    if isinstance(doc, dict) and "frames" in doc:
        items = doc["frames"]
    elif isinstance(doc, list):
        items = doc
    else:
        # 단일 allgamedata 프레임(official sample 등)
        items = [{"t": 0.0, "data": doc, "actions": [], "asks": []}]
    for i, it in enumerate(items):
        if "data" in it:
            raw = it["data"]
            t = float(it.get("t", i * step))
            frames.append(Frame(t=t, raw=raw, actions=list(it.get("actions") or []), asks=list(it.get("asks") or [])))
        else:
            frames.append(Frame(t=float(i * step), raw=it))
    return frames


class Recorder:
    """라이브 모드에서 받은 프레임을 저장해 두었다가 replay용 JSON으로 쓴다."""

    def __init__(self, path, max_frames=5400):
        self.path = path
        self.max_frames = max_frames
        self.frames = []

    def add(self, game_time, raw):
        if len(self.frames) >= self.max_frames:
            return
        self.frames.append({"t": float(game_time), "data": raw, "actions": [], "asks": []})

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"frames": self.frames}, f, ensure_ascii=False)
            return True
        except OSError:
            return False
