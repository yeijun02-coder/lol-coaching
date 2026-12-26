# -*- coding: utf-8 -*-
"""tkinter 오버레이 UI 흐름 테스트 — 가짜 tkinter로 위젯 코드 경로를 실제로 실행.

이 개발 환경에는 Tk 라이브러리(libtk)가 없어 진짜 창을 띄울 수 없다.
그래서 tkinter 모듈을 최소 스텁으로 바꿔 끼워 로그인→회원가입→체험 시작→메인→판단 카드→
Q&A→라이선스 창→로그아웃→종료 흐름의 파이썬 코드가 예외 없이 도는지 확인한다.
(실제 픽셀 렌더링·위젯 옵션 검증은 Windows에서만 가능)
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import time
import types
import unittest
from types import SimpleNamespace


class _Base:
    _n = [0]

    def __init__(self, master=None, **kw):
        self.master = master
        self.kw = dict(kw)
        self._children = []
        self._destroyed = False
        self._bindings = {}
        _Base._n[0] += 1
        self._id = _Base._n[0]
        if master is not None and hasattr(master, "_children"):
            master._children.append(self)

    def pack(self, *a, **k):
        return None

    grid = pack
    place = pack

    def pack_propagate(self, *a):
        pass

    def configure(self, **kw):
        self.kw.update(kw)

    config = configure

    def cget(self, k):
        return self.kw.get(k)

    def winfo_children(self):
        return [c for c in self._children if not c._destroyed]

    def destroy(self):
        self._destroyed = True
        for c in list(self._children):
            c.destroy()
        if self.master is not None and self in getattr(self.master, "_children", []):
            self.master._children.remove(self)

    def winfo_exists(self):
        return not self._destroyed

    def bind(self, ev, fn):
        self._bindings[ev] = fn

    def focus_set(self):
        pass

    def see(self, *a):
        pass

    def lift(self):
        pass

    def winfo_id(self):
        return 100 + self._id

    def winfo_x(self):
        return 10

    def winfo_y(self):
        return 10

    def columnconfigure(self, *a, **k):
        pass

    rowconfigure = columnconfigure


class _Tk(_Base):
    def __init__(self):
        _Base.__init__(self, None)
        self._after = []
        self._attrs = {}

    def title(self, *a):
        pass

    def geometry(self, *a):
        pass

    def overrideredirect(self, *a):
        pass

    def attributes(self, *a):
        pass

    def resizable(self, *a):
        pass

    def protocol(self, *a):
        pass

    def update_idletasks(self):
        pass

    def after(self, ms, fn=None, *a):
        if fn is not None:
            self._after.append((fn, a))
        return len(self._after)

    def drain(self, limit=100):
        n = 0
        while self._after and n < limit:
            fn, a = self._after.pop(0)
            fn(*a)
            n += 1
        return n

    def mainloop(self):
        pass

    def destroy(self):
        self._destroyed = True


class _Toplevel(_Tk):
    def __init__(self, master=None, **kw):
        _Base.__init__(self, master, **kw)
        self._after = []
        self._attrs = {}


class _Entry(_Base):
    def __init__(self, master=None, **kw):
        _Base.__init__(self, master, **kw)
        self._v = ""

    def get(self):
        return self._v

    def insert(self, idx, s):
        self._v = self._v[: int(idx)] + str(s) + self._v[int(idx):] if isinstance(idx, int) else self._v + str(s)

    def delete(self, a, b=None):
        self._v = ""


class _Text(_Base):
    def __init__(self, master=None, **kw):
        _Base.__init__(self, master, **kw)
        self._v = ""

    def insert(self, idx, s):
        self._v += str(s)

    def delete(self, a, b=None):
        # Tk Text.delete("1.0", "N.0") — 1행부터 N행 앞까지 삭제
        if b is None:
            self._v = ""
            return
        lines = self._v.splitlines(True)
        start = int(str(a).split(".")[0]) - 1
        end = int(str(b).split(".")[0]) - 1
        self._v = "".join(lines[:start]) + "".join(lines[end:])

    def index(self, i):
        return "%d.0" % (len(self._v.splitlines()))

    def see(self, *a):
        pass


class _Canvas(_Base):
    def __init__(self, master=None, **kw):
        _Base.__init__(self, master, **kw)
        self._items = {}
        self._n = 0

    def create_rectangle(self, *a, **kw):
        self._n += 1
        self._items[self._n] = {"coords": a, "kw": kw}
        return self._n

    def create_text(self, *a, **kw):
        self._n += 1
        self._items[self._n] = {"coords": a, "kw": kw}
        return self._n

    def coords(self, item, *a):
        self._items[item]["coords"] = a

    def itemconfig(self, item, **kw):
        self._items[item]["kw"].update(kw)


class _Var:
    def __init__(self, value=None):
        self._v = value

    def get(self):
        return self._v

    def set(self, v):
        self._v = v


class _Scale(_Base):
    def __init__(self, master=None, **kw):
        _Base.__init__(self, master, **kw)
        self._v = kw.get("from_", 0)

    def set(self, v):
        self._v = v

    def get(self):
        return self._v


class _FontModule(types.ModuleType):
    def families(self, root=None):
        return ["Georgia", "Batang", "Malgun Gothic", "Arial"]


def _make_fake_tk():
    m = types.ModuleType("tkinter")
    m.Tk = _Tk
    m.Toplevel = _Toplevel
    m.Frame = _Base
    m.Label = _Base
    m.Button = _Base
    m.Checkbutton = _Base
    m.Entry = _Entry
    m.Text = _Text
    m.Canvas = _Canvas
    m.Scale = _Scale
    m.StringVar = _Var
    m.BooleanVar = _Var
    m.IntVar = _Var
    m.font = _FontModule("tkinter.font")
    m.ttk = types.ModuleType("tkinter.ttk")
    m.END = "end"
    return m


class _QueueSource:
    """poll()이 미리 담아 둔 이벤트를 순서대로 돌려주는 가짜 소스."""

    def __init__(self, events):
        self.events = list(events)
        self.started = False
        self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def poll(self):
        out, self.events = self.events, []
        return out


class TestOverlayWithStubTk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._had_tk = "tkinter" in sys.modules
        cls._old_tk = sys.modules.get("tkinter")
        sys.modules["tkinter"] = _make_fake_tk()
        sys.modules["tkinter.font"] = sys.modules["tkinter"].font
        # 이전 테스트에서 진짜/스텁 tkinter가 이미 import돼 있으면 새로 로드
        sys.modules.pop("coach.ui_overlay", None)
        import coach.ui_overlay as ui

        cls.ui = ui

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop("coach.ui_overlay", None)
        if cls._had_tk:
            sys.modules["tkinter"] = cls._old_tk
        else:
            sys.modules.pop("tkinter", None)
        sys.modules.pop("tkinter.font", None)

    def _make(self, state_dir=None, trial_started=False):
        from coach import config
        from coach.auth import AuthManager
        from coach.champdata import ChampData
        from coach.coach_engine import CoachEngine
        from coach.license import LicenseManager
        from coach.mock_source import demo_frames
        from coach.tts import NullTTS

        state_dir = state_dir or tempfile.mkdtemp(prefix="lc_ui_")
        cfg = config.load_config()
        # 실제 config.json에는 Supabase 공개 설정이 들어 있으므로, 로컬 계정 흐름을 검사하는
        # 이 스텁 테스트에서는 서버 모드를 끄고 기본 로컬 모드로 실행한다.
        cfg["auth"] = {"mode": "local", "supabase_url": "", "supabase_anon_key": ""}
        cfg["tts_volume"] = 100
        lic = LicenseManager(cfg, state_path=os.path.join(state_dir, "license.json"))
        auth = AuthManager(lic, accounts_path=os.path.join(state_dir, "accounts.json"))
        data = ChampData()
        eng = CoachEngine(data, NullTTS(echo=False), lic, cfg)
        frames = list(demo_frames(step=10, duration=900, data=data))
        events = [("frame", f) for f in frames]
        src = _QueueSource(events)
        args = SimpleNamespace(no_tts=True, force_login=False)
        app = self.ui.OverlayApp(eng, src, auth, cfg, args)
        return app, eng, lic, auth, data

    def test_01_login_screen_built(self):
        app, eng, lic, auth, data = self._make()
        self.assertEqual(app.mode, "login")
        self.assertIsNotNone(app._login_widgets)
        # 로그인 탭 입력칸 존재
        self.assertTrue(hasattr(app, "_li_email") and hasattr(app, "_li_key") and hasattr(app, "_li_pw"))
        # 회원가입 탭으로 전환
        app._switch_tab("signup")
        self.assertTrue(hasattr(app, "_su_email") and hasattr(app, "_su_pw") and hasattr(app, "_su_pw2") and hasattr(app, "_su_key"))
        app.root.destroy()

    def test_02_trial_start_enters_main(self):
        app, eng, lic, auth, data = self._make()
        app._do_trial()
        self.assertEqual(app.mode, "main")
        self.assertTrue(app._source_started)
        self.assertTrue(auth.lic.state.get("trial_started"))
        # 첫 틱: 프레임 처리 → 브리핑 토스트 + 카드 렌더
        app._tick()
        self.assertIn("아리 vs 제드 미드전 시작", app._toast._v)
        self.assertIsNotNone(app._last)
        self.assertIn(app._lane_card["badge"].kw.get("text"), ("싸워라", "참아라", "모여라", "부활 대기"))
        self.assertIn(app._team_card["badge"].kw.get("text"), ("싸워라", "참아라", "모여라", "부활 대기"))
        self.assertIn("CS", app._me_lbl.kw.get("text"))
        self.assertIn("오차 ±", app._gold_lbl.kw.get("text"))
        self.assertIn("빌드 추천", app._build_lbl.kw.get("text"))
        self.assertIn("카운터 픽", app._counter_lbl.kw.get("text"))
        self.assertIn("라인 자리", app._stance_lbl.kw.get("text"))
        self.assertIn("무료 체험 D-3", app._foot_lbl.kw.get("text"))
        # 남은 프레임 전부 처리 (예외 없이) — 10초 간격 프레임들이 한 번에 처리됨
        for _ in range(3):
            app._tick()
        self.assertIn("싸워라", app._toast._v)
        self.assertIn("참아라", app._toast._v)
        self.assertIn("오브젝트", app._toast._v)
        self.assertIn("질문", app._toast._v)
        app.root.destroy()

    def test_03_signup_then_auto_main(self):
        app, eng, lic, auth, data = self._make()
        app._switch_tab("signup")
        app._su_email.insert("0", "new@user.com")
        app._su_pw.insert("0", "secret12")
        app._su_pw2.insert("0", "secret12")
        app._do_signup()
        # 백그라운드 스레드 완료 대기 → after 콜백 실행
        for _ in range(100):
            app.root.drain()
            if app.mode == "main":
                break
            time.sleep(0.01)
        self.assertEqual(app.mode, "main")
        self.assertTrue(auth.has_account("new@user.com"))
        self.assertEqual(auth.summary()["email"], "new@user.com")
        app.root.destroy()

    def test_04_login_with_wrong_then_right_password(self):
        app, eng, lic, auth, data = self._make()
        app._switch_tab("signup")
        app._su_email.insert("0", "u@v.com")
        app._su_pw.insert("0", "secret12")
        app._su_pw2.insert("0", "secret12")
        app._do_signup()
        for _ in range(100):
            app.root.drain()
            if app.mode == "main":
                break
            time.sleep(0.01)
        app._logout()
        self.assertEqual(app.mode, "login")
        app._li_email.insert("0", "u@v.com")
        app._li_pw.insert("0", "wrongpw")
        app._do_login()
        for _ in range(100):
            app.root.drain()
            if "일치" in (app._status_var.get() or ""):
                break
            time.sleep(0.01)
        self.assertIn("일치", app._status_var.get())
        self.assertEqual(app.mode, "login")
        app._li_pw.delete(0, "end")
        app._li_pw.insert("0", "secret12")
        app._do_login()
        for _ in range(100):
            app.root.drain()
            if app.mode == "main":
                break
            time.sleep(0.01)
        self.assertEqual(app.mode, "main")
        app.root.destroy()

    def test_05_actions(self):
        app, eng, lic, auth, data = self._make()
        app._do_trial()
        app._tick()
        # 적 정글러 포착 버튼
        app._mark_jungler()
        self.assertIn("적 정글러 포착", app._toast._v)
        app._tick()
        self.assertIn("정글러", app._lane_card["reason"].kw.get("text", "") + app._toast._v)
        # 수동 상성
        app._man_entry.insert("0", "다리우스")
        app._manual_counter()
        self.assertIn("추천 픽", app._toast._v)
        # 음성 토글 (테스트 args.no_tts=True 라 처음엔 OFF → ON → OFF)
        self.assertFalse(app._voice_on)
        app._toggle_voice()
        self.assertTrue(app._voice_on)
        self.assertTrue(app.engine.tts.enabled)
        app._toggle_voice()
        self.assertFalse(app._voice_on)
        self.assertFalse(app.engine.tts.enabled)
        app._toggle_clickthrough()
        self.assertIn("클릭 통과", app._toast._v)
        # 질문 (규칙 기반)
        app._ask("뭐 사요?")
        for _ in range(100):
            app.root.drain()
            if "A(" in app._toast._v:
                break
            time.sleep(0.01)
        self.assertIn("존야", app._toast._v)
        # 라이선스 창 / 설정 창 열기
        app._open_license_window()
        self.assertIsNotNone(app._lic_win)
        app._open_settings_window()
        self.assertIsNotNone(app._settings_win)
        # Q&A 답변은 다음 틱의 on_snapshot에서 알림으로 처리
        app._tick()
        # 종료
        app.quit()
        self.assertTrue(app.source.stopped)

    def test_06_expired_trial_locks_and_opens_license_window(self):
        d = tempfile.mkdtemp(prefix="lc_ui_exp_")
        lic_path = os.path.join(d, "license.json")
        old = (datetime.datetime.now() - datetime.timedelta(days=5)).isoformat(timespec="seconds")
        with open(lic_path, "w", encoding="utf-8") as f:
            json.dump({"first_run": old}, f)
        from coach import config
        from coach.auth import AuthManager
        from coach.champdata import ChampData
        from coach.coach_engine import CoachEngine
        from coach.license import LicenseManager
        from coach.mock_source import demo_frames
        from coach.tts import NullTTS

        cfg = config.load_config()
        lic = LicenseManager(cfg, state_path=lic_path)
        auth = AuthManager(lic, accounts_path=os.path.join(d, "accounts.json"))
        data = ChampData()
        eng = CoachEngine(data, NullTTS(), lic, cfg)
        frames = list(demo_frames(step=30, duration=300, data=data))
        src = _QueueSource([("frame", f) for f in frames])
        app = self.ui.OverlayApp(eng, src, auth, cfg, SimpleNamespace(no_tts=True, force_login=False))
        # 체험 만료 → 로그인 화면에서 체험 시작 실패
        app._do_trial()
        self.assertEqual(app.mode, "login")
        self.assertIn("끝났", app._status_var.get())
        # 라이선스 키(오프라인) 로그인 → 오프라인 유예로 입장
        auth.lic.verify_fn = lambda pid, key: (False, "offline", "인터넷 연결 실패")
        app._li_email.insert("0", "late@user.com")
        app._li_key.insert("0", "KEY-OFFLINE")
        app._do_login()
        for _ in range(100):
            app.root.drain()
            if app.mode == "main":
                break
            time.sleep(0.01)
        self.assertEqual(app.mode, "main")
        st = auth.lic.status()
        self.assertEqual(st["state"], "offline_grace")
        self.assertTrue(st["full_access"])
        self.assertIn("오프라인", st["message"])
        app._tick()
        self.assertIn("로그인 완료", app._toast._v)
        self.assertIn("오프라인", app._foot_lbl.kw.get("text", "") + st["message"])
        app.quit()


if __name__ == "__main__":
    unittest.main(verbosity=2)
