# -*- coding: utf-8 -*-
"""LOL tkinter UI — 로그인/회원가입 화면 + 항상 위 오버레이(게임 화면 위에 띄우는 작은 창).

Windows 전용 기능(클릭 통과, 전역 단축키, 푸시투토크)은 실패하면 조용히 꺼지고 버튼으로 대체한다.
"""
from __future__ import annotations

import ctypes
import sys
import threading
import webbrowser

import tkinter as tk

from . import config
from .hotkeys import HotkeyManager
from .voice import VoiceListener

# ---------------------------------------------------------------- 색/글꼴
BG = "#0f1720"
PANEL = "#17212b"
PANEL2 = "#1e2a36"
LINE = "#2a3745"
TEXT = "#e6edf3"
DIM = "#8b98a5"
ACCENT = "#3b82f6"
GREEN = "#22c55e"
RED = "#ef4444"
AMBER = "#f1c40f"
GRAY = "#5b6670"
GOLD = "#c8aa6e"
GOLD_HI = "#f0e6d2"
FONT = "Malgun Gothic"
_DISPLAY_FAMILY = None


def _display_font(root, size, weight="bold"):
    """제목용 세리프 폰트(시스템에 있는 것 중에서). LoL 공식 폰트는 쓰지 않음 — Georgia/Batang 계열."""
    global _DISPLAY_FAMILY
    if _DISPLAY_FAMILY is None:
        _DISPLAY_FAMILY = "Georgia"
        try:
            import tkinter.font as tkfont

            fams = set(tkfont.families(root))
            for cand in ("Georgia", "Batang", "BatangChe", "Times New Roman", "Book Antiqua"):
                if cand in fams:
                    _DISPLAY_FAMILY = cand
                    break
        except Exception:  # noqa: BLE001
            pass
    return (_DISPLAY_FAMILY, size, weight)

TONE_BG = {"green": GREEN, "red": RED, "amber": AMBER, "gray": GRAY}
TONE_FG = {"green": "#04130a", "red": "#ffffff", "amber": "#1a1500", "gray": "#e6edf3"}


def _set_click_through(root, enable):
    """Windows: 창을 마우스 클릭 통과(WS_EX_TRANSPARENT)로 만든다. 실패하면 False."""
    if sys.platform != "win32":
        return False
    try:
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        WS_EX_TRANSPARENT = 0x00000020
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enable:
            ex = ex | WS_EX_LAYERED | WS_EX_TRANSPARENT
        else:
            ex = ex & ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, ex)
        return True
    except Exception:  # noqa: BLE001
        return False


