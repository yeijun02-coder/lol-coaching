# -*- coding: utf-8 -*-
"""LOL(내부 별칭 LineCoach) 공통 설정값.

숫자 상수(오브젝트 스폰 시간, 골드 추정 계수 등)는 패치가 바뀌면 달라질 수 있으므로
전부 이 파일 한 곳에 모아 둔다. README에도 같은 내용을 적어 두었다.
"""
from __future__ import annotations

import copy
import json
import os
import sys

APP_NAME = "LOL 코칭"
APP_NAME_EN = "LineCoach"
APP_TAGLINE = "LoL 실시간 라인·한타 코치"
VERSION = "1.0.0"

# ---------------------------------------------------------------- 경로
if getattr(sys, "frozen", False):
    # PyInstaller(onefile)로 묶인 Windows 실행 파일: 데이터는 _MEIPASS 임시 폴더에 풀리고,
    # 번들 config.json은 기본값으로 읽되 사용자 설정은 ~/.linecoach/config.json에 저장한다.
    BASE_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    DATA_DIR = os.path.join(BASE_DIR, "data")
    FIXTURES_DIR = os.path.join(BASE_DIR, "fixtures")
    BUNDLED_CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
    STATE_DIR = os.path.join(os.path.expanduser("~"), ".linecoach")
    CONFIG_PATH = os.path.join(STATE_DIR, "config.json")
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    DATA_DIR = os.path.join(BASE_DIR, "data")
    FIXTURES_DIR = os.path.join(BASE_DIR, "fixtures")
    BUNDLED_CONFIG_PATH = None
    CONFIG_PATH = os.path.join(BASE_DIR, "config.json")
    STATE_DIR = os.path.join(os.path.expanduser("~"), ".linecoach")
DEFAULT_STATE_PATH = os.path.join(STATE_DIR, "license.json")

# ---------------------------------------------------------------- 라이브 클라이언트
LIVE_CLIENT_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"
LIVE_CLIENT_TIMEOUT = 1.5
POLL_INTERVAL_SEC = 1.0          # Live Client Data 폴링 주기(초)

# ---------------------------------------------------------------- 오브젝트 타이머 (패치 26.x 서머너스 리프트 기준, 2026-12 확인)
PATCH_TIMER_NOTE = "패치 26.x 기준 (2026-12)"
DRAGON_FIRST_SPAWN = 5 * 60      # 첫 드래곤 5:00
DRAGON_RESPAWN = 5 * 60          # 드래곤 처치 후 5:00
ELDER_RESPAWN = 6 * 60           # 장로 드래곤 스폰/리스폰 6:00
BARON_FIRST_SPAWN = 20 * 60      # 바론 20:00 (패치 26.1에서 25:00 -> 20:00)
BARON_RESPAWN = 6 * 60           # 바론 리스폰 6:00
HERALD_FIRST_SPAWN = 15 * 60     # 전령 15:00
HERALD_DESPAWN = 19 * 60 + 45    # 전령 19:45 사라짐
VOIDGRUBS_FIRST_SPAWN = 8 * 60   # 공허유충 8:00
VOIDGRUBS_DESPAWN = 14 * 60 + 45 # 공허유충 14:45 사라짐
OBJECTIVE_WARN_SECS = (60, 30)   # 스폰 N초 전 알림
OBJECTIVE_APPROACH_SEC = 45      # 이 시간 안에 오브젝트가 뜨면 "모여라" 판단
SOUL_DRAGONS = 4                 # 드래곤 4개 → 영혼, 이후 장로

# ---------------------------------------------------------------- 골드 추정 계수 (패치 26.x 대략값)
GOLD_PER_CS = 21                 # 미니언 1개 평균 골드 (근접~원거리 평균)
GOLD_PER_KILL = 300              # 킬 기본 골드 (첫 킬 400, 연속킬/셧다운 보너스는 미반영)
GOLD_PER_ASSIST = 100            # 어시스트 평균 기대값
GOLD_EST_ERROR = 500             # 표시용 오차 범위(±)
GOLD_AHEAD_FIGHT = 300           # 라인전 "교환 걸어도 된다" 기준 예상 골드 우위
GOLD_BEHIND_HOLD = -500          # 라인전 "교환 참아라" 기준 예상 골드 열세
TEAM_GOLD_FIGHT = 2000           # 한타 "싸워도 된다" 팀 예상 골드 우위
TEAM_GOLD_HOLD = -2000           # 한타 "참아라" 팀 예상 골드 열세

