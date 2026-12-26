# -*- coding: utf-8 -*-
"""Riot 공식 Live Client Data API 읽기 전용 클라이언트.

게임이 진행 중일 때 내 PC에서만 열리는 https://127.0.0.1:2999/liveclientdata/allgamedata 를
읽기만 한다. (자기서명 인증서라 SSL 검증을 끈다. 프록시를 타지 않도록 ProxyHandler({}) 사용)
메모리 읽기·입력 주입·오토마우스·스크립트는 전혀 하지 않는다.
"""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request

from . import config


class LiveClientError(Exception):
    pass


class LiveClient:
    def __init__(self, url=None, timeout=None):
        self.url = url or config.LIVE_CLIENT_URL
        self.timeout = timeout or config.LIVE_CLIENT_TIMEOUT
        self._ctx = ssl._create_unverified_context()
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self._ctx),
        )
        self.last_error = ""

    def fetch(self):
        """allgamedata dict를 반환. 게임이 없으면 None."""
        try:
            req = urllib.request.Request(self.url, headers={"Accept": "application/json"})
            with self._opener.open(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
            data = json.loads(raw)
            self.last_error = ""
            return data
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            self.last_error = "연결 없음: %s" % getattr(exc, "reason", exc)
            return None
        except ValueError as exc:
            self.last_error = "응답 해석 실패: %s" % exc
            return None
