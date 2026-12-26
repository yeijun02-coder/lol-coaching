# -*- coding: utf-8 -*-
"""Riot 공식 API로 10명의 티어/리그점수(LP)를 읽고 팀 평균 'MMR 추정 점수'를 계산.

중요(정직하게 표시할 것):
  - Live Client Data(allgamedata)에는 티어·MMR 필드가 없다. (allPlayers 필드는
    championName/isDead/items/level/position/respawnTimer/runes/scores/skins/
    summonerName/summonerSpells/team 뿐)
  - 그래서 티어는 Riot API 키가 있어야만 읽을 수 있다:
      account-v1 (riotId -> puuid)  ->  league-v4 by-puuid (티어, 디비전, LP)
  - MMR은 Riot이 공개하지 않는다. 여기서는 티어·LP를 하나의 숫자로 바꾼
    'MMR 추정 점수'만 보여 준다(공식 변환표 아님).
  - Riot 개발용 키는 24시간마다 만료된다. 각 사용자가 자기 키를 설정에 넣는다.
  - OP.GG 등 외부 서비스 스크래핑은 사용하지 않는다. Riot 공식 API만 사용.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import List, Optional

from . import config

TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND", "MASTER", "GRANDMASTER", "CHALLENGER"]
TIER_KO = {
    "IRON": "아이언", "BRONZE": "브론즈", "SILVER": "실버", "GOLD": "골드", "PLATINUM": "플래티넘",
    "EMERALD": "에메랄드", "DIAMOND": "다이아", "MASTER": "마스터", "GRANDMASTER": "그랜드마스터", "CHALLENGER": "챌린저",
}
DIV_OFFSET = {"IV": 0, "III": 100, "II": 200, "I": 300, "": 0}

# 리전 -> (계정 API 호스트, 플랫폼 API 호스트)
REGIONS = {
    "kr": ("asia", "kr"),
    "jp": ("asia", "jp1"),
    "na": ("americas", "na1"),
    "euw": ("europe", "euw1"),
    "eune": ("europe", "eune1"),
    "br": ("americas", "br1"),
    "lan": ("americas", "la1"),
    "las": ("americas", "la2"),
    "oce": ("sea", "oc1"),
    "tr": ("europe", "tr1"),
    "ru": ("europe", "ru"),
    "vn": ("sea", "vn2"),
    "tw": ("sea", "tw2"),
    "sg": ("sea", "sg2"),
}


def estimate_score(tier, rank, lp):
    """티어·디비전·LP -> 'MMR 추정 점수'(공식 아님).

    아이언 IV 0LP = 0 에서 출발해 티어마다 400점, 디비전마다 100점, LP 1점=1점.
    마스터 이상은 2800 + LP. (이 숫자는 공식 MMR이 아니라 팀 비교용 추정치)
    """
    t = (tier or "").upper()
    if t not in TIERS:
        return None
    idx = TIERS.index(t)
    lp = max(0, int(lp or 0))
    if idx <= 6:  # 아이언 ~ 다이아
        return idx * 400 + DIV_OFFSET.get((rank or "").upper(), 0) + lp
    return 2800 + (idx - 7) * 400 + lp


@dataclass
class TierInfo:
    game_name: str = ""
    tag_line: str = ""
    puuid: str = ""
    tier: str = ""
    rank: str = ""
    lp: int = 0
    queue_type: str = ""
    error: str = ""

    @property
    def ok(self):
        return bool(self.tier) and not self.error

    @property
    def score(self):
        return estimate_score(self.tier, self.rank, self.lp)

    @property
    def text(self):
        if not self.ok:
            return "—"
        t = TIER_KO.get(self.tier.upper(), self.tier)
        if self.tier.upper() in ("MASTER", "GRANDMASTER", "CHALLENGER"):
            return "%s %dLP" % (t, self.lp)
        return "%s %s %dLP" % (t, self.rank, self.lp)


@dataclass
class TeamTierSummary:
    status: str = "no_key"     # no_key | ok | error | partial
    message: str = ""
    members: List[TierInfo] = field(default_factory=list)

    @property
    def ranked(self):
        return [m for m in self.members if m.ok]

    @property
    def avg_score(self):
        sc = [m.score for m in self.ranked if m.score is not None]
        if not sc:
            return None
        return int(round(sum(sc) / float(len(sc))))

    @property
    def text(self):
        """UI 한 줄 요약."""
        if self.status == "no_key":
            return "티어 정보 — Riot API 키가 필요합니다 (설정에서 입력)"
        if self.status == "error":
            return "티어 조회 실패: %s" % self.message
        if not self.ranked:
            return "티어 정보 없음(언랭 또는 조회 불가)"
        avg = self.avg_score
        names = ", ".join("%s" % m.text for m in self.ranked[:5])
        return "평균 MMR 추정 %d · %s" % (avg or 0, names)


class RiotApiError(Exception):
    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


class TierService:
    def __init__(self, api_key="", region=None, timeout=4.0, fetch_json=None):
        self.api_key = (api_key or "").strip()
        self.region = (region or config.RIOT_DEFAULT_REGION).lower()
        self.timeout = timeout
        self.fetch_json = fetch_json or self._http_get_json
        self._cache = {}

    @property
    def has_key(self):
        return bool(self.api_key)

    def _http_get_json(self, url, headers):
        req = urllib.request.Request(url, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            code = exc.code
            if code == 401:
                raise RiotApiError("API 키가 잘못되었거나 만료됨(개발 키는 24시간마다 만료)", code)
            if code == 403:
                raise RiotApiError("API 키 권한 없음/만료(개발 키는 24시간마다 만료)", code)
            if code == 404:
                raise RiotApiError("소환사를 찾을 수 없음", code)
            if code == 429:
                raise RiotApiError("요청 한도 초과(잠시 후 다시 시도)", code)
            raise RiotApiError("Riot API 오류 %s" % code, code)
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise RiotApiError("인터넷 연결 실패: %s" % getattr(exc, "reason", exc), 0)

    def _hosts(self):
        acc, plat = REGIONS.get(self.region, REGIONS["kr"])
        return acc, plat

    def lookup_player(self, game_name, tag_line):
        info = TierInfo(game_name=game_name or "", tag_line=tag_line or "")
        if not self.has_key:
            info.error = "no_key"
            return info
        if not game_name or not tag_line:
            info.error = "라이엇 ID(이름#태그) 없음"
            return info
        ck = ("%s#%s" % (game_name, tag_line)).lower()
        if ck in self._cache:
            return self._cache[ck]
        acc_host, plat_host = self._hosts()
        headers = {"X-Riot-Token": self.api_key, "Accept": "application/json"}
        try:
            acc_url = "https://%s.api.riotgames.com/riot/account/v1/accounts/by-riot-id/%s/%s" % (
                acc_host,
                urllib.parse.quote(game_name, safe=""),
                urllib.parse.quote(tag_line, safe=""),
            )
            acc = self.fetch_json(acc_url, headers)
            puuid = acc.get("puuid", "")
            info.puuid = puuid
            if not puuid:
                info.error = "puuid 없음"
                self._cache[ck] = info
                return info
            lg_url = "https://%s.api.riotgames.com/lol/league/v4/entries/by-puuid/%s" % (plat_host, urllib.parse.quote(puuid))
            entries = self.fetch_json(lg_url, headers) or []
            chosen = None
            for e in entries:
                if e.get("queueType") == "RANKED_SOLO_5x5":
                    chosen = e
                    break
            if chosen is None and entries:
                chosen = entries[0]
            if chosen:
                info.tier = str(chosen.get("tier", "") or "")
                info.rank = str(chosen.get("rank", "") or "")
                info.lp = int(chosen.get("leaguePoints", 0) or 0)
                info.queue_type = str(chosen.get("queueType", "") or "")
            else:
                info.error = "솔로랭크 기록 없음(언랭)"
        except RiotApiError as exc:
            info.error = str(exc)
        self._cache[ck] = info
        return info

    def lookup_players(self, players):
        """players: [{'game_name','tag_line'}]. 키가 없으면 status='no_key'."""
        if not self.has_key:
            return TeamTierSummary(status="no_key", message="Riot API 키 없음")
        out = [self.lookup_player(p.get("game_name", ""), p.get("tag_line", "")) for p in players]
        errs = [o.error for o in out if o.error and o.error not in ("솔로랭크 기록 없음(언랭)", "라이엇 ID(이름#태그) 없음")]
        status = "ok"
        if len(errs) == len(out) and errs:
            status = "error"
        elif errs:
            status = "partial"
        return TeamTierSummary(status=status, message=errs[0] if errs else "", members=out)


def team_summary_text(summary: TeamTierSummary):
    return summary.text