class OverlayApp:
    def __init__(self, engine, source, auth, cfg, args=None, on_quit=None):
        self.engine = engine
        self.source = source
        self.auth = auth
        self.cfg = cfg or config.load_config()
        self.args = args
        self.on_quit = on_quit
        self.root = tk.Tk()
        self.root.title("%s — %s" % (config.APP_NAME, config.APP_TAGLINE))
        self.root.configure(bg=BG)
        self.mode = None
        self.champ_select = None
        self._last = None
        self._clickthrough = False
        self._voice_on = not getattr(args, "no_tts", False)
        self._drag = (0, 0)
        self._login_widgets = None
        self._status_var = None
        self._login_tab = "login"
        self._source_started = False
        self._ask_entry_widget = None
        self._voice = VoiceListener(
            on_text=lambda t: self.root.after(0, lambda: self._ask(t)),
            on_status=lambda m: self.root.after(0, lambda: self._on_voice_status(m)),
            enabled=bool(self.cfg.get("voice_input", True)),
        )
        self._hotkeys = HotkeyManager()
        self._lic_win = None
        self._settings_win = None

        res = None if getattr(args, "force_login", False) else auth.auto_login()
        if res is not None and res.ok:
            self.enter_main()
        else:
            self.show_login()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(200, self._tick)

    # ============================================================ 로그인 화면
    def show_login(self):
        self.mode = "login"
        self.root.overrideredirect(False)
        self.root.attributes("-topmost", False)
        self.root.geometry("400x600+120+80")
        self.root.resizable(False, False)
        if self._login_widgets is not None:
            self._login_widgets.destroy()
        f = tk.Frame(self.root, bg=BG)
        f.pack(fill="both", expand=True, padx=26, pady=22)
        self._login_widgets = f

        tk.Label(f, text=config.APP_NAME, bg=BG, fg=GOLD, font=_display_font(self.root, 28, "bold")).pack(anchor="w")
        tk.Label(f, text=config.APP_TAGLINE + " · " + config.APP_NAME_EN, bg=BG, fg=DIM, font=(FONT, 9)).pack(anchor="w")
        tk.Label(f, text=self.cfg.get("price_text", config.PRICE_TEXT_DEFAULT), bg=BG, fg=TEXT, font=(FONT, 10)).pack(anchor="w", pady=(8, 10))

        tabs = tk.Frame(f, bg=BG)
        tabs.pack(fill="x")
        self._tab_login_btn = tk.Button(tabs, text="로그인", command=lambda: self._switch_tab("login"), bg=PANEL, fg=TEXT, relief="flat", bd=0, font=(FONT, 9, "bold"), padx=14, pady=5)
        self._tab_login_btn.pack(side="left")
        self._tab_signup_btn = tk.Button(tabs, text="회원가입", command=lambda: self._switch_tab("signup"), bg=BG, fg=DIM, relief="flat", bd=0, font=(FONT, 9), padx=14, pady=5)
        self._tab_signup_btn.pack(side="left", padx=(4, 0))

        self._form = tk.Frame(f, bg=BG)
        self._form.pack(fill="x", pady=(12, 0))
        self._status_var = tk.StringVar(value="")
        self._auto_var = tk.BooleanVar(value=True)
        self._build_login_form("login")

        self._status_label = tk.Label(f, textvariable=self._status_var, bg=BG, fg=AMBER, font=(FONT, 9), wraplength=340, justify="left")
        self._status_label.pack(anchor="w", pady=(8, 4))
        tk.Label(f, text="계정은 이 PC에만 저장됩니다. (로컬 계정 · 서버 없음)", bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w", pady=(6, 0))
        tk.Label(f, text="회원가입은 이메일+비밀번호(로컬) 또는 라이선스 키로 로그인합니다.", bg=BG, fg=DIM, font=(FONT, 8), wraplength=340, justify="left").pack(anchor="w")

    def _switch_tab(self, tab):
        self._login_tab = tab
        for w in self._form.winfo_children():
            w.destroy()
        self._status_var.set("")
        self._tab_login_btn.config(bg=PANEL if tab == "login" else BG, fg=TEXT if tab == "login" else DIM, font=(FONT, 9, "bold") if tab == "login" else (FONT, 9))
        self._tab_signup_btn.config(bg=PANEL if tab == "signup" else BG, fg=TEXT if tab == "signup" else DIM, font=(FONT, 9, "bold") if tab == "signup" else (FONT, 9))
        self._build_login_form(tab)

    def _entry(self, parent, label, show=None):
        tk.Label(parent, text=label, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w", pady=(6, 2))
        e = tk.Entry(parent, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 10), show=show)
        e.pack(fill="x", ipady=4)
        return e

    def _build_login_form(self, tab):
        p = self._form
        if tab == "login":
            self._li_email = self._entry(p, "이메일")
            self._li_key = self._entry(p, "라이선스 키 (구독 키 — Gumroad에서 발급)")
            self._li_pw = self._entry(p, "또는 비밀번호 (로컬 계정 로그인)", show="*")
            tk.Checkbutton(p, text="자동 로그인", variable=self._auto_var, bg=BG, fg=DIM, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, font=(FONT, 9)).pack(anchor="w", pady=(6, 4))
            tk.Button(p, text="로그인", command=self._do_login, bg=ACCENT, fg="#ffffff", relief="flat", font=(FONT, 11, "bold"), pady=6).pack(fill="x", pady=(2, 6))
            tk.Button(p, text="3일 무료 체험 시작", command=self._do_trial, bg=PANEL2, fg=TEXT, relief="flat", font=(FONT, 10), pady=5).pack(fill="x", pady=(0, 6))
            tk.Button(p, text="구독하기 — 월 15,000원", command=self._open_purchase, bg=BG, fg=ACCENT, relief="flat", font=(FONT, 9, "underline"), cursor="hand2").pack(anchor="w")
        else:
            self._su_email = self._entry(p, "이메일")
            self._su_pw = self._entry(p, "비밀번호 (6자 이상)", show="*")
            self._su_pw2 = self._entry(p, "비밀번호 확인", show="*")
            self._su_key = self._entry(p, "(선택) 라이선스 키 — 있으면 구독까지 연동")
            tk.Checkbutton(p, text="자동 로그인", variable=self._auto_var, bg=BG, fg=DIM, selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, font=(FONT, 9)).pack(anchor="w", pady=(6, 4))
            tk.Button(p, text="회원가입", command=self._do_signup, bg=ACCENT, fg="#ffffff", relief="flat", font=(FONT, 11, "bold"), pady=6).pack(fill="x", pady=(2, 6))
            tk.Button(p, text="이미 계정이 있으면 로그인", command=lambda: self._switch_tab("login"), bg=BG, fg=ACCENT, relief="flat", font=(FONT, 9, "underline"), cursor="hand2").pack(anchor="w")

    def _start_state(self, st, msg):
        self._status_var.set(msg)
        st.config(fg=TEXT if "완료" in msg or "시작" in msg else AMBER)

    def _do_login(self):
        email = self._li_email.get().strip()
        key = self._li_key.get().strip()
        pw = self._li_pw.get()
        auto = self._auto_var.get()
        self._status_var.set("확인 중…")
        self.root.update_idletasks()

        def work():
            res = self.auth.login(email=email, password=pw, license_key=key, auto_login=auto)
            self.root.after(0, lambda: self._after_auth(res))

        threading.Thread(target=work, daemon=True).start()

    def _do_signup(self):
        email = self._su_email.get().strip()
        pw, pw2 = self._su_pw.get(), self._su_pw2.get()
        key = self._su_key.get().strip()
        auto = self._auto_var.get()
        self._status_var.set("가입 처리 중…")
        self.root.update_idletasks()

        def work():
            res = self.auth.signup(email, pw, pw2, license_key=key, auto_login=auto)
            self.root.after(0, lambda: self._after_auth(res))

        threading.Thread(target=work, daemon=True).start()

    def _do_trial(self):
        res = self.auth.start_trial()
        self._after_auth(res)

    def _after_auth(self, res):
        if self.mode != "login":
            return
        if res.ok:
            self._status_var.set(res.message)
            self.enter_main()
        else:
            self._status_var.set(res.message)

    def _open_purchase(self):
        url = self.cfg.get("purchase_url") or ""
        if url:
            webbrowser.open(url)
        else:
            self._status_var.set("구매 링크가 config.json에 없습니다.")

    # ============================================================ 메인 오버레이
    def enter_main(self):
        self.mode = "main"
        if self._login_widgets is not None:
            self._login_widgets.destroy()
            self._login_widgets = None
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        try:
            self.root.attributes("-alpha", 0.94)
        except Exception:  # noqa: BLE001
            pass
        self.root.geometry("432x790+40+30")
        self._build_main_ui()
        if self.source is not None and not self._source_started:
            self.source.start()
            self._source_started = True
        if self.cfg.get("hotkeys", True):
            self._hotkeys.register({
                "toggle_clickthrough": self._toggle_clickthrough,
                "mark_jungler": self._mark_jungler,
                "toggle_voice": self._toggle_voice,
                "focus_ask": self._focus_ask,
            })
        self._append_toast("로그인 완료 — 게임이 시작되면 자동으로 붙습니다.")
        st = self.auth.lic.status()
        if not st["full_access"]:
            self._append_toast(st["message"])
            self._open_license_window()

    def _btn(self, parent, text, cmd, small=True):
        return tk.Button(
            parent, text=text, command=cmd, bg=PANEL2, fg=TEXT, relief="flat", bd=0,
            font=(FONT, 8 if small else 9), padx=6, pady=2, activebackground=LINE, activeforeground=TEXT, cursor="hand2",
        )

    def _build_main_ui(self):
        for w in self.root.winfo_children():
            w.destroy()
        root = self.root

        # ---- 헤더 (드래그로 창 이동)
        head = tk.Frame(root, bg=PANEL, padx=10, pady=6)
        head.pack(fill="x")
        self._title_lbl = tk.Label(head, text=config.APP_NAME, bg=PANEL, fg=GOLD, font=_display_font(self.root, 15, "bold"))
        self._title_lbl.pack(side="left")
        self._time_lbl = tk.Label(head, text="게임 대기 중…", bg=PANEL, fg=DIM, font=(FONT, 9))
        self._time_lbl.pack(side="left", padx=(8, 0))
        tk.Button(head, text="✕", command=self.quit, bg=PANEL, fg=DIM, relief="flat", bd=0, font=(FONT, 10), padx=4).pack(side="right")
        self._btn(head, "설정", self._open_settings_window).pack(side="right", padx=2)
        self._btn(head, "통과", self._toggle_clickthrough).pack(side="right", padx=2)
        self._voice_btn = self._btn(head, "음성 ON" if self._voice_on else "음성 OFF", self._toggle_voice)
        self._voice_btn.pack(side="right", padx=2)
        for w in (head, self._title_lbl, self._time_lbl):
            w.bind("<Button-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        body = tk.Frame(root, bg=BG, padx=8, pady=6)
        body.pack(fill="both", expand=True)

        # ---- 판단 카드 2장 (라인전 1:1 / 한타 5:5)
        self._lane_card = self._make_card(body, "라인전")
        self._team_card = self._make_card(body, "한타")

        # ---- 상태(내 챔프/상대 라이너)
        st = tk.Frame(body, bg=PANEL, padx=8, pady=6)
        st.pack(fill="x", pady=(4, 0))
        self._me_lbl = tk.Label(st, text="내 챔프 —", bg=PANEL, fg=TEXT, font=(FONT, 9, "bold"), anchor="w")
        self._me_lbl.pack(fill="x")
        bars = tk.Frame(st, bg=PANEL)
        bars.pack(fill="x", pady=(2, 2))
        self._hp_canvas = tk.Canvas(bars, width=200, height=10, bg=PANEL2, highlightthickness=0)
        self._hp_canvas.pack(side="left")
        self._mana_canvas = tk.Canvas(bars, width=196, height=10, bg=PANEL2, highlightthickness=0)
        self._mana_canvas.pack(side="left", padx=(6, 0))
        self._hp_bar = self._hp_canvas.create_rectangle(0, 0, 0, 10, fill=GREEN, width=0)
        self._mana_bar = self._mana_canvas.create_rectangle(0, 0, 0, 10, fill=ACCENT, width=0)
        self._hp_txt = self._hp_canvas.create_text(4, 5, anchor="w", text="HP", fill=TEXT, font=(FONT, 7))
        self._mana_txt = self._mana_canvas.create_text(4, 5, anchor="w", text="MANA", fill=TEXT, font=(FONT, 7))
        self._opp_lbl = tk.Label(st, text="상대 라이너 —", bg=PANEL, fg=TEXT, font=(FONT, 9), anchor="w")
        self._opp_lbl.pack(fill="x")
        self._gold_lbl = tk.Label(st, text="예상 골드 차이 —", bg=PANEL, fg=AMBER, font=(FONT, 9), anchor="w", wraplength=400, justify="left")
        self._gold_lbl.pack(fill="x", pady=(2, 0))

        # ---- 오브젝트
        self._obj_lbl = tk.Label(body, text="오브젝트 —", bg=PANEL, fg=TEXT, font=(FONT, 8), anchor="w", justify="left", wraplength=404, padx=8, pady=4)
        self._obj_lbl.pack(fill="x", pady=(4, 0))

        # ---- 포지션(서는 자리) + 빌드 + 티어
        info = tk.Frame(body, bg=PANEL, padx=8, pady=5)
        info.pack(fill="x", pady=(4, 0))
        self._stance_lbl = tk.Label(info, text="", bg=PANEL, fg=TEXT, font=(FONT, 8), anchor="w", justify="left", wraplength=404)
        self._stance_lbl.pack(fill="x")
        self._build_lbl = tk.Label(info, text="빌드 추천 —", bg=PANEL, fg=TEXT, font=(FONT, 8), anchor="w", justify="left", wraplength=404)
        self._build_lbl.pack(fill="x", pady=(2, 0))
        self._counter_lbl = tk.Label(info, text="", bg=PANEL, fg=AMBER, font=(FONT, 8), anchor="w", justify="left", wraplength=404)
        self._counter_lbl.pack(fill="x")
        self._tier_lbl = tk.Label(info, text="티어 정보 —", bg=PANEL, fg=DIM, font=(FONT, 8), anchor="w", justify="left", wraplength=404)
        self._tier_lbl.pack(fill="x", pady=(2, 0))
        self._tip_lbl = tk.Label(info, text="", bg=PANEL, fg=DIM, font=(FONT, 8), anchor="w", justify="left", wraplength=404)
        self._tip_lbl.pack(fill="x", pady=(2, 0))

        # ---- 수동 상대 챔프(상성) + 적 정글러 포착
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(5, 0))
        tk.Label(row, text="상대 챔프", bg=BG, fg=DIM, font=(FONT, 8)).pack(side="left")
        self._man_entry = tk.Entry(row, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 9))
        self._man_entry.pack(side="left", fill="x", expand=True, padx=4, ipady=2)
        self._btn(row, "상성", self._manual_counter).pack(side="left")
        self._btn(row, "적 정글 포착", self._mark_jungler).pack(side="left", padx=(4, 0))

        # ---- 알림/대화 로그
        self._toast = tk.Text(body, height=7, bg=PANEL2, fg=TEXT, relief="flat", wrap="word", font=(FONT, 8), padx=6, pady=4, insertbackground=TEXT)
        self._toast.pack(fill="both", expand=True, pady=(5, 0))
        self._toast.configure(state="disabled")

        # ---- 질문 입력 + 말하기
        qrow = tk.Frame(body, bg=BG)
        qrow.pack(fill="x", pady=(5, 0))
        self._ask_entry_widget = tk.Entry(qrow, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 9))
        self._ask_entry_widget.pack(side="left", fill="x", expand=True, ipady=3)
        self._ask_entry_widget.bind("<Return>", lambda e: self._ask_from_entry())
        self._btn(qrow, "물어보기", self._ask_from_entry).pack(side="left", padx=(4, 0))
        self._mic_btn = self._btn(qrow, "🎤 말하기", self._start_listen)
        self._mic_btn.pack(side="left", padx=(4, 0))

        # ---- 푸터(요금제/체험/로그아웃)
        foot = tk.Frame(root, bg=PANEL, padx=8, pady=4)
        foot.pack(fill="x")
        self._foot_lbl = tk.Label(foot, text="", bg=PANEL, fg=DIM, font=(FONT, 8), anchor="w")
        self._foot_lbl.pack(side="left")
        self._btn(foot, "라이선스", self._open_license_window).pack(side="right")
        self._btn(foot, "로그아웃", self._logout).pack(side="right", padx=(0, 3))
        self._update_footer_label()

    def _make_card(self, parent, title):
        card = tk.Frame(parent, bg=PANEL, padx=8, pady=5)
        card.pack(fill="x", pady=(0, 4))
        top = tk.Label(card, text=title, bg=PANEL, fg=DIM, font=(FONT, 8), anchor="w")
        top.pack(fill="x")
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x")
        badge = tk.Label(row, text="—", bg=GRAY, fg="#e6edf3", font=(FONT, 15, "bold"), width=7, pady=4)
        badge.pack(side="left")
        reason = tk.Label(row, text="", bg=PANEL, fg=TEXT, font=(FONT, 9), anchor="w", justify="left", wraplength=312)
        reason.pack(side="left", padx=(8, 0), fill="x", expand=True)
        return {"card": card, "top": top, "badge": badge, "reason": reason}

    # ------------------------------------------------------------ 렌더링
    def _render(self, upd):
        self._last = upd
        if self.mode != "main" or upd is None:
            return
        snap = upd.snap
        # 헤더
        if snap is not None and snap.me is not None:
            self._time_lbl.config(text="%s · %s" % (config.fmt_time(upd.game_time), snap.game_mode or "게임 중"))
        elif upd.message:
            self._time_lbl.config(text=upd.message)

        # 판단 카드
        for key, card in (("lane_call", self._lane_card), ("team_call", self._team_card)):
            call = getattr(upd, key)
            if call is None:
                card["top"].config(text="라인전" if key == "lane_call" else "한타")
                card["badge"].config(text="—", bg=GRAY, fg="#e6edf3")
                card["reason"].config(text="")
                continue
            title = ("라인전" if key == "lane_call" else "한타") + (" · " + call.numbers if call.numbers else "")
            card["top"].config(text=title)
            card["badge"].config(text=call.label, bg=TONE_BG.get(call.tone, GRAY), fg=TONE_FG.get(call.tone, "#e6edf3"))
            card["reason"].config(text=call.reason)

        if snap is None or snap.me is None:
            self._me_lbl.config(text="게임 데이터 없음 — LoL 게임이 시작되면 자동으로 붙습니다")
            return

        me = snap.me
        self._me_lbl.config(text="내 %s  Lv%d  CS %d  KDA %s  ·  보유 골드 %d" % (
            me.champion_ko, snap.level, me.cs, me.kda_text, int(snap.current_gold)))
        hp_w = 200 * max(0.0, min(1.0, snap.hp_pct))
        self._hp_canvas.coords(self._hp_bar, 0, 0, hp_w, 10)
        self._hp_canvas.itemconfig(self._hp_txt, text="HP %d%%  %d/%d" % (int(snap.hp_pct * 100), int(snap.hp), int(snap.max_hp)))
        mana_w = 196 * max(0.0, min(1.0, snap.mana_pct))
        self._mana_canvas.coords(self._mana_bar, 0, 0, mana_w, 10)
        self._mana_canvas.itemconfig(self._mana_txt, text=("MANA %d%%" % int(snap.mana_pct * 100)) if snap.has_mana else (snap.resource_type or "자원 없음"))

        if snap.opp is not None:
            o = snap.opp
            inf = " (라인 추정)" if snap.opp_inferred else ""
            self._opp_lbl.config(text="상대 %s  Lv%d  CS %d  KDA %s%s" % (o.champion_ko, o.level, o.cs, o.kda_text, inf))
        else:
            self._opp_lbl.config(text="상대 라이너 — (포지션 정보 없음)")
        if upd.gold is not None:
            self._gold_lbl.config(text=upd.gold.summary + "  ·  팀 예상 골드차 %+d" % upd.team_gold_diff)
        else:
            self._gold_lbl.config(text="예상 골드 차이 — (상대 정보 없음) · 팀 예상 골드차 %+d" % upd.team_gold_diff)

        # 오브젝트
        if upd.objectives:
            order = ["dragon", "baron", "herald", "grubs"]
            by = {t.key: t for t in upd.objectives}
            parts = []
            for k in order:
                t = by.get(k)
                if t is not None:
                    parts.append("%s %s" % (t.name_ko, t.display.replace(t.name_ko + " ", "")))
            note = ""
            drag = by.get("dragon")
            if drag is not None and drag.note:
                note = "  (" + drag.note + ")"
            self._obj_lbl.config(text="오브젝트: " + " · ".join(parts) + note)

        self._stance_lbl.config(text="라인 자리: %s\n한타 자리: %s" % (upd.lane_stance, upd.team_stance))
        if upd.build is not None:
            picks = [p for p in upd.build.picks if not p.owned] or upd.build.picks
            ptxt = " / ".join("%s(%d)" % (p.name, p.cost) for p in picks[:3]) or "—"
            why = picks[0].why if picks else ""
            self._build_lbl.config(text="빌드 추천: %s → %s%s\n  (%s)" % (upd.build.summary, ptxt, (" · " + why) if why else "", upd.build.note))
        self._counter_lbl.config(text=upd.counter_text)
        self._tier_lbl.config(text="%s\n%s" % (upd.tier_mine or "티어 정보 — Riot API 키가 필요합니다 (설정에서 입력)", upd.tier_enemy or ""))
        self._tip_lbl.config(text="TIP " + upd.tip)
        self._update_footer_label()

    def _update_footer_label(self):
        try:
            st = self.auth.lic.status()
            ai = "AI 대화 ON" if (self.engine.llm is not None and getattr(self.engine.llm, "enabled", False)) else "AI 대화는 설정에서 키를 넣으면 켜져요"
            self._foot_lbl.config(text="%s · %s · %s" % (st["trial_label"], self.cfg.get("price_text", config.PRICE_TEXT_DEFAULT), ai))
        except Exception:  # noqa: BLE001
            pass

    def _append_toast(self, text):
        try:
            self._toast.configure(state="normal")
            self._toast.insert("end", text + "\n")
            # 로그가 길어지면 앞부분 삭제
            lines = int(self._toast.index("end-1c").split(".")[0])
            if lines > 80:
                self._toast.delete("1.0", "%d.0" % (lines - 80))
            self._toast.see("end")
            self._toast.configure(state="disabled")
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ tick
    def _tick(self):
        try:
            self._hotkeys.poll()
            self._voice.poll()
            if self.mode == "main" and self.source is not None:
                for kind, payload in self.source.poll():
                    if kind == "frame":
                        for act in payload.actions:
                            if act == "mark_jungler":
                                self.engine.mark_enemy_jungler()
                        for q in payload.asks:
                            self._ask(q)
                        upd = self.engine.on_snapshot(payload.raw)
                        self._show_alerts(upd)
                        self._render(upd)
                    elif kind == "game":
                        upd = self.engine.on_snapshot(payload)
                        self._show_alerts(upd)
                        self._render(upd)
                    elif kind == "champ_select":
                        self.champ_select = payload
                        if payload is not None:
                            self._render_champ_select(payload)
                    elif kind == "disconnected":
                        self._time_lbl.config(text="게임 연결 끊김 — 대기 중…")
                        self._append_toast("게임 종료/연결 끊김 — 다시 대기합니다.")
        except Exception as exc:  # noqa: BLE001 - UI 루프는 절대 죽으면 안 됨
            try:
                self._append_toast("[오류] %s" % exc)
            except Exception:  # noqa: BLE001
                pass
        self.root.after(200, self._tick)

    def _show_alerts(self, upd):
        for a in upd.alerts:
            self._append_toast("%s %s%s" % (a.time_text, ("[%s] " % a.label) if a.label else "", a.text))

    def _render_champ_select(self, st):
        data = self.engine.data
        lines = ["챔프 선택 중 — 내 포지션: %s · 내 픽: %s" % (
            config.POSITION_KO.get(st.my_position or "", "미지정"), data.ko(st.my_champion_key) if st.my_champion_key else "—")]
        if st.enemy_champions:
            lines.append("적 픽: " + ", ".join(data.ko(c) for c in st.enemy_champions))
            for cid in st.enemy_champions:
                c = data.counter_for(cid)
                if c["picks"]:
                    lines.append("  %s 상대 추천: %s — %s" % (data.ko(cid), ", ".join(ko for _, ko in c["picks"][:4]), c["why"]))
        self._append_toast(" / ".join(lines[:1]) + ("  " + " | ".join(lines[1:]) if len(lines) > 1 else ""))

    # ------------------------------------------------------------ 동작들
    def _toggle_voice(self):
        self._voice_on = not self._voice_on
        if self.engine.tts is not None:
            self.engine.tts.set_enabled(self._voice_on)
        try:
            self._voice_btn.config(text="음성 ON" if self._voice_on else "음성 OFF")
        except Exception:  # noqa: BLE001
            pass

    def _toggle_clickthrough(self):
        self._clickthrough = not self._clickthrough
        ok = _set_click_through(self.root, self._clickthrough)
        tip = "클릭 통과 %s (%s)" % ("ON" if self._clickthrough else "OFF", "Ctrl+Alt+L로 되돌리기" if ok else "이 환경에서는 미지원")
        self._append_toast(tip)
        if self.mode == "main" and not ok:
            self._clickthrough = False

    def _mark_jungler(self):
        if self.mode != "main":
            return
        self.engine.mark_enemy_jungler()
        self._append_toast("적 정글러 포착 — %d초 갱 주의" % config.GANK_WINDOW_SEC)

    def _focus_ask(self):
        if self.mode == "main" and self._ask_entry_widget is not None:
            try:
                self._ask_entry_widget.focus_set()
            except Exception:  # noqa: BLE001
                pass

    def _start_listen(self):
        if not self._voice.available:
            self._append_toast("음성 질문은 Windows에서만 돼요 — 아래 입력창에 텍스트로 물어보세요.")
            return
        if self._voice.start():
            self._append_toast("듣는 중… (또는 오른쪽 Ctrl을 누른 채로 말하세요)")

    def _on_voice_status(self, msg):
        self._append_toast("[음성] " + msg)

    def _ask_from_entry(self):
        if self.mode != "main" or self._ask_entry_widget is None:
            return
        q = self._ask_entry_widget.get().strip()
        if not q:
            return
        self._ask_entry_widget.delete(0, "end")
        self._ask(q)

    def _ask(self, question):
        if not question:
            return
        lic = self.auth.lic.status()
        if not lic["full_access"]:
            self._append_toast("[질문] " + lic["message"])
            return
        self._append_toast("듣는 중: " + question)
        snapshot_q = question

        def work():
            try:
                ans, source = self.engine.ask_smart(snapshot_q)
            except Exception as exc:  # noqa: BLE001
                ans, source = "오류: %s" % exc, "오류"
            self.root.after(0, lambda: self._append_toast("A(%s): %s" % (source, ans)))

        threading.Thread(target=work, daemon=True).start()

    def _manual_counter(self):
        txt = self._man_entry.get().strip()
        if not txt:
            return
        data = self.engine.data
        cid = data.resolve(txt)
        if not cid:
            self._append_toast("'%s' 챔프를 찾지 못했어요. 예: 다리우스, 제드, 아리" % txt)
            return
        c = data.counter_for(cid)
        if c["picks"]:
            self._append_toast("상대 %s → 추천 픽: %s — %s (일반 상식 기반, 승률 통계 아님)" % (
                data.ko(cid), ", ".join(ko for _, ko in c["picks"][:4]), c["why"]))
        else:
            self._append_toast("상대 %s — 준비된 상성 표가 없어 일반 원칙만: %s" % (data.ko(cid), "원거리엔 돌진 암살자/이니시, 탱커엔 %체력 딜러, 암살자엔 표적 CC"))

    def _logout(self):
        self.auth.logout()
        if self.mode == "main":
            self.mode = "login"
            self.root.overrideredirect(False)
            self.root.attributes("-topmost", False)
            self.show_login()

    # ------------------------------------------------------------ 라이선스 / 설정 창
    def _open_license_window(self):
        if self._lic_win is not None and self._lic_win.winfo_exists():
            self._lic_win.lift()
            return
        win = tk.Toplevel(self.root)
        self._lic_win = win
        win.title("라이선스")
        win.configure(bg=BG)
        win.attributes("-topmost", True)
        win.geometry("360x230")
        st = self.auth.lic.status()
        tk.Label(win, text="라이선스 키", bg=BG, fg=TEXT, font=(FONT, 12, "bold")).pack(anchor="w", padx=16, pady=(14, 2))
        info = tk.Label(win, text="%s — %s" % (st["trial_label"], st["message"] or "정상"), bg=BG, fg=AMBER, font=(FONT, 9), wraplength=320, justify="left")
        info.pack(anchor="w", padx=16)
        entry = tk.Entry(win, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 10))
        entry.pack(fill="x", padx=16, pady=(8, 4), ipady=4)
        msg = tk.Label(win, text="", bg=BG, fg=DIM, font=(FONT, 8), wraplength=320, justify="left")
        msg.pack(anchor="w", padx=16)

        def activate():
            key = entry.get().strip()
            if not key:
                msg.config(text="키를 입력해 주세요.")
                return
            msg.config(text="확인 중…")

            def work():
                ok, m, offline = self.auth.lic.activate(key)
                if ok:
                    self.auth.lic.state["email"] = self.auth.lic.state.get("email", "")
                    self.auth.lic._save()

                def done():
                    msg.config(text=m)
                    st2 = self.auth.lic.status()
                    info.config(text="%s — %s" % (st2["trial_label"], st2["message"] or "정상"))
                    self._update_footer_label()
                self.root.after(0, done)

            threading.Thread(target=work, daemon=True).start()

        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=10)
        tk.Button(btns, text="키 활성화", command=activate, bg=ACCENT, fg="#ffffff", relief="flat", font=(FONT, 9, "bold"), padx=10, pady=4).pack(side="left")
        tk.Button(btns, text="구독 페이지 열기", command=self._open_purchase, bg=PANEL2, fg=TEXT, relief="flat", font=(FONT, 9), padx=8, pady=4).pack(side="left", padx=(6, 0))

    def _open_settings_window(self):
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return
        win = tk.Toplevel(self.root)
        self._settings_win = win
        win.title("설정")
        win.configure(bg=BG)
        win.attributes("-topmost", True)
        win.geometry("400x430")
        fields = [
            ("Riot API 키 (티어 조회, 개발용 키는 24시간 만료)", "riot_api_key"),
            ("AI 대화: 제공자 (gemini 또는 openai)", "llm_provider"),
            ("AI 대화: 모델", "llm_model"),
            ("AI 대화: base URL (openai 호환)", "llm_base_url"),
            ("AI 대화: API 키 (비워 두면 규칙 기반만)", "llm_api_key"),
        ]
        entries = {}
        for label, key in fields:
            tk.Label(win, text=label, bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w", padx=16, pady=(8, 1))
            e = tk.Entry(win, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat", font=(FONT, 9))
            e.insert(0, str(self.cfg.get(key, "") or ""))
            e.pack(fill="x", padx=16, ipady=3)
            entries[key] = e
        tk.Label(win, text="음성 볼륨 (0~100)", bg=BG, fg=DIM, font=(FONT, 8)).pack(anchor="w", padx=16, pady=(8, 1))
        vol = tk.Scale(win, from_=0, to=100, orient="horizontal", bg=BG, fg=TEXT, highlightthickness=0, troughcolor=PANEL2, length=340)
        vol.set(int(self.cfg.get("tts_volume", 100) or 100))
        vol.pack(anchor="w", padx=16)
        msg = tk.Label(win, text="키는 이 PC의 config.json에만 저장됩니다.", bg=BG, fg=DIM, font=(FONT, 8))
        msg.pack(anchor="w", padx=16, pady=(6, 2))

        def save():
            for key, e in entries.items():
                self.cfg[key] = e.get().strip()
            self.cfg["tts_volume"] = int(vol.get())
            config.save_config(self.cfg)
            # 엔진 반영
            if self.engine.tts is not None and hasattr(self.engine.tts, "volume"):
                self.engine.tts.volume = int(vol.get())
            rk = self.cfg.get("riot_api_key", "")
            if self.engine.tier_service is not None:
                self.engine.tier_service.api_key = rk
                self.engine.tier_service._cache.clear()
            if self.engine.llm is not None:
                self.engine.llm.cfg = self.cfg
                self.engine.llm.provider = str(self.cfg.get("llm_provider", "gemini") or "gemini").lower()
                self.engine.llm.model = str(self.cfg.get("llm_model", "") or "")
                self.engine.llm.base_url = str(self.cfg.get("llm_base_url", "") or "").rstrip("/")
            self._update_footer_label()
            msg.config(text="저장 완료.")

        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=8)
        tk.Button(btns, text="저장", command=save, bg=ACCENT, fg="#ffffff", relief="flat", font=(FONT, 9, "bold"), padx=14, pady=4).pack(side="left")
        tk.Button(btns, text="닫기", command=win.destroy, bg=PANEL2, fg=TEXT, relief="flat", font=(FONT, 9), padx=10, pady=4).pack(side="left", padx=(6, 0))

    # ------------------------------------------------------------ 창 이동 / 종료
    def _drag_start(self, event):
        self._drag = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _drag_move(self, event):
        self.root.geometry("+%d+%d" % (event.x_root - self._drag[0], event.y_root - self._drag[1]))

    def quit(self):
        try:
            if self.source is not None:
                self.source.stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._hotkeys.unregister()
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.engine.tts is not None:
                self.engine.tts.close()
        except Exception:  # noqa: BLE001
            pass
        if self.on_quit is not None:
            try:
                self.on_quit()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.root.destroy()
        except Exception:  # noqa: BLE001
            pass

    def run(self):
        self.root.mainloop()
