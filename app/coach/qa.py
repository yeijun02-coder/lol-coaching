# -*- coding: utf-8 -*-
"""간단 Q&A — 거대한 AI가 아니라 키워드 규칙 기반 응답.

'뭐 사요?', '갱 조심해?', '용 언제?', '지금 싸워?' 같은 질문에 현재 상태로 답한다.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from . import config


@dataclass
class QAContext:
    game_time: float = 0.0
    lane_call: object = None
    team_call: object = None
    gold: object = None
    objectives: list = field(default_factory=list)
    build: object = None
    gank_remaining: float = 0.0
    hp_pct: float = 1.0
    mana_pct: float = 1.0
    has_mana: bool = True
    current_gold: float = 0.0
    cs_diff: int = 0
    role: str = ""
    my_cls: object = None
    opp_cls: object = None
    lane_stance_text: str = ""
    team_stance_text: str = ""
    data: object = None


def _obj(ctx, key):
    for t in ctx.objectives or []:
        if getattr(t, "key", "") == key:
            return t
    return None


def _obj_line(t):
    if t is None:
        return "정보 없음"
    note = (" — " + t.note) if getattr(t, "note", "") else ""
    return t.display + note


def answer(question: str, ctx: QAContext) -> str:
    q = (question or "").lower().replace(" ", "")

    def has(*words):
        return any(w in q for w in words)

    # 1) 싸움 판단
    if has("싸워", "싸울", "교환", "킬각", "들어가", "한타", "딜교", "견제각", "분위기"):
        if ctx.lane_call is None or ctx.team_call is None:
            return "아직 게임 데이터가 없어 판단할 수 없어요. 게임에 들어가면 바로 알려드릴게요."
        return (
            "라인전(1:1): %s — %s / 한타(%s): %s — %s"
            % (ctx.lane_call.label, ctx.lane_call.reason, ctx.team_call.numbers, ctx.team_call.label, ctx.team_call.reason)
        )

    # 2) 갱 / 정글
    if has("갱", "정글러", "정글"):
        if ctx.gank_remaining > 0:
            return "갱 조심! 적 정글러 포착 후 %d초 지났어요. 30초 창이 끝날 때까지 사리세요." % int(config.GANK_WINDOW_SEC - ctx.gank_remaining)
        if ctx.game_time < 210:
            return "아직 적 정글러 포착 표시가 없어요. 첫 갱은 보통 2:30~3:30 — 3분 전에 강가 와드 깔고, 정글러 보이면 '적 정글 포착' 버튼을 눌러 주세요."
        return "지금은 적 정글러 포착 표시가 없어요(안전 보장은 아님). 정글러 보이면 '적 정글 포착' 버튼을 누르면 30초간 갱 주의로 판단해요."

    # 3) 오브젝트
    if has("용", "드래곤"):
        return "드래곤: " + _obj_line(_obj(ctx, "dragon"))
    if has("바론"):
        return "바론: " + _obj_line(_obj(ctx, "baron"))
    if has("전령"):
        return "전령: " + _obj_line(_obj(ctx, "herald"))
    if has("유충", "공허", "그럽"):
        return "공허유충: " + _obj_line(_obj(ctx, "grubs"))
    if has("오브젝트", "언제"):
        lines = [_obj_line(_obj(ctx, k)) for k in ("dragon", "baron", "herald", "grubs")]
        return " / ".join(lines)

    # 4) 빌드/아이템
    if has("뭐사", "뭐살", "사요", "템", "아이템", "빌드", "장비", "방어템"):
        if ctx.build is None or not ctx.build.picks:
            return "챔프 정보가 부족해 추천을 못 만들고 있어요."
        picks = ", ".join("%s(%d)" % (p.name, p.cost) for p in ctx.build.picks if not p.owned) or ", ".join(p.name for p in ctx.build.picks)
        why = ctx.build.picks[0].why if ctx.build.picks else ""
        return "%s → 추천: %s. (%s) %s" % (ctx.build.summary, picks, why, "보유 골드 %d." % int(ctx.current_gold))

    # 5) 골드
    if has("골드"):
        if ctx.gold is None:
            return "상대 라이너 정보가 없어 골드 차이를 추정할 수 없어요."
        return "%s — 아이템 가치+CS×%d+킬×%d+어시스트×%d로 추정한 값이에요(오차 ±%d, 적 미사용 골드 모름)." % (
            ctx.gold.summary, config.GOLD_PER_CS, config.GOLD_PER_KILL, config.GOLD_PER_ASSIST, config.GOLD_EST_ERROR
        )

    # 6) CS / 파밍
    if has("cs", "라스트힛", "미니언", "파밍"):
        d = ctx.cs_diff
        if d > 0:
            return "CS는 내가 %d개 앞서요. 이대로 유지하고 상대가 CS 칠 때 견제." % d
        if d < 0:
            return "CS가 %d개 뒤져요. 라스트힛·미니언 웨이브 정리에 집중하세요." % (-d)
        return "CS는 동률이에요. 다음 웨이브 정리와 리콜 타이밍을 챙기세요."

    # 7) 와드/시야
    if has("와드", "시야"):
        return "와드: 3분(110초)마다 갱신, 강가·드래곤 핏 우선. 유충/전령 시간대엔 탑쪽 강가 부쉬."

    # 8) 리콜/귀환
    if has("리콜", "귀환", "상점"):
        nxt = ctx.build.next_item if ctx.build is not None else None
        if nxt:
            if ctx.current_gold >= nxt.cost:
                return "보유 골드 %d — 지금 리콜해서 '%s'(%d) 살 수 있어요." % (int(ctx.current_gold), nxt.name, nxt.cost)
            return "보유 골드 %d — 다음 추천템 '%s'(%d)까지 %d골드 남았어요. 웨이브 밀고 리콜." % (
                int(ctx.current_gold), nxt.name, nxt.cost, max(0, nxt.cost - int(ctx.current_gold))
            )
        return "보유 골드 %d — 웨이브 밀고 리콜해 아이템 사세요." % int(ctx.current_gold)

    # 9) 레벨 / 스파이크
    if has("레벨", "2렙", "스파이크", "언제강", "타이밍"):
        return "레벨 2 타이밍: 1웨이브 6마리 + 2웨이브 근접 1마리. 6레벨 궁 생길 때가 첫 킬각입니다."

    # 10) 마나/체력
    if has("마나", "체력", "피"):
        mana = "마나 %d%%" % int(ctx.mana_pct * 100) if ctx.has_mana else "마나 없음"
        return "내 체력 %d%% · %s." % (int(ctx.hp_pct * 100), mana)

    # 11) 위치/스탠스
    if has("어디서", "어디에", "위치", "자리", "포지션", "스탠스", "플랭"):
        return "라인전 자리: %s / 한타 자리: %s" % (ctx.lane_stance_text, ctx.team_stance_text)

    # 12) 상성/픽
    if has("카운터", "상성", "뭘골라", "뭘픽", "누가유리", "픽"):
        if ctx.data is not None and ctx.opp_cls is not None and ctx.opp_cls.id:
            c = ctx.data.counter_for(ctx.opp_cls.id)
            if c["picks"]:
                names = ", ".join(ko for _, ko in c["picks"])
                return "상대 %s 상성 추천 픽: %s — %s (일반 상식 기반, 통계 아님)" % (ctx.opp_cls.ko, names, c["why"])
        return "상대 챔프를 알면 상성 추천이 가능해요. 챔프 선택 칸에 상대 챔프 이름을 넣어 주세요."

    # 기본
    return "규칙 기반 Q&A라서 아는 질문만 답해요. 예: '지금 싸워?', '뭐 사요?', '갱 조심해?', '용 언제?', '바론 언제?', '골드 차이?', '어디 서?', '상성 픽'"
