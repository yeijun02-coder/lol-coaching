# -*- coding: utf-8 -*-
"""음성 안내 — Windows SAPI(System.Speech)를 PowerShell로 비동기 호출.

- 말하는 동안 다음 요청이 오면 오래된 것부터 버리고 최신 것만 읽는다(지연 누적 방지).
- Windows가 아니면 콘솔 출력으로 대체(목 모드 테스트용).
- 모든 실패는 조용히 무시하고 앱은 계속 돈다.
"""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import time

PS_SCRIPT = (
    "Add-Type -AssemblyName System.Speech; "
    "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
    "$s.Rate = 2; "
    "$v = 100; if ($env:LINE_COACH_TTS_VOL) { [void][int]::TryParse($env:LINE_COACH_TTS_VOL, [ref]$v) }; "
    "$s.Volume = [Math]::Max(0, [Math]::Min(100, $v)); "
    "$s.Speak($env:LINE_COACH_TTS)"
)


class BaseTTS:
    def __init__(self, enabled=True, min_gap=0.0, log=None):
        self.enabled = enabled
        self.min_gap = min_gap
        self.log = log

    def speak(self, text, force=False):
        raise NotImplementedError

    def set_enabled(self, flag):
        self.enabled = bool(flag)

    def close(self):
        pass


class NullTTS(BaseTTS):
    """음성 꺼짐/테스트용 — 했던 말을 기록만 한다."""

    def __init__(self, enabled=True, echo=False):
        super().__init__(enabled)
        self.spoken = []
        self.echo = echo

    def speak(self, text, force=False):
        if not self.enabled or not text:
            return
        self.spoken.append(text)
        if self.echo:
            print("[TTS] " + text, flush=True)
        if self.log:
            self.log("TTS: " + text)


class SapiTTS(BaseTTS):
    """Windows 전용 — PowerShell + System.Speech. 스레드 하나에서 순서대로 읽는다."""

    def __init__(self, enabled=True, min_gap=2.5, log=None, volume=100):
        super().__init__(enabled, min_gap, log)
        self._q = queue.Queue(maxsize=3)
        self.spoken = []
        self._last = 0.0
        self._stop = False
        self._warned = False
        self.volume = max(0, min(100, int(volume if volume is not None else 100)))
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def set_enabled(self, flag):
        super().set_enabled(flag)
        if not flag:
            self._drain()

    def _drain(self):
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def speak(self, text, force=False):
        if not self.enabled or not text:
            return
        now = time.time()
        if not force and now - self._last < self.min_gap:
            return
        # 밀린 것 버리고 최신만
        try:
            while self._q.full():
                self._q.get_nowait()
        except queue.Empty:
            pass
        try:
            self._q.put_nowait(text)
            self._last = now
        except queue.Full:
            pass

    def _run(self):
        while not self._stop:
            try:
                text = self._q.get(timeout=0.3)
            except queue.Empty:
                continue
            if not self.enabled or not text:
                continue
            self.spoken.append(text)
            if self.log:
                self.log("TTS: " + text)
            try:
                env = dict(os.environ)
                env["LINE_COACH_TTS"] = text
                env["LINE_COACH_TTS_VOL"] = str(self.volume)
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_SCRIPT],
                    env=env,
                    timeout=20,
                    creationflags=creationflags,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception as exc:  # noqa: BLE001 - 음성 실패로 앱이 멈추면 안 됨
                if not self._warned:
                    self._warned = True
                    if self.log:
                        self.log("TTS 오류(계속 진행): %s" % exc)
                time.sleep(0.2)

    def close(self):
        self._stop = True
        try:
            self._q.put_nowait("")
        except queue.Full:
            pass


def make_tts(enabled=True, min_gap=2.5, log=None, prefer_sapi=None, volume=100):
    """Windows면 SAPI, 아니면 콘솔 대체(NullTTS echo)."""
    if prefer_sapi is None:
        prefer_sapi = (sys.platform == "win32")
    if not prefer_sapi:
        return NullTTS(enabled=enabled, echo=True if enabled else False)
    if shutil.which("powershell") is None and shutil.which("pwsh") is None:
        return NullTTS(enabled=enabled, echo=True if enabled else False)
    tts = SapiTTS(enabled=enabled, min_gap=min_gap, log=log, volume=volume)
    tts.log = log
    return tts