# ---------------------------------------------------------------- 전투 판단 임계값
HP_HIGH = 0.70                   # 이 이상이면 "체력 충분"
HP_LOW = 0.40                    # 이 이하이면 사리기
HP_CRITICAL = 0.35
MANA_LOW = 0.20
GANK_WINDOW_SEC = 30             # "적 정글러 포착" 후 갱 주의 시간(초)
GANK_COOLDOWN_REMIND = 10        # 갱 주의 종료 알림
DEAD_RESPAWN_SIGNIFICANT = 12    # 한타 판단에서 "의미 있는 사망"으로 보는 부활 시간(초)
WARD_REMIND_INTERVAL = 110       # 와드 리마인더 주기(초)
CS_WARN_BEHIND = 15              # 상대보다 CS 이만큼 뒤지면 경고
CS_WARN_COOLDOWN = 120
FIGHT_SPEAK_COOLDOWN = 25        # 같은 계열 "싸워라/참아라" 음성 최소 간격(초)
TTS_MIN_GAP = 2.5                # 음성 최소 간격(초)

# ---------------------------------------------------------------- 라이벌 API / Gumroad
RIOT_API_KEY_ENV = "RIOT_API_KEY"
RIOT_DEFAULT_REGION = "kr"
GUMROAD_VERIFY_URL = "https://api.gumroad.com/v2/licenses/verify"
OFFLINE_LICENSE_GRACE_DAYS = 7   # 오프라인일 때 저장된 키로 계속 허용하는 기간
REVERIFY_INTERVAL_DAYS = 3
TRIAL_DAYS_DEFAULT = 3
PRICE_TEXT_DEFAULT = "3일 무료 체험 · 이후 월 15,000원"

# ---------------------------------------------------------------- 포지션
POSITION_KO = {
    "TOP": "탑",
    "JUNGLE": "정글",
    "MIDDLE": "미드",
    "BOTTOM": "원딜",
    "UTILITY": "서폿",
    "": "미지정",
    "NONE": "미지정",
}
POSITION_ORDER = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]

# ---------------------------------------------------------------- 설정 파일 기본값
DEFAULT_CONFIG = {
    "product_id": "",
    "purchase_url": "https://noirvault27.gumroad.com/l/linecoach",
    "trial_days": TRIAL_DAYS_DEFAULT,
    "price_text": PRICE_TEXT_DEFAULT,
    "region": RIOT_DEFAULT_REGION,
    "lockfile_path": "",
    "company": "NoirVault",
    # AI 대화(선택) — 비워 두면 규칙 기반 Q&A만 사용
    "llm_provider": "gemini",            # "gemini" | "openai"(OpenAI 호환 base_url)
    "llm_api_key": "",                   # 각 사용자가 설정 화면에서 직접 입력 (하드코딩 금지)
    "llm_model": "gemini-2.5-flash",
    "llm_base_url": "https://api.openai.com/v1",
    # 음성
    "tts_volume": 100,
    "voice_input": True,
    "hotkeys": True,
    # 계정/서버 로그인 — supabase_url·supabase_anon_key가 채워지면 Supabase Auth(원격) 모드로 자동 전환,
    # 비어 있으면 이 PC에만 저장되는 로컬 계정 모드로 동작.
    "auth": {
        "mode": "local",          # "local" | "supabase"
        "supabase_url": "",
        "supabase_anon_key": "",
    },
}

GEMINI_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
LLM_MAX_TOKENS = 160
LLM_TIMEOUT_SEC = 12.0
# 푸시투토크 기본 키: Right Ctrl (VK 0xA3). 핫키 Ctrl+Alt+V 로도 시작 가능.
VK_RCONTROL = 0xA3


def load_config(path=None):
    """config.json을 읽는다. 없으면 기본값을 반환(파일을 만들지는 않음)."""
    if path:
        paths = [path]
    elif BUNDLED_CONFIG_PATH:
        paths = [BUNDLED_CONFIG_PATH, CONFIG_PATH]   # 번들 기본값 → 사용자 설정 순서로 덮어쓰기
    else:
        paths = [CONFIG_PATH]
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    for p in paths:
        try:
            with open(p, "r", encoding="utf-8") as f:
                user = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(user, dict):
            for k, v in user.items():
                if v is None:
                    continue
                if k == "auth" and isinstance(v, dict):
                    merged = dict(cfg.get("auth", {}))
                    merged.update(v)
                    cfg["auth"] = merged
                else:
                    cfg[k] = v
    return cfg


def save_config(cfg, path=None):
    path = path or CONFIG_PATH
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return True
    except OSError:
        return False


def fmt_time(seconds):
    """초 -> 'M:SS' (음수는 0:00)."""
    try:
        s = int(max(0, round(float(seconds))))
    except (TypeError, ValueError):
        return "0:00"
    return "%d:%02d" % (s // 60, s % 60)
