# -*- coding: utf-8 -*-
"""Windows 전역 단축키(선택 기능) — ctypes RegisterHotKey.

  Ctrl+Alt+L : 오버레이 클릭 통과 켜기/끄기
  Ctrl+Alt+G : 적 정글러 포착 (30초 갱 주의)
  Ctrl+Alt+T : 음성 켜기/끄기
  Ctrl+Alt+Q : 질문 입력칸으로 포커스

Windows가 아니거나 등록이 실패하면 조용히 비활성화되고, UI 버튼으로 같은 일을 할 수 있다.
"""
from __future__ import annotations

import sys

WM_HOTKEY = 0x0312
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
PM_REMOVE = 0x0001

DEFAULT_BINDINGS = {
    "toggle_clickthrough": 0x4C,   # L
    "mark_jungler": 0x47,          # G
    "toggle_voice": 0x54,          # T
    "focus_ask": 0x51,             # Q
}


class HotkeyManager:
    def __init__(self, bindings=None):
        self.bindings = bindings or DEFAULT_BINDINGS
        self.available = False
        self._ids = {}
        self._user32 = None
        self._msg_cls = None

    def _init(self):
        if sys.platform != "win32":
            return False
        try:
            import ctypes
            from ctypes import wintypes

            self._ctypes = ctypes
            self._user32 = ctypes.windll.user32
            self._msg_cls = wintypes.MSG
            return True
        except Exception:  # noqa: BLE001
            return False

    def register(self, callbacks):
        """callbacks: {'toggle_clickthrough': fn, ...}"""
        if not self._init():
            return False
        ok_any = False
        idx = 1
        for name, vk in self.bindings.items():
            cb = callbacks.get(name)
            if cb is None:
                continue
            if self._user32.RegisterHotKey(None, idx, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
                self._ids[idx] = cb
                ok_any = True
            idx += 1
        self.available = ok_any
        return ok_any

    def poll(self):
        """tkinter after() 루프에서 주기적으로 호출 — 등록한 핫키 메시지를 처리."""
        if not self.available:
            return
        try:
            ctypes = self._ctypes
            msg = self._msg_cls()
            while self._user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                if msg.message == WM_HOTKEY:
                    cb = self._ids.get(int(msg.wParam))
                    if cb:
                        cb()
        except Exception:  # noqa: BLE001
            self.available = False

    def unregister(self):
        if not self.available:
            return
        for i in list(self._ids):
            try:
                self._user32.UnregisterHotKey(None, i)
            except Exception:  # noqa: BLE001
                pass
        self._ids = {}
        self.available = False
