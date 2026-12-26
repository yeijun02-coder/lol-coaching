# -*- coding: utf-8 -*-
"""상대 조합(AD/AP·탱커·회복형)을 보고 방어/대응 아이템을 추천한다.

거대한 빌드 DB를 쓰지 않고, Data Dragon의 챔프 태그(ChampClass)와 아이템
가격·태그만으로 규칙 기반 추천을 만든다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .champdata import ChampClass, ChampData

# 회복량이 많은 챔프(치유 감소 아이템 추천용, 일반적으로 알려진 목록)
HEALING_HEAVY = {
    "Aatrox", "Soraka", "Yuumi", "Vladimir", "Sylas", "Warwick", "DrMundo", "Briar",
    "Olaf", "Swain", "Zac", "Sona", "Nami", "Milio", "Senna", "Fiora", "Gwen",
    "Kayn", "Trundle", "Rengar", "MasterYi", "Tryndamere", "Belveth", "Volibear",
    "TahmKench", "Kled", "Renekton", "Illaoi", "Viego", "Nidalee", "Shyvana",
}

ARMOR_TANK = ["3143", "3075", "3068", "3110", "2502"]          # 란두인, 가시갑옷, 태양불꽃, 얼어붙은 심장, 끝없는 절망
MR_TANK = ["3065", "4401", "2504", "6664", "3102"]             # 정령의 형상, 대자연의 힘, 케이닉, 공허 광휘, 밴시
ARMOR_SQUISHY_AP = ["3157", "3047", "3110"]                     # 존야, 판금 장화, 얼어붙은 심장
ARMOR_SQUISHY_AD = ["3026", "3047", "6333"]                     # 수호 천사, 판금 장화, 죽음의 무도
MR_SQUISHY = ["3102", "3111", "3156", "3091", "3173"]           # 밴시, 헤르메스, 맬모셔스, 마법사의 최후, 사슬끈
HYBRID = ["3001", "3190", "3050"]                               # 저녁갑주, 솔라리, 지크
ANTIHEAL = {"tank": "3075", "fighter": "3075", "ap": "3165", "ad": "3033"}
ANTITANK = {"tank": None, "fighter": "3071", "ap": "3135", "ad": "3036", "marksman": "3036", "assassin": "3036"}


@dataclass
class BuildPick:
    item_id: str
    name: str
    cost: int
    why: str
    owned: bool = False
    kind: str = ""


@dataclass
class BuildRec:
    summary: str = ""
    picks: List[BuildPick] = field(default_factory=list)
    note: str = "규칙 기반 추천(Data Dragon 태그 기준) — 통계 기반 승률 아님"

    @property
    def lines(self):
        return ["%s (%d) — %s" % (p.name, p.cost, p.why) for p in self.picks]

    def cheapest_unowned(self, gold_available):
        """보유 골드로 살 수 있는 가장 싼 추천템."""
        avail = [p for p in self.picks if not p.owned and p.cost <= gold_available]
        if not avail:
            return None
        return min(avail, key=lambda p: p.cost)

    @property
    def next_item(self):
        rest = [p for p in self.picks if not p.owned]
        if not rest:
            return None
        return min(rest, key=lambda p: p.cost)


def _pick(data: ChampData, item_id, why, owned_ids, kind=""):
    info = data.items.get(str(item_id))
    if not info:
        return None
    return BuildPick(
        item_id=str(item_id),
        name=info["name"],
        cost=int(info.get("cost", 0)),
        why=why,
        owned=str(item_id) in owned_ids,
        kind=kind,
    )


def recommend_build(data: ChampData, my_cls: ChampClass, enemies: List[ChampClass], my_item_ids) -> BuildRec:
    owned = set(str(i) for i in (my_item_ids or []))
    n = len(enemies)
    if n == 0:
        return BuildRec(summary="상대 조합 확인 불가", picks=[])
    ad = sum(1 for e in enemies if e.damage in ("AD", "MIXED"))
    ap = sum(1 for e in enemies if e.damage in ("AP", "MIXED"))
    tanks = sum(1 for e in enemies if e.is_tank)
    healers = sum(1 for e in enemies if e.id in HEALING_HEAVY)
    summary = "적 조합: AD %d · AP %d · 탱커 %d · 회복형 %d" % (ad, ap, tanks, healers)

    picks: List[BuildPick] = []
    seen = set()

    def add(item_id, why, kind):
        if not item_id or str(item_id) in seen:
            return
        p = _pick(data, item_id, why, owned, kind)
        if p:
            picks.append(p)
            seen.add(str(item_id))

    my_kind = my_cls.primary_class
    squishy = my_cls.is_squishy

    def first_free(ids):
        for i in ids:
            if str(i) not in owned:
                return i
        return ids[0] if ids else None

    # 1) AD 대비
    if ad >= 2 and ad >= ap:
        if squishy:
            seq = ARMOR_SQUISHY_AP if my_cls.damage == "AP" else ARMOR_SQUISHY_AD
            add(first_free(seq), "적 AD %d명 대비 — 방어력/생존템" % ad, "armor")
        else:
            add(first_free(ARMOR_TANK), "적 AD %d명 대비 — 방어력 탱템" % ad, "armor")
    # 2) AP 대비
    if ap >= 2 and ap >= ad:
        if squishy:
            add(first_free(MR_SQUISHY), "적 AP %d명 대비 — 마법 저항/해제" % ap, "mr")
        else:
            add(first_free(MR_TANK), "적 AP %d명 대비 — 마법 저항 탱템" % ap, "mr")
    # 3) AD·AP 혼합
    if ad >= 2 and ap >= 2 and len(picks) < 2:
        add(first_free(HYBRID if (my_cls.is_support or not squishy) else ["3001"]), "적 AD·AP 혼합 — 방어·마저 겸용템", "hybrid")
    # 4) 회복형 상대 → 치유 감소
    if healers >= 1:
        if my_cls.damage == "AP" and not squishy:
            key = "ap"
        elif squishy and my_cls.damage == "AP":
            key = "ap"
        elif my_cls.is_marksman or (squishy and my_cls.damage == "AD"):
            key = "ad"
        else:
            key = "tank"
        add(ANTIHEAL.get(key), "회복형(%d명) 상대 — 치유 감소" % healers, "antiheal")
    # 5) 탱커 2명 이상 → 방어 관통/%체력
    if tanks >= 2 and len(picks) < 3:
        if my_cls.damage == "AP" or my_kind == "mage":
            add("3135", "탱커 %d명 상대 — 마법 관통/%체력 딜" % tanks, "antitank")
        elif my_cls.is_marksman or my_cls.is_assassin:
            add("3036", "탱커 %d명 상대 — 방어력 관통" % tanks, "antitank")
        elif my_cls.is_fighter:
            add("3071", "탱커 %d명 상대 — 방어력 관통·체력" % tanks, "antitank")
        else:
            add("6653", "탱커 %d명 상대 — %체력 지속 딜" % tanks, "antitank")
    # 6) 아무것도 없으면 기본 방어템 하나
    if not picks:
        if squishy:
            add(first_free(["3157"] if my_cls.damage == "AP" else ["3026", "3047"]), "조합 균형 — 기본 생존템", "default")
        else:
            add(first_free(ARMOR_TANK), "조합 균형 — 기본 탱템", "default")

    # 이미 보유한 추천템 표시: 같은 종류의 '다음' 아이템을 한 개 더 추천
    if all(p.owned for p in picks):
        for i in (ARMOR_TANK + MR_TANK):
            if str(i) not in owned:
                add(i, "이미 보유 — 다음 방어템", "next")
                break

    picks = picks[:3]
    return BuildRec(summary=summary, picks=picks)
