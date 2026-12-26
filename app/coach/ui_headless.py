# -*- coding: utf-8 -*-
"""헤드리스(콘솔) 실행 — tkinter 없이 엔진·알림·음성 로그를 그대로 확인용(테스트/목 모드)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from . import config


@dataclass
class HeadlessResult:
    ticks: int = 0
    alerts: List[object] = field(default_factory=list)
    lane_calls: List[tuple] = field(default_factory=list)   # (t, kind, reason)
    team_calls: List[tuple] = field(default_factory=list)
    gold_lines: List[tuple] = field(default_factory=list)
    answers: List[tuple] = field(default_factory=list)
    status_lines: List[str] = field(default_factory=list)
    spoken: List[str] = field(default_factory=list)


def _emit(out, line):
    if out is not None:
        out(line)


def _status_block(upd):
    gt = config.fmt_time(upd.game_time)
    me = upd.snap.me
    parts = ["[%s]" % gt]
    if me is not None:
        parts.append("%s Lv%d CS%d KDA %s" % (me.champion_ko, upd.snap.level, me.cs, me.kda_text))
    if upd.gold is not None:
        parts.append("예상 골드차 %s" % upd.gold.short)
    if upd.lane_call is not None:
        parts.append("라인=%s" % upd.lane_call.label)
    if upd.team_call is not None:
        parts.append("한타=%s" % upd.team_call.label)
    return " ".join(parts)


def run_mock_headless(engine, frames, speed=None, out=print, status_every=30.0, result=None):
    """프레임 목록을 순서대로 엔진에 넣는다. speed(배속)가 있으면 실제 시간도 흘려보낸다."""
    res = result or HeadlessResult()
    start = time.time()
    last_status = -1e9
    last_lane = ""
    last_team = ""
    last_gold = None
    for f in frames:
        if speed:
            target = start + f.t / speed
            now = time.time()
            if target > now:
                time.sleep(min(target - now, 2.0))
        for act in f.actions:
            if act == "mark_jungler":
                engine.mark_enemy_jungler()
        for q in f.asks:
            ans = engine.ask(q)
            res.answers.append((f.t, q, ans))
        upd = engine.on_snapshot(f.raw)
        res.ticks += 1
        gt = upd.game_time
        for a in upd.alerts:
            res.alerts.append(a)
            flag = " [TTS]" if a.speak else ""
            _emit(out, "  %s %s%s  %s" % (config.fmt_time(a.gtime), ("<%s> " % a.label) if a.label else "", flag, a.text))
        if upd.lane_call is not None and upd.lane_call.kind != last_lane:
            last_lane = upd.lane_call.kind
            res.lane_calls.append((gt, upd.lane_call.kind, upd.lane_call.reason))
            _emit(out, "    라인전 %s (%s) — %s" % (upd.lane_call.label, upd.lane_call.numbers, upd.lane_call.reason))
        if upd.team_call is not None and upd.team_call.kind != last_team:
            last_team = upd.team_call.kind
            res.team_calls.append((gt, upd.team_call.kind, upd.team_call.reason))
            _emit(out, "    한타   %s (%s) — %s" % (upd.team_call.label, upd.team_call.numbers, upd.team_call.reason))
        gold_key = (upd.gold.diff if upd.gold else None)
        if upd.gold is not None and (last_gold is None or abs(gold_key - last_gold) >= 300):
            last_gold = gold_key
            res.gold_lines.append((gt, upd.gold.summary))
            _emit(out, "    골드   %s" % upd.gold.summary)
        if gt - last_status >= status_every:
            last_status = gt
            line = _status_block(upd)
            res.status_lines.append(line)
            _emit(out, line)
            if upd.objectives:
                _emit(out, "    오브젝트: " + " | ".join(t.display for t in upd.objectives))
    tts = getattr(engine, "tts", None)
    if tts is not None and hasattr(tts, "spoken"):
        res.spoken = list(tts.spoken)
    return res


def run_live_headless(engine, source, duration=None, out=print, status_every=30.0):
    """라이브 소스(백그라운드 스레드)에서 이벤트를 받아 콘솔 출력."""
    res = HeadlessResult()
    source.start()
    last_status = -1e9
    start = time.time()
    try:
        while True:
            if duration and time.time() - start > duration:
                break
            for kind, payload in source.poll():
                if kind == "game":
                    upd = engine.on_snapshot(payload)
                    res.ticks += 1
                    for a in upd.alerts:
                        res.alerts.append(a)
                        _emit(out, "  %s %s%s  %s" % (a.time_text, ("<%s> " % a.label) if a.label else "", " [TTS]" if a.speak else "", a.text))
                    if upd.lane_call is not None:
                        _emit(out, "    라인전 %s — %s / 한타 %s — %s" % (upd.lane_call.label, upd.lane_call.reason, upd.team_call.label, upd.team_call.reason))
                    if upd.game_time - last_status >= status_every:
                        last_status = upd.game_time
                        _emit(out, _status_block(upd))
                elif kind == "champ_select" and payload is not None:
                    _emit(out, "  챔프 선택: 내 픽 %s · 적 픽 %s" % (payload.my_champion_key or "-", ", ".join(payload.enemy_champions) or "-"))
                elif kind == "disconnected":
                    _emit(out, "  게임 종료/연결 끊김 — 대기 중")
            time.sleep(0.05)
    except KeyboardInterrupt:
        pass
    finally:
        source.stop()
    return res
