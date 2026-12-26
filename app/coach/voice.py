# -*- coding: utf-8 -*-
"""음성 질문(푸시투토크) — Windows 기본 음성 인식(System.Speech SpeechRecognitionEngine).

- Right Ctrl을 누르고 있으면 듣기 시작(키 누름 감지: GetAsyncKeyState 폴링), 말을 멈추면
  자동으로 인식이 끝난다(EndSilenceTimeout 0.8초, 최대 7초).
- 핫키 Ctrl+Alt+V / UI의 '말하기' 버튼으로도 시작 가능.
- ko-KR 인식기가 없으면 '__NO_KO__' → UI에 "한국어 음성 인식 팩 필요" 안내 후 텍스트 입력으로 폴백.
- Windows가 아니면 사용 불가(available False) → 텍스트 입력만.
"""
from __future__ import annotations

import subprocess
import sys
import threading

from . import config

PS_RECOGNIZE = r"""
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
try {
  Add-Type -AssemblyName System.Speech
  $ci = New-Object System.Globalization.CultureInfo('ko-KR')
  $has = $false
  foreach ($i in [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers()) {
    if ($i.Culture.Name -eq 'ko-KR') { $has = $true }
  }
  if (-not $has) { [Console]::Out.WriteLine('__NO_KO__'); exit 0 }
  $r = New-Object System.Speech.Recognition.SpeechRecognitionEngine($ci)
  $r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  $r.SetInputToDefaultAudioDevice()
  $r.InitialSilenceTimeout = [TimeSpan]::FromSeconds(5)
  $r.BabbleTimeout = [TimeSpan]::FromSeconds(5)
  $r.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(800)
  $res = $r.Recognize([TimeSpan]::FromSeconds(7))
  if ($res -ne $null -and $res.Text) { [Console]::Out.WriteLine($res.Text) } else { [Console]::Out.WriteLine('__EMPTY__') }
} catch {
  [Console]::Out.WriteLine('__ERR__ ' + $_.Exception.Message)
}
"""


class VoiceListener:
    def __init__(self, on_text=None, on_status=None, enabled=True, runner=None):
        self.on_text = on_text
        self.on_status = on_status
        self.enabled = enabled
        self._runner = runner or self._run_ps
        self._busy = False
        self._prev_down = False
        self._lock = threading.Lock()
        self.last_text = ""

    @property
    def available(self):
        return sys.platform == "win32"

    @property
    def listening(self):
        return self._busy

    def _status(self, msg):
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:  # noqa: BLE001
                pass

    def start(self):
        """듣기 시작(이미 듣는 중이면 무시)."""
        if not self.enabled:
            self._status("음성 질문이 꺼져 있어요 (설정에서 켜기)")
            return False
        with self._lock:
            if self._busy:
                return False
            self._busy = True
        self._status("듣는 중… 말해 주세요")
        t = threading.Thread(target=self._work, daemon=True)
        t.start()
        return True

    def _work(self):
        try:
            text = self._runner()
        except Exception as exc:  # noqa: BLE001
            text = "__ERR__ %s" % exc
        finally:
            with self._lock:
                self._busy = False
        text = (text or "").strip()
        if text == "__NO_KO__":
            self._status("한국어 음성 인식 팩이 필요해요 — Windows 설정 > 시간 및 언어 > 음성에서 '한국어 음성 인식' 설치, 또는 텍스트로 질문")
        elif text == "__EMPTY__" or not text:
            self._status("못 들었어요 — 다시 말하거나 텍스트로 질문")
        elif text.startswith("__ERR__"):
            self._status("음성 인식 오류 — 텍스트로 질문 (%s)" % text[7:].strip()[:80])
        else:
            self.last_text = text
            self._status("질문 인식: " + text)
            if self.on_text:
                try:
                    self.on_text(text)
                except Exception:  # noqa: BLE001
                    pass

    def _run_ps(self):
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", PS_RECOGNIZE],
            timeout=25,
            creationflags=creationflags,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        out = p.stdout.decode("utf-8", "replace").strip().splitlines()
        return out[-1].strip() if out else "__EMPTY__"

    def poll(self):
        """tk after() 루프에서 주기 호출 — Right Ctrl 누름 감지(푸시투토크)."""
        if not self.available or not self.enabled:
            return
        try:
            import ctypes

            down = bool(ctypes.windll.user32.GetAsyncKeyState(config.VK_RCONTROL) & 0x8000)
        except Exception:  # noqa: BLE001
            return
        if down and not self._prev_down:
            self.start()
        self._prev_down = down
