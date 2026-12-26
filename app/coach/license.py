# -*- coding: utf-8 -*-
"""3일 무료 체험 + Gumroad 라이선스 키 게이트(로컬 저장).

- 첫 실행 시각을 ~/.linecoach/license.json 에 기록. 3일 동안은 모든 기능 사용.
- 4일째부터는 라이선스 키가 있어야 코칭(알림·음성·판단 카드·Q&A)을 열어 준다.
- 키 검증: POST https://api.gumroad.com/v2/licenses/verify (product_id, license_key)
- 통신 실패: 키를 저장해 두고 '오프라인' 상태로 계속 허용(유예 기간), 나중에 다시 검증.
"""
from __future__ import annotations

import datetime
import json
import os
import urllib.error
import urllib.parse
import urllib.request

from . import config


def _iso_now(now):
    return now.isoformat(timespec="seconds")


def _parse_dt(s):
    try:
        return datetime.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def gumroad_verify(product_id, license_key, timeout=6.0, url=None, opener=None):
    """Gumroad 라이선스 검증. 반환: (ok, kind, message).

    kind: 'ok' | 'invalid' | 'offline' | 'config'
    """
    url = url or config.GUMROAD_VERIFY_URL
    if not product_id:
        return False, "config", "product_id가 비어 있습니다(config.json 확인)."
    key = (license_key or "").strip()
    if not key:
        return False, "invalid", "라이선스 키를 입력해 주세요."
    payload = urllib.parse.urlencode(
        {"product_id": product_id, "license_key": key, "increment_uses_count": "false"}
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
        method="POST",
    )
    try:
        if opener is not None:
            resp = opener.open(req, timeout=timeout)
        else:
            resp = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=timeout)
        body = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        # Gumroad는 잘못된 키에도 404/200 + success:false 를 준다
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            return False, "offline", "Gumroad 응답 오류(%s)" % exc.code
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return False, "offline", "인터넷 연결 실패: %s" % getattr(exc, "reason", exc)

    try:
        doc = json.loads(body)
    except ValueError:
        return False, "offline", "Gumroad 응답을 해석할 수 없습니다."

    if not doc.get("success"):
        msg = doc.get("message") or "유효하지 않은 라이선스 키입니다."
        return False, "invalid", str(msg)

    purchase = doc.get("purchase") or {}
    if purchase.get("refunded"):
        return False, "invalid", "환불된 구매입니다."
    if purchase.get("chargebacked") or purchase.get("disputed"):
        return False, "invalid", "분쟁/차지백 처리된 구매입니다."
    if purchase.get("subscription_ended_at") or purchase.get("subscription_cancelled_at"):
        return False, "invalid", "구독이 종료된 키입니다."
    if purchase.get("subscription_failed_at"):
        return False, "invalid", "구독 결제에 실패한 키입니다."
    return True, "ok", "라이선스가 확인되었습니다."


