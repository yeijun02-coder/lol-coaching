# -*- coding: utf-8 -*-
"""선택 기능: LLM 대화 코치 (키가 있을 때만).

- Google Gemini API(무료 등급 있음) 또는 OpenAI 호환 base_url.
- 키는 config.json(로컬 설정 파일) 또는 환경변수(GEMINI_API_KEY / OPENAI_API_KEY)에서 읽는다.
  코드에 하드코딩하지 않는다.
- 키가 없으면 앱은 규칙 기반 Q&A만으로 답하고 화면에 "AI 대화는 키를 넣으면 켜져요"를 표시한다.
- 질문할 때마다 현재 게임 상태 요약(챔프·시간·골드차·오브젝트·싸움 판단)을 시스템 프롬프트로 붙인다.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from . import config


def context_summary(upd):
    """CoachUpdate -> 짧은 한국어 게임 상태 요약 (LLM 시스템 프롬프트용)."""
    if upd is None or upd.snap is None or upd.snap.me is None:
        return "지금은 게임 데이터가 없습니다. 게임 중이 아니면 짧게 일반적인 LoL 조언만 하세요."
    s = upd.snap
    me = s.me
    lines = [
        "게임 시간 %s, 내 챔프 %s Lv%d, CS %d, KDA %s, 체력 %d%%, 마나 %d%%, 보유 골드 %d." % (
            config.fmt_time(s.game_time), me.champion_ko, s.level, me.cs, me.kda_text,
            int(s.hp_pct * 100), int(s.mana_pct * 100) if s.has_mana else 0, int(s.current_gold),
        ),
    ]
    if s.opp is not None:
        lines.append("상대 라이너 %s(%s) Lv%d CS %d KDA %s." % (
            s.opp.champion_ko, s.opp.position_ko, s.opp.level, s.opp.cs, s.opp.kda_text))
    if upd.gold is not None:
        lines.append("예상 골드차: %s." % upd.gold.summary)
    if upd.objectives:
        lines.append("오브젝트: " + " | ".join("%s %s" % (t.name_ko, t.display) for t in upd.objectives) + ".")
    if upd.lane_call is not None:
        lines.append("라인전 판단: %s — %s" % (upd.lane_call.label, upd.lane_call.reason))
    if upd.team_call is not None:
        lines.append("한타 판단: %s — %s" % (upd.team_call.label, upd.team_call.reason))
    if upd.gank_remaining > 0:
        lines.append("적 정글러 포착 후 %d초 지남(갱 주의)." % int(config.GANK_WINDOW_SEC - upd.gank_remaining))
    if upd.build is not None and upd.build.picks:
        lines.append("추천 아이템: " + ", ".join(p.name for p in upd.build.picks) + ".")
    lines.append("주의: 적 현재 체력·위치·스킬 쿨은 API로 알 수 없으므로 추측해서 단정하지 마세요.")
    return " ".join(lines)


SYSTEM_PROMPT = (
    "너는 리그 오브 레전드(롤) 실시간 코치 'LOL'이다. "
    "아래 게임 상태를 근거로 한국어로 1~3문장, 짧고 바로 행동할 수 있게 답한다. "
    "말로 읽어 주므로 이모지·영어·목록 기호를 쓰지 않는다. "
    "제공된 상태에 없는 사실(적 체력, 적 위치, 스킬 쿨다운, 승률 통계)은 모른다고 말한다. "
    "라인전은 1대1 교환·킬각, 한타는 팀 단위 5대5 구도로 구분해서 답한다."
)


class LLMClient:
    def __init__(self, cfg=None, timeout=None, opener=None):
        self.cfg = cfg or config.load_config()
        self.timeout = timeout or config.LLM_TIMEOUT_SEC
        self._opener = opener or urllib.request.build_opener()
        self.provider = str(self.cfg.get("llm_provider", "gemini") or "gemini").lower()
        self.model = str(self.cfg.get("llm_model", "") or "")
        self.base_url = str(self.cfg.get("llm_base_url", "") or "https://api.openai.com/v1").rstrip("/")
        self.api_key = ""

    @property
    def key(self):
        k = str(self.cfg.get("llm_api_key", "") or "").strip()
        if k:
            return k
        if self.provider == "gemini":
            return os.environ.get("GEMINI_API_KEY", "").strip()
        return os.environ.get("OPENAI_API_KEY", "").strip()

    @property
    def enabled(self):
        return bool(self.key)

    def _post(self, url, payload, headers):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=dict({"Content-Type": "application/json"}, **headers),
            method="POST",
        )
        resp = self._opener.open(req, timeout=self.timeout)
        try:
            body = resp.read().decode("utf-8", "replace")
        finally:
            close = getattr(resp, "close", None)
            if close is not None:
                close()
        return json.loads(body)

    def ask(self, question, state_text):
        """반환: (ok, text). 실패하면 (False, 오류메시지)."""
        if not self.enabled:
            return False, "AI 키 없음"
        system = SYSTEM_PROMPT + "\n\n[게임 상태] " + (state_text or "")
        try:
            if self.provider == "gemini":
                model = self.model or "gemini-2.5-flash"
                url = config.GEMINI_ENDPOINT % model
                payload = {
                    "system_instruction": {"parts": [{"text": system}]},
                    "contents": [{"role": "user", "parts": [{"text": question}]}],
                    "generationConfig": {"maxOutputTokens": config.LLM_MAX_TOKENS, "temperature": 0.5},
                }
                doc = self._post(url, payload, {"x-goog-api-key": self.key})
                cands = doc.get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                text = "".join(p.get("text", "") for p in parts).strip()
            else:
                url = self.base_url + "/chat/completions"
                payload = {
                    "model": self.model or "gpt-4o-mini",
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
                    "max_tokens": config.LLM_MAX_TOKENS,
                    "temperature": 0.5,
                }
                doc = self._post(url, payload, {"Authorization": "Bearer " + self.key})
                text = ((doc.get("choices") or [{}])[0].get("message") or {}).get("content", "").strip()
            if not text:
                return False, "AI가 빈 응답을 보냈습니다"
            return True, text.replace("\n", " ")
        except urllib.error.HTTPError as exc:
            code = exc.code
            if code in (401, 403):
                return False, "AI 키가 잘못되었거나 권한 없음(%s)" % code
            if code == 429:
                return False, "AI 요청 한도 초과(잠시 후 다시)"
            return False, "AI API 오류 %s" % code
        except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
            return False, "AI 연결 실패: %s" % getattr(exc, "reason", exc)
