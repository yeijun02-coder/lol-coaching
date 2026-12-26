# -*- coding: utf-8 -*-
"""Live Client Data(allgamedata) JSON을 앱이 쓰는 상태 객체로 바꾼다."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from . import config
from .champdata import ChampData


@dataclass
class PlayerItem:
    item_id: str
    name: str
    price: int
    count: int = 1
    consumable: bool = False
    slot: int = -1


@dataclass
class Player:
    team: str                     # "ORDER" | "CHAOS"
    champion: str                 # Data Dragon ID (예: "Ahri")
    champion_ko: str
    position: str = ""            # "TOP" | "JUNGLE" | "MIDDLE" | "BOTTOM" | "UTILITY" | ""
    level: int = 1
    is_dead: bool = False
    respawn_timer: float = 0.0
    items: List[PlayerItem] = field(default_factory=list)
    kills: int = 0
    deaths: int = 0
    assists: int = 0
    cs: int = 0
    ward_score: float = 0.0
    summoner_name: str = ""
    riot_id: str = ""
    game_name: str = ""
    tag_line: str = ""
    spells: List[str] = field(default_factory=list)
    keystone: str = ""
    is_bot: bool = False
    is_me: bool = False

    @property
    def kda_text(self):
        return "%d/%d/%d" % (self.kills, self.deaths, self.assists)

    @property
    def position_ko(self):
        return config.POSITION_KO.get(self.position or "", "미지정")

    @property
    def label(self):
        """리포트용 짧은 이름: '아리(미드)'."""
        p = self.position_ko
        return "%s(%s)" % (self.champion_ko, p) if p != "미지정" else self.champion_ko


@dataclass
class GameSnapshot:
    game_time: float = 0.0
    game_mode: str = ""
    map_name: str = ""
    players: List[Player] = field(default_factory=list)
    me: Optional[Player] = None
    team: str = "ORDER"
    opp: Optional[Player] = None
    opp_inferred: bool = False
    # activePlayer(내 것만 정확히 읽힘)
    hp: float = 0.0
    max_hp: float = 0.0
    resource_type: str = ""
    resource_value: float = 0.0
    resource_max: float = 0.0
    current_gold: float = 0.0
    level: int = 1
    attack_damage: float = 0.0
    ability_power: float = 0.0
    armor: float = 0.0
    magic_resist: float = 0.0
    move_speed: float = 0.0
    abilities: dict = field(default_factory=dict)
    events: list = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    @property
    def hp_pct(self):
        return (self.hp / self.max_hp) if self.max_hp > 0 else 0.0

    @property
    def has_mana(self):
        return (self.resource_type or "").upper() == "MANA" and self.resource_max > 0

    @property
    def mana_pct(self):
        if not self.has_mana:
            return 1.0
        return self.resource_value / self.resource_max

    def allies(self):
        return [p for p in self.players if p.team == self.team]

    def enemies(self):
        return [p for p in self.players if p.team != self.team]

    def team_of(self, team):
        return [p for p in self.players if p.team == team]

    @property
    def enemy_team(self):
        return "CHAOS" if self.team == "ORDER" else "ORDER"


def _clean_champ_from_raw(raw_champion_name, champ_name, data: ChampData):
    """rawChampionName('game_character_displayname_Annie') 또는 현지화 이름 -> Data Dragon ID."""
    key = ""
    if raw_champion_name:
        tail = str(raw_champion_name).split("_")[-1]
        if tail in data.raw:
            key = tail
        # 스킨 이름 등은 'game_character_skin_displayname_X_N' 형태라 마지막이 숫자
        for part in reversed(str(raw_champion_name).split("_")):
            if part in data.raw:
                key = part
                break
    if key:
        return key
    if champ_name:
        return data.resolve(champ_name) or str(champ_name)
    return ""


def _parse_player(p, data: ChampData) -> Player:
    cd = ""
    if isinstance(p.get("championName"), str):
        cd = data.resolve(p.get("championName")) or ""
    if not cd:
        cd = _clean_champ_from_raw(p.get("rawChampionName"), p.get("championName"), data)
    scores = p.get("scores") or {}
    items = []
    for it in p.get("items") or []:
        iid = str(it.get("itemID", it.get("id", "")))
        items.append(
            PlayerItem(
                item_id=iid,
                name=it.get("displayName") or data.item_name(iid) or "",
                price=int(it.get("price", 0) or 0),
                count=max(1, int(it.get("count", 1) or 1)),
                consumable=bool(it.get("consumable", False)),
                slot=int(it.get("slot", -1)),
            )
        )
    spells = []
    sp = p.get("summonerSpells") or {}
    for k in ("summonerSpellOne", "summonerSpellTwo"):
        s = sp.get(k)
        if isinstance(s, dict) and s.get("displayName"):
            spells.append(s["displayName"])
    keystone = ""
    try:
        keystone = (p.get("runes") or {}).get("keystone", {}).get("displayName", "") or ""
    except AttributeError:
        keystone = ""
    riot_id = p.get("riotId") or (p.get("summonerName") or "")
    sname = p.get("summonerName") or ""
    game_name = p.get("riotIdGameName") or (riot_id.split("#")[0] if "#" in riot_id else sname)
    tag_line = p.get("riotIdTagLine") or (riot_id.split("#")[1] if "#" in riot_id else "")
    return Player(
        team=p.get("team", "") or "",
        champion=cd,
        champion_ko=data.ko(cd) if cd else (p.get("championName") or "알 수 없음"),
        position=(p.get("position") or "").upper(),
        level=int(p.get("level", 1) or 1),
        is_dead=bool(p.get("isDead", False)),
        respawn_timer=float(p.get("respawnTimer", 0.0) or 0.0),
        items=items,
        kills=int(scores.get("kills", 0) or 0),
        deaths=int(scores.get("deaths", 0) or 0),
        assists=int(scores.get("assists", 0) or 0),
        cs=int(scores.get("creepScore", 0) or 0),
        ward_score=float(scores.get("wardScore", 0.0) or 0.0),
        summoner_name=sname,
        riot_id=riot_id,
        game_name=game_name,
        tag_line=tag_line,
        spells=spells,
        keystone=keystone,
        is_bot=bool(p.get("isBot", False)),
    )


def _norm(s):
    return (s or "").strip().lower()


def _find_me(snap: GameSnapshot, active: dict, data: ChampData):
    """activePlayer와 allPlayers를 같은 사람으로 묶는다."""
    cands = set()
    for k in ("riotId", "summonerName"):
        v = _norm(active.get(k))
        if v:
            cands.add(v)
    gn, tl = _norm(active.get("riotIdGameName")), _norm(active.get("riotIdTagLine"))
    if gn and tl:
        cands.add("%s#%s" % (gn, tl))
    for p in snap.players:
        names = {_norm(p.riot_id), _norm(p.summoner_name)}
        if gn and tl:
            names.add("%s#%s" % (_norm(p.game_name), _norm(p.tag_line)))
        if names & cands:
            return p
    # 2) abilities id 접두어("AnnieQ")로 챔프 추정
    ab = active.get("abilities") or {}
    for k in ("Q", "W", "E", "R"):
        aid = str((ab.get(k) or {}).get("id", ""))
        if aid:
            for p in snap.players:
                if p.champion and aid.startswith(p.champion):
                    return p
    return None


def _pick_opponent(snap: GameSnapshot, me: Player):
    enemies = snap.enemies()
    if not enemies:
        return None, False
    if me.position:
        same = [e for e in enemies if e.position == me.position]
        if same:
            return same[0], False
    # position이 비어 있을 때: 각 팀의 순서(탑-정글-미드-원딜-서폿 순으로 오는 경우가 많음)로 같은 인덱스 매칭
    allies = snap.allies()
    if me in allies and len(allies) == len(enemies):
        idx = allies.index(me)
        return enemies[idx], True
    return None, False


def parse_snapshot(raw: dict, data: ChampData) -> GameSnapshot:
    gd = raw.get("gameData") or {}
    active = raw.get("activePlayer") or {}
    stats = active.get("championStats") or {}

    snap = GameSnapshot(
        game_time=float(gd.get("gameTime", 0.0) or 0.0),
        game_mode=gd.get("gameMode", "") or "",
        map_name=gd.get("mapName", "") or "",
        raw=raw,
    )
    snap.players = [_parse_player(p, data) for p in (raw.get("allPlayers") or [])]
    snap.events = list((raw.get("events") or {}).get("Events") or [])

    snap.hp = float(stats.get("currentHealth", 0.0) or 0.0)
    snap.max_hp = float(stats.get("maxHealth", 0.0) or 0.0)
    snap.resource_type = str(stats.get("resourceType", "") or "")
    snap.resource_value = float(stats.get("resourceValue", 0.0) or 0.0)
    snap.resource_max = float(stats.get("resourceMax", 0.0) or 0.0)
    snap.current_gold = float(active.get("currentGold", 0.0) or 0.0)
    snap.level = int(active.get("level", 1) or 1)
    snap.attack_damage = float(stats.get("attackDamage", 0.0) or 0.0)
    snap.ability_power = float(stats.get("abilityPower", 0.0) or 0.0)
    snap.armor = float(stats.get("armor", 0.0) or 0.0)
    snap.magic_resist = float(stats.get("magicResist", 0.0) or 0.0)
    snap.move_speed = float(stats.get("moveSpeed", 0.0) or 0.0)
    for k, v in (active.get("abilities") or {}).items():
        if isinstance(v, dict):
            snap.abilities[k] = int(v.get("abilityLevel", 0) or 0)

    me = _find_me(snap, active, data)
    if me is not None:
        me.is_me = True
        snap.me = me
        snap.team = me.team or "ORDER"
        # activePlayer 레벨이 더 최신인 경우가 있어 반영
        if snap.level:
            me.level = max(me.level, snap.level) if snap.level <= 18 else me.level
    elif snap.players:
        snap.team = snap.players[0].team or "ORDER"

    # gameMode/mapName이 없으면 생략. Summoner's Rift(CLASSIC, Map11)가 아니면 UI에서 알림.
    if snap.me is not None:
        snap.opp, snap.opp_inferred = _pick_opponent(snap, snap.me)
    return snap


def is_summoners_rift(snap: GameSnapshot):
    """소환사의 협곡 일반/랭크/솔랭인지(칼바람·아레나 등 제외)."""
    mode = (snap.game_mode or "").upper()
    if mode in ("CLASSIC", "PRACTICETOOL", "SWIFTPLAY", "NORMAL", "RANKED"):
        return True
    return (snap.map_name or "") == "Map11"
