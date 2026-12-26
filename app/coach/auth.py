# -*- coding: utf-8 -*-
"""로그인/회원가입 — 로컬 계정 모드와 Supabase Auth(원격 서버) 모드.

두 모드(자동 전환):
  - local   : 백엔드 없이 '이 PC에만 저장되는 로컬 계정'.
              계정 파일 ~/.linecoach/accounts.json, 비밀번호는 PBKDF2-HMAC-SHA256 해시만 저장(평문 금지).
  - supabase: config.json(또는 웹 config.js)의 auth.supabase_url / auth.supabase_anon_key가
              채워지면 자동으로 켜진다. Supabase Auth REST 그대로 호출:
                POST {url}/auth/v1/signup                    회원가입
                POST {url}/auth/v1/token?grant_type=password 로그인
                POST {url}/auth/v1/logout                    로그아웃
                GET  {url}/auth/v1/user                      세션 확인
              (헤더: apikey: anon key, Authorization: Bearer <access_token>)
              세션 토큰은 ~/.linecoach/license.json에 저장, 로그아웃 시 삭제.
  - 어느 모드든 라이선스/체험 로직(3일 무료 체험, 월 15,000원, Gumroad 검증)은 그대로 유지:
    계정 로그인 후 + 라이선스(또는 체험 중)면 전체 기능.
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import config
from .license import LicenseManager

PBKDF2_ITERATIONS = 200000
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass
class AuthResult:
    ok: bool = False
    message: str = ""
    offline: bool = False
    email: str = ""
    state: str = ""            # license state ('licensed' | 'trial' | 'trial_expired' | ...)
    full_access: bool = False
    trial_label: str = ""
    mode: str = "local"


def hash_password(password, salt=None, iterations=PBKDF2_ITERATIONS):
    salt = salt if salt is not None else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return salt.hex(), dk.hex(), iterations


def verify_password(password, salt_hex, hash_hex, iterations=PBKDF2_ITERATIONS):
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iterations))
    return hmac.compare_digest(dk.hex(), hash_hex)


# ============================================================ Supabase Auth REST
class SupabaseError(Exception):
    def __init__(self, message, status=0):
        super().__init__(message)
        self.status = status


class SupabaseAuth:
    """Supabase Auth REST 호출(읽기/쓰기 공식 인증 API만). fetch를 주입하면 테스트 가능."""

    def __init__(self, url, anon_key, timeout=8.0, fetch=None):
        self.url = (url or "").strip().rstrip("/")
        self.anon_key = (anon_key or "").strip()
        self.timeout = timeout
        self.fetch = fetch or self._http

    @property
    def configured(self):
        return bool(self.url and self.anon_key)

    def _http(self, method, path, payload=None, token=None):
        headers = {"apikey": self.anon_key, "Content-Type": "application/json", "Accept": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body.strip() else {}
        except urllib.error.HTTPError as exc:
            try:
                doc = json.loads(exc.read().decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001
                doc = {}
            desc = doc.get("error_description") or doc.get("msg") or doc.get("error") or ("HTTP %s" % exc.code)
            raise SupabaseError(str(desc), exc.code)
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            raise SupabaseError("연결 실패: %s" % getattr(exc, "reason", exc), 0)

    def signup(self, email, password):
        return self.fetch("POST", "/auth/v1/signup", {"email": email, "password": password})

    def login(self, email, password):
        return self.fetch("POST", "/auth/v1/token?grant_type=password", {"email": email, "password": password})

    def user(self, token):
        return self.fetch("GET", "/auth/v1/user", None, token)

    def logout(self, token):
        return self.fetch("POST", "/auth/v1/logout", None, token)

    def refresh(self, refresh_token):
        return self.fetch("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": refresh_token})


def _sb_error_message(exc):
    s = getattr(exc, "status", 0)
    m = str(exc).lower()
    if s == 0:
        return "오프라인/연결 실패: %s" % exc
    if "invalid login credentials" in m or "invalid_grant" in m:
        return "이메일 또는 비밀번호가 일치하지 않습니다."
    if "already registered" in m or "already been registered" in m or "user_already_exists" in m:
        return "이미 가입된 이메일입니다. 로그인해 주세요."
    if s == 429:
        return "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."
    if s in (401, 403):
        return "인증 실패: %s" % exc
    return "서버 오류(%s): %s" % (s, exc)


class AuthManager:
    def __init__(self, license_mgr: LicenseManager, accounts_path=None, now_fn=None):
        self.lic = license_mgr
        self.accounts_path = accounts_path or os.path.join(config.STATE_DIR, "accounts.json")
        self.now_fn = now_fn or (lambda: datetime.datetime.now())
        self.accounts = {}
        self._load_accounts()
        acfg = self.lic.cfg.get("auth") or {}
        self.server_mode = bool(acfg.get("supabase_url") and acfg.get("supabase_anon_key"))
        self.sb = SupabaseAuth(acfg.get("supabase_url", ""), acfg.get("supabase_anon_key", "")) if self.server_mode else None

    @property
    def mode(self):
        return "supabase" if self.server_mode else "local"

    # ------------------------------------------------------------ 로컬 계정 저장
    def _load_accounts(self):
        try:
            with open(self.accounts_path, "r", encoding="utf-8") as f:
                doc = json.load(f) or {}
            self.accounts = doc.get("accounts", {}) if isinstance(doc, dict) else {}
        except (OSError, ValueError):
            self.accounts = {}

    def _save_accounts(self):
        try:
            os.makedirs(os.path.dirname(self.accounts_path) or ".", exist_ok=True)
            with open(self.accounts_path, "w", encoding="utf-8") as f:
                json.dump({"accounts": self.accounts}, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    def has_account(self, email):
        return (email or "").strip().lower() in self.accounts

    def _result(self, ok, msg, offline=False, email=""):
        st = self.lic.status()
        return AuthResult(
            ok=ok, message=msg, offline=offline, email=email or self.lic.state.get("email", ""),
            state=st["state"], full_access=st["full_access"], trial_label=st["trial_label"], mode=self.mode,
        )

    def _save_server_session(self, email, doc, auto_login=True):
        """Supabase 응답(access_token 포함)을 로컬에 저장."""
        self.lic.state["email"] = (email or "").strip()
        self.lic.state["auto_login"] = bool(auto_login)
        self.lic.state["logged_in"] = True
        self.lic.state["sb_access_token"] = doc.get("access_token", "")
        self.lic.state["sb_refresh_token"] = doc.get("refresh_token", "")
        self.lic.state["sb_saved_at"] = self.now_fn().isoformat(timespec="seconds")
        self.lic._save()

    def _clear_server_session(self):
        for k in ("sb_access_token", "sb_refresh_token", "sb_saved_at"):
            self.lic.state.pop(k, None)

    # ------------------------------------------------------------ 회원가입
    def signup(self, email, password, password2, license_key="", auto_login=True):
        email = (email or "").strip()
        if not EMAIL_RE.match(email):
            return self._result(False, "이메일 형식이 올바르지 않습니다.")
        if len(password or "") < 6:
            return self._result(False, "비밀번호는 6자 이상으로 정해 주세요.")
        if password != password2:
            return self._result(False, "비밀번호 확인이 일치하지 않습니다.")
        if self.server_mode:
            return self._signup_server(email, password, license_key, auto_login)
        key = email.strip().lower()
        if key in self.accounts:
            return self._result(False, "이미 가입된 이메일입니다. 로그인해 주세요.")
        offline = False
        msg = "회원가입 완료 — 이 PC에 계정이 저장되었습니다."
        if (license_key or "").strip():
            ok, vmsg, is_off = self.lic.activate(license_key.strip())
            if ok:
                msg += " 라이선스 키도 확인되었습니다."
            elif is_off:
                offline = True
                msg += " 오프라인이라 키는 저장해 두고 나중에 검증합니다."
            else:
                return self._result(False, "라이선스 키 확인 실패: %s (키 없이 다시 가입하거나 키를 확인해 주세요)" % vmsg)
        salt, digest, iters = hash_password(password)
        self.accounts[key] = {
            "email": email, "salt": salt, "hash": digest, "iterations": iters,
            "created": self.now_fn().isoformat(timespec="seconds"), "license_key": (license_key or "").strip(),
        }
        self._save_accounts()
        self._set_session(email, auto_login)
        return self._result(True, msg, offline, email)

    def _signup_server(self, email, password, license_key, auto_login):
        try:
            doc = self.sb.signup(email, password)
        except SupabaseError as exc:
            return self._result(False, _sb_error_message(exc))
        offline = False
        if doc.get("access_token"):
            self._save_server_session(email, doc, auto_login)
            msg = "회원가입 완료 — 서버 계정으로 로그인되었습니다."
        else:
            # 이메일 확인(Confirm email)이 켜진 Supabase 프로젝트: 확인 메일을 눌러야 로그인 가능
            msg = "가입 요청 완료 — 이메일로 온 확인 링크를 누른 뒤 로그인해 주세요."
            self.lic.state["email"] = email
            self.lic.state["logged_in"] = False
            self.lic._save()
            return self._result(True, msg, False, email)
        if (license_key or "").strip():
            ok, vmsg, is_off = self.lic.activate(license_key.strip())
            if ok:
                msg += " 라이선스 키도 확인되었습니다."
            elif is_off:
                offline = True
                msg += " 오프라인이라 키는 저장해 두고 나중에 검증합니다."
            else:
                return self._result(True, msg + " (라이선스 키 확인 실패: %s)" % vmsg, False, email)
        return self._result(True, msg, offline, email)

    # ------------------------------------------------------------ 로그인
    def login(self, email="", password="", license_key="", auto_login=True):
        email = (email or "").strip()
        key = (license_key or "").strip()
        if key:
            if email and not EMAIL_RE.match(email):
                return self._result(False, "이메일 형식을 확인해 주세요.")
            ok, vmsg, offline = self.lic.activate(key)
            if ok:
                if email or self.lic.state.get("email"):
                    self._set_session(email or self.lic.state.get("email", ""), auto_login)
                return self._result(True, "로그인 완료 — " + vmsg, False, email)
            if offline:
                if email:
                    self._set_session(email, auto_login)
                return self._result(True, "오프라인 — 키를 저장해 두었고 연결되면 다시 검증합니다.", True, email)
            return self._result(False, "라이선스 키 로그인 실패: " + vmsg, False, email)
        if not email or not password:
            return self._result(False, "이메일과 비밀번호를 입력하거나 라이선스 키를 입력해 주세요.")
        if self.server_mode:
            return self._login_server(email, password, auto_login)
        return self._login_local(email, password, auto_login)

    def _after_password_login(self, email, auto_login):
        """비밀번호 로그인 성공 후 공통 처리: 계정 라이선스 키·체험 상태 확인."""
        acc = self.accounts.get(email.lower()) or {}
        if acc.get("license_key") and not self.lic.status()["full_access"]:
            ok, vmsg, offline = self.lic.activate(acc["license_key"])
            if not ok and not offline:
                return self._result(False, "계정의 라이선스 키가 유효하지 않습니다: " + vmsg, False, email)
        self.lic.state["email"] = email
        self.lic.state["auto_login"] = bool(auto_login)
        self.lic.state["logged_in"] = True
        self.lic._save()
        if self.lic.status()["full_access"]:
            return self._result(True, "로그인 완료.", False, email)
        return self._result(False, "로그인은 되었지만 무료 체험이 끝나 라이선스 키가 필요합니다.", False, email)

    def _login_local(self, email, password, auto_login):
        acc = self.accounts.get(email.lower())
        if not acc or not verify_password(password, acc.get("salt", ""), acc.get("hash", ""), acc.get("iterations", PBKDF2_ITERATIONS)):
            return self._result(False, "이메일 또는 비밀번호가 일치하지 않습니다.")
        return self._after_password_login(acc.get("email", email), auto_login)

    def _login_server(self, email, password, auto_login):
        try:
            doc = self.sb.login(email, password)
        except SupabaseError as exc:
            return self._result(False, _sb_error_message(exc))
        if not doc.get("access_token"):
            return self._result(False, "서버 로그인 응답에 세션이 없습니다.")
        self.lic.state["email"] = email
        self.lic.state["auto_login"] = bool(auto_login)
        self.lic.state["logged_in"] = True
        self.lic.state["sb_access_token"] = doc.get("access_token", "")
        self.lic.state["sb_refresh_token"] = doc.get("refresh_token", "")
        self.lic.state["sb_saved_at"] = self.now_fn().isoformat(timespec="seconds")
        self.lic._save()
        return self._after_password_login(email, auto_login)

    def _set_session(self, email, auto_login):
        self.lic.state["email"] = (email or "").strip()
        self.lic.state["auto_login"] = bool(auto_login)
        if email:
            self.lic.state["logged_in"] = True
        self.lic._save()

    # ------------------------------------------------------------ 체험 / 자동 로그인
    def start_trial(self):
        st = self.lic.status()
        if st["state"] in ("trial", "licensed", "offline_grace"):
            self.lic.state["trial_started"] = True
            self.lic._save()
            return self._result(True, "무료 체험을 시작합니다. (%s)" % st["trial_label"], False, self.lic.state.get("email", ""))
        return self._result(False, "무료 체험이 이미 끝났습니다. 라이선스 키로 로그인하거나 구독해 주세요.")

    def auto_login(self):
        st = self.lic.status()
        if not st["full_access"]:
            return None
        email = self.lic.state.get("email", "")
        if self.server_mode and self.lic.state.get("sb_access_token") and self.lic.state.get("auto_login"):
            # 세션 확인(실패해도 저장된 세션으로 오프라인 허용)
            try:
                self.sb.user(self.lic.state.get("sb_access_token", ""))
            except SupabaseError:
                pass
            return self._result(True, "자동 로그인(서버 계정)", False, email)
        if self.lic.state.get("auto_login") and (email or self.lic.key):
            if st["state"] == "trial":
                return self._result(True, "무료 체험 이어서 시작", False, email)
            if st["state"] in ("licensed", "offline_grace"):
                return self._result(True, "자동 로그인", st["state"] == "offline_grace", email)
        if st["state"] == "trial" and self.lic.state.get("trial_started"):
            return self._result(True, "무료 체험 이어서 시작", False, email)
        return None

    def logout(self):
        if self.server_mode and self.lic.state.get("sb_access_token"):
            try:
                self.sb.logout(self.lic.state.get("sb_access_token", ""))
            except SupabaseError:
                pass
        self._clear_server_session()
        self.lic.state["logged_in"] = False
        self.lic.state["auto_login"] = False
        self.lic.state["license_key"] = ""
        self.lic.state["last_verify_ok"] = False
        self.lic._save()

    def summary(self):
        st = self.lic.status()
        return {
            "mode": self.mode,
            "email": self.lic.state.get("email", ""),
            "auto_login": bool(self.lic.state.get("auto_login")),
            "trial_started": bool(self.lic.state.get("trial_started")),
            "trial_label": st["trial_label"],
            "state": st["state"],
            "full_access": st["full_access"],
            "message": st["message"],
            "has_key": bool(self.lic.key),
            "has_session": bool(self.lic.state.get("sb_access_token")),
            "accounts_local": len(self.accounts),
        }
