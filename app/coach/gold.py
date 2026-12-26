# -*- coding: utf-8 -*-
"""골드 차이 추정.

Live Client Data에는 '내 보유 골드(activePlayer.currentGold)'만 정확히 있고
다른 플레이어(적 포함)의 골드/미사용 골드 필드는 API에 없다.
그래서 모두 같은 근거로 추정한다:
    아이템 구매 가치 합(price) + CS x GOLD_PER_CS + 킬 x GOLD_PER_KILL
    + 어시스트 x GOLD_PER_ASSIST  (+ 내 경우 보유 골드 currentGold)
오차 요인: 적의 미사용 골드(모름), 셧다운/첫킬 보너스, 오브젝트·포탑 팀 골드, 소비템.
상수는 coach/config.py 한 곳에 모여 있다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from . import config
from .model import GameSnapshot, Player


@dataclass
class GoldDiff:
    my_est: int = 0
    opp_est: int = 0
    diff: int = 0                 # my - opp (양수 = 내가 앞)
    error: int = config.GOLD_EST_ERROR
    cs_diff: int = 0
    level_diff: int = 0
    kill_diff: int = 0            # 킬-데스 기준
    my_current_gold: int = 0

    @property
    def summary(self) -> str:
        if self.diff > 0:
            head = "내가 +%d골드 앞" % self.diff
        elif self.diff < 0:
            head = "상대가 +%d골드 앞 (내가 %d 뒤짐)" % (-self.diff, -self.diff)
        else:
            head = "골드 동률"
        parts = [
            head + " (예상·오차 ±%d)" % self.error,
            "CS %+d" % self.cs_diff,
            "레벨 %+d" % self.level_diff,
            "킬 %+d" % self.kill_diff,
        ]
        return " · ".join(parts)

    @property
    def short(self) -> str:
        if self.diff >= 0:
            return "+%d" % self.diff
        return "%d" % self.diff


def item_value(items) -> int:
    total = 0
    for it in items:
        price = max(0, int(it.price))
        if it.consumable and it.count > 1:
            total += price * it.count
        else:
            total += price
    return total


def estimated_total(player: Player, unspent_gold: int = 0) -> int:
    """선수 1명의 '예상 총골드(사용+보유)'."""
    return (
        item_value(player.items)
        + player.cs * config.GOLD_PER_CS
        + player.kills * config.GOLD_PER_KILL
        + player.assists * config.GOLD_PER_ASSIST
        + max(0, int(unspent_gold))
    )


def lane_gold_diff(snap: GameSnapshot) -> Optional[GoldDiff]:
    me, opp = snap.me, snap.opp
    if me is None or opp is None:
        return None
    my_est = estimated_total(me, unspent_gold=snap.current_gold)
    opp_est = estimated_total(opp, unspent_gold=0)
    return GoldDiff(
        my_est=my_est,
        opp_est=opp_est,
        diff=my_est - opp_est,
        error=config.GOLD_EST_ERROR,
        cs_diff=me.cs - opp.cs,
        level_diff=(snap.level or me.level) - opp.level,
        kill_diff=(me.kills - me.deaths) - (opp.kills - opp.deaths),
        my_current_gold=int(snap.current_gold),
    )


def team_estimated_gold(team_players: List[Player], extra_unspent: int = 0) -> int:
    return sum(estimated_total(p) for p in team_players) + max(0, int(extra_unspent))


def team_gold_diff(snap: GameSnapshot) -> int:
    """우리 팀 - 적 팀 예상 총골드 (내 미사용 골드는 우리 팀에 더함)."""
    mine = team_estimated_gold(snap.allies(), extra_unspent=int(snap.current_gold))
    theirs = team_estimated_gold(snap.enemies())
    return mine - theirs