class LicenseManager:
    def __init__(self, cfg=None, state_path=None, now_fn=None, verify_fn=None):
        self.cfg = cfg or config.load_config()
        self.state_path = state_path or config.DEFAULT_STATE_PATH
        self.now_fn = now_fn or datetime.datetime.now
        self.verify_fn = verify_fn or gumroad_verify
        self.trial_days = int(self.cfg.get("trial_days", config.TRIAL_DAYS_DEFAULT) or config.TRIAL_DAYS_DEFAULT)
        self.product_id = str(self.cfg.get("product_id", "") or "")
        self.purchase_url = str(self.cfg.get("purchase_url", "") or "")
        self.state = {}
        self._load()

    # ------------------------------------------------------------ 저장
    def _load(self):
        try:
            with open(self.state_path, "r", encoding="utf-8") as f:
                self.state = json.load(f) or {}
        except (OSError, ValueError):
            self.state = {}
        if not self.state.get("first_run"):
            self.state["first_run"] = _iso_now(self.now_fn())
            self._save()

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.state_path) or ".", exist_ok=True)
            with open(self.state_path, "w", encoding="utf-8") as f:
                json.dump(self.state, f, ensure_ascii=False, indent=1)
        except OSError:
            pass

    # ------------------------------------------------------------ 체험
    def trial_info(self):
        first = _parse_dt(self.state.get("first_run"))
        now = self.now_fn()
        if first is None:
            first = now
            self.state["first_run"] = _iso_now(now)
            self._save()
        elapsed = (now - first).total_seconds() / 86400.0
        days_left = self.trial_days - int(elapsed)   # 3 -> 2 -> 1 -> 0
        return {"days_total": self.trial_days, "days_left": max(0, days_left), "elapsed_days": max(0.0, elapsed)}

    @property
    def trial_active(self):
        return self.trial_info()["days_left"] > 0

    def trial_label(self):
        info = self.trial_info()
        if info["days_left"] > 0:
            return "무료 체험 D-%d" % info["days_left"]
        return "무료 체험 종료"

    # ------------------------------------------------------------ 키
    @property
    def key(self):
        return str(self.state.get("license_key", "") or "")

    def status(self):
        """현재 접근 상태: state/full_access/message/trial_left/key."""
        info = self.trial_info()
        now = self.now_fn()
        key = self.key
        if key:
            last_ok = _parse_dt(self.state.get("last_verified")) if self.state.get("last_verify_ok") else None
            if last_ok is not None:
                age = (now - last_ok).total_seconds() / 86400.0
                if age <= config.REVERIFY_INTERVAL_DAYS:
                    return self._mk("licensed", True, "라이선스 활성화됨", info)
                if age <= config.REVERIFY_INTERVAL_DAYS + config.OFFLINE_LICENSE_GRACE_DAYS:
                    return self._mk("offline_grace", True, "오프라인: 저장된 키로 계속 사용 중 (나중에 재검증)", info)
                return self._mk("reverify_needed", False, "라이선스 재검증이 필요합니다. '라이선스' 버튼으로 다시 확인해 주세요.", info)
            # 키는 저장돼 있지만 아직 검증 성공 기록이 없음(오프라인 저장 상태)
            saved_at = _parse_dt(self.state.get("key_saved_at"))
            if saved_at is not None and (now - saved_at).total_seconds() / 86400.0 <= config.OFFLINE_LICENSE_GRACE_DAYS:
                return self._mk("offline_grace", True, "오프라인: 키를 저장해 두었고 나중에 검증합니다.", info)
        if info["days_left"] > 0:
            return self._mk("trial", True, "", info)
        return self._mk("trial_expired", False, "무료 체험이 끝났습니다. 라이선스 키를 입력하면 계속 사용할 수 있어요.", info)

    @staticmethod
    def _mk(state, full, msg, info):
        return {
            "state": state,
            "full_access": full,
            "message": msg,
            "trial_days_left": info["days_left"],
            "trial_days_total": info["days_total"],
            "trial_label": ("무료 체험 D-%d" % info["days_left"]) if info["days_left"] > 0 else "무료 체험 종료",
        }

    def activate(self, license_key):
        """키를 검증하고 저장. 반환: (ok, message, offline)."""
        ok, kind, msg = self.verify_fn(self.product_id, license_key)
        now = self.now_fn()
        if ok:
            self.state["license_key"] = license_key.strip()
            self.state["last_verified"] = _iso_now(now)
            self.state["last_verify_ok"] = True
            self.state["last_verify_message"] = msg
            self._save()
            return True, msg, False
        if kind == "offline":
            # 통신 불가: 키를 저장해 두고 유예 기간 동안 허용
            if license_key.strip():
                self.state["license_key"] = license_key.strip()
                self.state["key_saved_at"] = _iso_now(now)
                self.state["last_verify_message"] = msg
                self._save()
            return False, msg + " — 키를 저장해 두었고, 연결되면 다시 검증합니다.", True
        return False, msg, False

    def refresh(self):
        """저장된 키를 온라인으로 다시 검증(주기적). 반환: status dict."""
        if not self.key:
            return self.status()
        ok, kind, msg = self.verify_fn(self.product_id, self.key)
        now = self.now_fn()
        if ok:
            self.state["last_verified"] = _iso_now(now)
            self.state["last_verify_ok"] = True
            self.state["last_verify_message"] = msg
        elif kind == "invalid":
            self.state["last_verify_ok"] = False
            self.state["last_verify_message"] = msg
        self._save()
        return self.status()
