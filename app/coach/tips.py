# -*- coding: utf-8 -*-
"""포지션(서는 자리) 코칭 + 라인별 규칙 기반 팁."""
from __future__ import annotations

from typing import Optional

from .champdata import ChampClass

# ---------------------------------------------------------------- 스탠스(서는 자리)
LANE_STANCE = {
    "marksman": "미니언 뒤 2선 — 상대 서폿 CC 사거리 밖, 상대가 CS 칠 때만 앞으로",
    "mage": "미니언 뒤에서 스킬 사거리 끝 — 상대 스킬 빠진 뒤 견제",
    "assassin": "미니언 옆/뒤 — 상대 스킬 빠진 순간에만 진입 (미니언 어그로 주의)",
    "fighter": "미니언 뒤 1선 — 2렙 먼저 찍고 짧은 교환, 상대 스킬 빠진 뒤 진입",
    "tank": "미니언 뒤에서 CS — 부쉬 쪽으로 서서 견제각 줄이기",
    "support": "부쉬 장악 + 강가 와드, 원딜 옆에서 CC 각 보기",
}
TEAM_STANCE = {
    "marksman": "맨 뒤라인(2선) — 적 돌진 스킬이 빠진 뒤 딜, 앞으로 나가지 않기",
    "mage": "스킬 사거리 끝 포지션 — 아군 앞라인 뒤에서 포킹/CC",
    "assassin": "측면 플랭(옆구리) — 적 원딜/미드가 CC를 쓴 뒤 진입",
    "fighter": "앞~중간 라인 — 적 핵심 딜러에게 붙어서 딜",
    "tank": "맨 앞라인 — 먼저 CC 넣고 아군 원딜 바로 앞을 지켜라",
    "support": "원딜 옆 — CC/힐/시야, 혼자 앞으로 나가지 않기",
}
JUNGLE_STANCE = "첫 캠프 → 3캠프 후 강가 시야, 5:00 드래곤·8:00 유충 전 해당 라인 커버"


def lane_stance(my_cls: ChampClass, role: str, opp_cls: Optional[ChampClass] = None) -> str:
    if (role or "") == "JUNGLE":
        base = JUNGLE_STANCE
    else:
        base = LANE_STANCE.get(my_cls.primary_class, LANE_STANCE["fighter"])
    extra = ""
    if opp_cls is not None and role != "JUNGLE":
        if opp_cls.ranged and not my_cls.ranged:
            extra = " · 상대가 원거리 → 미니언 뒤에서 2렙 먼저"
        elif opp_cls.is_assassin and my_cls.is_squishy:
            extra = " · 상대 암살자 → 타워 쪽 사거리 유지"
        elif opp_cls.is_tank and not my_cls.is_tank:
            extra = " · 상대 탱커 → 짧은 교환 반복, 긴 싸움 피하기"
        elif my_cls.ranged and not opp_cls.ranged:
            extra = " · 상대 근접 → 사거리 유지하며 CS 칠 때 견제"
    return base + extra


def team_stance(my_cls: ChampClass) -> str:
    return TEAM_STANCE.get(my_cls.primary_class, TEAM_STANCE["fighter"])


# ---------------------------------------------------------------- 라인별 팁 (시간 조건: (최소, 최대) 초)
ROLE_TIPS = {
    "TOP": [
        (0, 240, "탑: 1웨이브 6마리 + 2웨이브 근접 1마리 = 레벨 2 선취 타이밍"),
        (150, 480, "탑: 상대 정글 첫 갱은 2:30~3:30 — 3분 전에 강가 와드"),
        (420, 1500, "탑: 웨이브를 타워 쪽으로 말고(빅웨이브) 귀환해 손실 줄이기"),
        (600, 1500, "탑: 상대 점멸이 빠졌을 때만 킬각, 아니면 CS 우선"),
    ],
    "MID": [
        (0, 240, "미드: 2웨이브 후 레벨 2 먼저 찍고 짧은 교환"),
        (270, 600, "미드: 6레벨 궁 생기는 순간이 첫 킬각 — 상대 궁 유무 확인"),
        (480, 1500, "미드: 상대가 로밍 가면 미니언 밀고 따라가거나 타워 대미지"),
        (300, 1200, "미드: 강가 와드로 드래곤·유충 합류 시간 확보"),
    ],
    "BOTTOM": [
        (0, 300, "원딜: 2웨이브에 레벨 2 먼저 찍는 타이밍이 가장 강함"),
        (240, 1500, "원딜: 서폿 CC가 빠진 뒤에만 교환, CS 손실 < 체력 손실"),
        (270, 360, "원딜: 5:00 드래곤 전에 라인 밀고 합류 준비"),
        (420, 1500, "원딜: 상대 정글러가 봇에 보이기 전엔 강가 쪽으로 붙지 않기"),
    ],
    "UTILITY": [
        (0, 240, "서폿: 부쉬 장악 + 2:55 강가 와드, 5:00 드래곤 시야"),
        (120, 420, "서폿: 2레벨 타이밍에 CC 걸면 원딜과 함께 킬각"),
        (300, 1500, "서폿: 원딜이 CS 칠 때 상대 원딜 견제 들어가기"),
        (60, 1500, "서폿: 와드 갱신 — 강가·드래곤 핏"),
    ],
    "JUNGLE": [
        (0, 240, "정글: 첫 풀캠 후 가장 가까운 라인 갱 또는 강가 와드"),
        (240, 330, "정글: 5:00 첫 드래곤 전에 봇/미드 라인 위치 확인"),
        (420, 540, "정글: 8:00 공허유충 전에 탑/미드 합류 각 보기"),
        (300, 1500, "정글: 상대 정글 첫 리쉬 방향으로 3캠프 카정 각"),
    ],
}
DEFAULT_TIPS = [
    (0, 1500, "라인전: 상대 스킬이 빠진 뒤에 CS·교환 — 스킬 쿨이 곧 킬각"),
    (0, 1500, "원거리 미니언(파란 원)은 마법 저항, 포탑 어그로는 미니언/챔프 타격 시 전환"),
]


def pick_tip(role, game_time, index=0):
    """시간대에 맞는 팁 하나를 순환 선택."""
    pool = [t[2] for t in ROLE_TIPS.get(role or "", []) if t[0] <= game_time <= t[1]]
    if not pool:
        pool = [t[2] for t in DEFAULT_TIPS if t[0] <= game_time <= t[1]] or [DEFAULT_TIPS[0][2]]
    return pool[index % len(pool)]


def opening_brief(my_name, opp_name, role, opp_inferred=False):
    lane = {"TOP": "탑", "JUNGLE": "정글", "MIDDLE": "미드", "BOTTOM": "원딜", "UTILITY": "서폿"}.get(role or "", "라인")
    if not opp_name:
        return "%s %s전 시작" % (my_name, lane)
    tail = " (상대 라인 추정)" if opp_inferred else ""
    return "%s vs %s %s전 시작%s" % (my_name, opp_name, lane, tail)
