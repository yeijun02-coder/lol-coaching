# -*- coding: utf-8 -*-
"""챔피언/아이템/상성 데이터 로딩 + 챔피언 분류 테이블.

'싸워라/참아라' 판단, 포지션(스탠스) 코칭, 빌드 추천, 상성 픽 추천이 모두
이 파일의 ChampClass(태그 분류)를 공유해서 서로 어긋나지 않게 한다.
데이터 출처: Data Dragon(ko_KR, 버전은 data/champions_ko.json 안에 기록).
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import config


@dataclass
class ChampClass:
    id: str                      # Data Dragon 영문 키 (예: "Ahri")
    ko: str                      # 한국어 이름 (예: "아리")
    tags: List[str] = field(default_factory=list)
    ranged: bool = False
    damage: str = "MIXED"        # "AD" | "AP" | "MIXED"
    range_px: int = 0

    @property
    def is_tank(self):
        return "Tank" in self.tags

    @property
    def is_assassin(self):
        return "Assassin" in self.tags

    @property
    def is_mage(self):
        return "Mage" in self.tags

    @property
    def is_marksman(self):
        return "Marksman" in self.tags

    @property
    def is_fighter(self):
        return "Fighter" in self.tags

    @property
    def is_support(self):
        return "Support" in self.tags

    @property
    def is_squishy(self):
        """물몸(마법사·원딜·암살자) — 근접 탱커/전사가 아닌 경우."""
        return not (self.is_tank or self.is_fighter)

    @property
    def primary_class(self):
        """한 줄 대표 유형 (스탠스 코칭용)."""
        if self.is_support and not self.is_fighter:
            return "support"
        if self.is_marksman:
            return "marksman"
        if self.is_fighter:
            return "fighter"
        if self.is_assassin and not (self.is_mage and self.ranged):
            return "assassin"
        if self.is_tank:
            return "tank"
        if self.is_mage:
            return "mage"
        if self.is_assassin:
            return "assassin"
        return "fighter"


def _classify(champ_id, info):
    tags = list(info.get("tags", []))
    rng = int(info.get("range", 0))
    ranged = rng > 300
    attack = info.get("attack", 0)
    magic = info.get("magic", 0)
    if "Marksman" in tags:
        dmg = "AD"
    elif "Mage" in tags and "Fighter" not in tags:
        dmg = "AP"
    elif "Assassin" in tags:
        dmg = "AP" if magic > attack else "AD"
    elif "Fighter" in tags:
        dmg = "AP" if magic > attack else "AD"
    elif "Tank" in tags:
        dmg = "AP" if magic >= attack + 4 else "MIXED"
    elif "Support" in tags:
        dmg = "AP" if magic >= attack else "AD"
    else:
        dmg = "AP" if magic > attack else "AD"
    return ChampClass(
        id=champ_id,
        ko=info.get("ko", champ_id),
        tags=tags,
        ranged=ranged,
        damage=dmg,
        range_px=rng,
    )


class ChampData:
    def __init__(self, data_dir=None):
        self.data_dir = data_dir or config.DATA_DIR
        self.version = ""
        self.raw = {}
        self._by_numkey = {}
        self._by_ko = {}
        self._by_lower = {}
        self.items = {}
        self.sr_completed = {}
        self.counters = {"note": "", "by_tag": {}, "specific": {}}
        self._load()

    # ------------------------------------------------------------ loading
    def _load(self):
        path = os.path.join(self.data_dir, "champions_ko.json")
        with open(path, "r", encoding="utf-8") as f:
            doc = json.load(f)
        self.version = doc.get("version", "")
        self.raw = doc.get("champions", {})
        for cid, info in self.raw.items():
            self._by_numkey[str(info.get("key", ""))] = cid
            self._by_ko[info.get("ko", "")] = cid
            self._by_lower[cid.lower()] = cid

        ipath = os.path.join(self.data_dir, "items_ko.json")
        if os.path.exists(ipath):
            with open(ipath, "r", encoding="utf-8") as f:
                idoc = json.load(f)
            self.items = {str(k): v for k, v in idoc.get("items", {}).items()}
            self.sr_completed = {str(k): v for k, v in idoc.get("sr_completed", {}).items()}

        cpath = os.path.join(self.data_dir, "counters_ko.json")
        if os.path.exists(cpath):
            with open(cpath, "r", encoding="utf-8") as f:
                self.counters = json.load(f)

    # ------------------------------------------------------------ lookup
    def resolve(self, text):
        """챔프 이름(한국어/영문/숫자 키/공백·대소문자 무시) -> Data Dragon ID 또는 None."""
        if text is None:
            return None
        t = str(text).strip()
        if not t:
            return None
        if t in self.raw:
            return t
        if t.lower() in self._by_lower:
            return self._by_lower[t.lower()]
        if t in self._by_ko:
            return self._by_ko[t]
        compact = t.replace(" ", "").replace("'", "").lower()
        for ko, cid in self._by_ko.items():
            if ko.replace(" ", "").lower() == compact:
                return cid
        for cid in self.raw:
            if cid.lower() == compact:
                return cid
        if t in self._by_numkey:
            return self._by_numkey[t]
        # 부분 일치(앞부분)
        for ko, cid in self._by_ko.items():
            if ko.startswith(t):
                return cid
        return None

    def from_numkey(self, numkey):
        return self._by_numkey.get(str(numkey))

    def ko(self, champ_id):
        info = self.raw.get(champ_id)
        return info["ko"] if info else (champ_id or "알 수 없음")

    def classify(self, champ_id):
        info = self.raw.get(champ_id)
        if not info:
            return ChampClass(id=champ_id or "?", ko=champ_id or "알 수 없음")
        return _classify(champ_id, info)

    def all_champions(self):
        """[(id, ko)] — 한국어 이름순."""
        return sorted(((cid, info["ko"]) for cid, info in self.raw.items()), key=lambda x: x[1])

    # ------------------------------------------------------------ counter picks
    def counter_for(self, enemy_id):
        """상대 챔프에 대한 추천 픽. 반환: {"picks": [(id, ko)], "why": str, "source": "specific"|"tag"|None}."""
        if not enemy_id or enemy_id not in self.raw:
            return {"picks": [], "why": "", "source": None}
        spec = self.counters.get("specific", {}).get(enemy_id)
        if spec:
            picks = [(p, self.ko(p)) for p in spec.get("picks", []) if p in self.raw and p != enemy_id]
            if picks:
                return {"picks": picks, "why": spec.get("why", ""), "source": "specific"}
        cls = self.classify(enemy_id)
        by_tag = self.counters.get("by_tag", {})
        for tag in cls.tags:
            rule = by_tag.get(tag)
            if rule:
                picks = [(p, self.ko(p)) for p in rule.get("picks", []) if p in self.raw and p != enemy_id]
                if picks:
                    return {"picks": picks, "why": rule.get("why", ""), "source": "tag"}
        return {"picks": [], "why": "", "source": None}

    def item_name(self, item_id):
        info = self.items.get(str(item_id)) or self.sr_completed.get(str(item_id))
        if info:
            return info.get("name", str(item_id))
        return None

    def is_completed_item(self, item_id):
        return str(item_id) in self.sr_completed


def get_default_data():
    """프로세스 공용 ChampData (없으면 로드)."""
    global _DEFAULT
    try:
        return _DEFAULT
    except NameError:
        _DEFAULT = ChampData()
        return _DEFAULT
