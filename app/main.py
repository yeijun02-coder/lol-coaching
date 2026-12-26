#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LOL (LineCoach) — LoL 실시간 라인·한타 코치 실행 진입점.

사용 예:
  python main.py                      # 실제 게임 (Live Client Data 읽기 전용)
  python main.py --mock               # 데모 목 데이터로 UI 미리보기 (30배속)
  python main.py --mock --headless    # 데모를 콘솔로 빠르게 검증 (배속 없음)
  python main.py --mock replay --fixture fixtures/liveclientdata_sample.json --headless
"""
from __future__ import annotations

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from coach import config  # noqa: E402
from coach.auth import AuthManager  # noqa: E402
from coach.champdata import ChampData  # noqa: E402
from coach.coach_engine import CoachEngine  # noqa: E402
from coach.license import LicenseManager  # noqa: E402
from coach.llm import LLMClient  # noqa: E402
from coach.mock_source import Recorder, demo_frames, load_replay_frames  # noqa: E402
from coach.sources import LiveSource, MockSource  # noqa: E402
from coach.tier_lookup import TierService  # noqa: E402
from coach.tts import make_tts  # noqa: E402
from coach.ui_headless import run_live_headless, run_mock_headless  # noqa: E402


def build_parser():
    p = argparse.ArgumentParser(description="%s — %s" % (config.APP_NAME, config.APP_TAGLINE))
    p.add_argument("--mock", nargs="?", const="demo", choices=["demo", "replay"], default=None,
                   help="목 데이터 모드: demo(기본, 25분 가상 게임) 또는 replay(저장된 allgamedata JSON 재생)")
    p.add_argument("--fixture", default=None, help="replay용 JSON 파일 경로")
    p.add_argument("--speed", type=float, default=None, help="목 재생 배속 (headless 기본=최대, UI 기본=30)")
    p.add_argument("--duration", type=float, default=1500.0, help="demo 게임 길이(게임 초, 기본 1500=25분)")
    p.add_argument("--headless", action="store_true", help="UI 없이 콘솔로 실행")
    p.add_argument("--no-tts", action="store_true", help="음성 끄기")
    p.add_argument("--no-lcu", action="store_true", help="챔프 셀렉트(LCU) 읽기 끄기")
    p.add_argument("--lockfile", default=None, help="League of Legends lockfile 경로 직접 지정")
    p.add_argument("--region", default=None, help="Riot API 지역 (기본 kr)")
    p.add_argument("--state-file", default=None, help="라이선스/체험 상태 파일 경로 (기본 ~/.linecoach/license.json)")
    p.add_argument("--config", default=None, help="config.json 경로")
    p.add_argument("--record", default=None, help="라이브 모드에서 받은 프레임을 replay용 JSON으로 저장")
    p.add_argument("--ask", default=None, help="headless에서 지정 시각에 자동으로 물어볼 질문")
    p.add_argument("--ask-at", type=float, default=300.0, help="--ask 질문 시각(게임 초)")
    p.add_argument("--tiers-demo", action="store_true", help="목 모드에서 티어 표시 예시(가짜 데모 값)를 보여줌")
    p.add_argument("--force-login", action="store_true", help="자동 로그인 건너뛰고 로그인 화면부터")
    p.add_argument("--live-duration", type=float, default=None, help="headless 라이브 모드 실행 시간(초)")
    p.add_argument("--reset-state", action="store_true", help="테스트용: 상태 파일 삭제 후 시작")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    cfg = config.load_config(args.config)
    if args.region:
        cfg["region"] = args.region

    state_path = args.state_file or config.DEFAULT_STATE_PATH
    if args.reset_state:
        for p in (state_path, os.path.join(os.path.dirname(state_path), "accounts.json")):
            try:
                os.remove(p)
            except OSError:
                pass
    accounts_path = os.path.join(os.path.dirname(state_path) or ".", "accounts.json")

    lic = LicenseManager(cfg, state_path=state_path)
    auth = AuthManager(lic, accounts_path=accounts_path)

    data = ChampData()
    log_fn = (lambda s: print(s, flush=True)) if args.headless else None
    tts = make_tts(enabled=not args.no_tts, min_gap=config.TTS_MIN_GAP, log=log_fn, volume=cfg.get("tts_volume", 100))
    api_key = os.environ.get(config.RIOT_API_KEY_ENV, "") or str(cfg.get("riot_api_key", "") or "")
    tier_svc = TierService(api_key=api_key, region=cfg.get("region", config.RIOT_DEFAULT_REGION))
    llm_client = LLMClient(cfg)
    engine = CoachEngine(data, tts, lic, cfg, tier_svc, log_fn, llm_client)
    if args.tiers_demo:
        engine.set_tier_texts("우리 팀 · 골드 IV 평균 MMR 추정 1280 (데모 값)", "적 팀 · 실버 I 평균 MMR 추정 1100 (데모 값)")

    # ---- 목 모드
    if args.mock:
        if args.mock == "replay":
            fx = args.fixture or os.path.join(config.FIXTURES_DIR, "liveclientdata_sample.json")
            frames = load_replay_frames(fx)
        else:
            frames = list(demo_frames(step=1.0, duration=args.duration, data=data))
        if args.ask:
            for f in frames:
                if abs(f.t - args.ask_at) < 0.5:
                    f.asks.append(args.ask)
        if args.headless:
            print("%s v%s — MOCK(%s) 헤드리스 실행 · %d프레임 · 상태: %s" % (
                config.APP_NAME, config.VERSION, args.mock, len(frames), lic.status()["state"]), flush=True)
            if not lic.status()["full_access"]:
                print("무료 체험이 종료된 상태입니다 — 라이선스 키를 입력해야 코칭이 열립니다. (데모 출력은 계속)", flush=True)
            res = run_mock_headless(engine, frames, speed=(args.speed if args.speed else None), out=print)
            print("\n=== 요약 ===", flush=True)
            print("틱 %d · 알림 %d · 라인전 판단 변화 %d · 한타 판단 변화 %d · TTS %d" % (
                res.ticks, len(res.alerts), len(res.lane_calls), len(res.team_calls), len(res.spoken)), flush=True)
            print("라인전 판단 흐름:", " → ".join("%s(%s)" % (config.fmt_time(t), k) for t, k, _ in res.lane_calls), flush=True)
            print("한타 판단 흐름:", " → ".join("%s(%s)" % (config.fmt_time(t), k) for t, k, _ in res.team_calls), flush=True)
            if args.record:
                pass
            return 0
        source = MockSource(frames, speed=args.speed or 30.0, loop=True)
        from coach.ui_overlay import OverlayApp

        app = OverlayApp(engine, source, auth, cfg, args)
        app.run()
        return 0

    # ---- 라이브 모드
    recorder = Recorder(args.record) if args.record else None
    source = LiveSource(lockfile_path=args.lockfile or cfg.get("lockfile_path") or None,
                        use_lcu=not args.no_lcu, recorder=recorder)
    if args.headless:
        print("%s v%s — 라이브 모드(읽기 전용 Live Client Data) · 상태: %s" % (config.APP_NAME, config.VERSION, lic.status()["state"]), flush=True)
        run_live_headless(engine, source, duration=args.live_duration, out=print)
        if recorder is not None:
            recorder.save()
            print("프레임 저장:", args.record)
        return 0

    from coach.ui_overlay import OverlayApp

    app = OverlayApp(engine, source, auth, cfg, args)

    def _on_quit():
        if recorder is not None:
            recorder.save()

    app.on_quit = _on_quit
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
