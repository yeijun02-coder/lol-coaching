# -*- coding: utf-8 -*-
"""챔프 선택(챔프 셀렉트) 상태 읽기 — 로컬 League Client의 lockfile + LCU API (읽기 전용).

- lockfile: League of Legends 설치 폴더의 'lockfile' (형식: 이름:pid:포트:비밀번호:https)
- GET https://127.0.0.1:<포트>/lol-champ-select/v1/session  (Basic 인증: riot:<비밀번호>, SSL 검증 끔)
- 게임이 이미 시작되면 챔프 셀렉트 세션이 없으므로 404 → None.
- 찾지 못하거나 실패하면 앱은 '수동 입력 모드'로 동작한다(억지로 넣지 않음).
"""
from __future__ import annotations

import base64
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import List, Optional

from . import config


@dataclass
class ChampSelectState:
    my_champion_key: str = ""        # Data Dragon ID
    my_position: str = ""
    my_cell: int = -1
    ally_champions: List[str] = field(default_factory=list)   # Data Dragon ID (확정/의도 포함)
    enemy_champions: List[str] = field(default_factory=list)  # 확정된 적 챔프
    bans: List[str] = field(default_factory=list)
    timer_left: int = 0                # 대략 남은 초(음수면 없음)

    @property
    def has_info(self):
        return bool(self.my_champion_key or self.enemy_champions or self.ally_champions)


def candidate_lockfiles(extra=None):
    """lockfile 경로 후보들(환경변수 LOL_LOCKFILE, config, 흔한 설치 경로, 레지스트리)."""
    out = []
    if extra:
        out.append(extra)
    env = os.environ.get("LOL_LOCKFILE")
    if env:
        out.append(env)
    if sys.platform == "win32":
        try:
            import winreg  # type: ignore

            # 언인스톨 레지스트리에서 설치 폴더 찾기 (읽기만)
            for sub in (
                r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Riot Game league_of_legends",
                r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Riot Game league_of_legends",
            ):
                try:
                    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as k:
                        loc, _ = winreg.QueryValueEx(k, "InstallLocation")
                        if loc:
                            out.append(os.path.join(loc, "lockfile"))
                except OSError:
                    pass
        except Exception:  # noqa: BLE001
            pass
    for p in (
        r"C:\Riot Games\League of Legends\lockfile",
        r"C:\Program Files\Riot Games\League of Legends\lockfile",
        r"D:\Riot Games\League of Legends\lockfile",
        r"E:\Riot Games\League of Legends\lockfile",
    ):
        out.append(p)
    # 중복 제거
    seen, res = set(), []
    for p in out:
        if p and p not in seen:
            seen.add(p)
            res.append(p)
    return res


def read_lockfile(path):
    """lockfile -> (port, password) 또는 None."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            parts = f.read().strip().split(":")
        if len(parts) >= 4:
            return int(parts[2]), parts[3]
    except (OSError, ValueError):
        pass
    return None


class LcuClient:
    def __init__(self, port, password, timeout=1.0):
        self.port = int(port)
        self.password = password
        self.timeout = timeout
        self._ctx = ssl._create_unverified_context()
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=self._ctx),
        )
        token = base64.b64encode(("riot:%s" % password).encode("utf-8")).decode("ascii")
        self._auth = "Basic " + token

    def get(self, path):
        url = "https://127.0.0.1:%d%s" % (self.port, path)
        req = urllib.request.Request(url, headers={"Authorization": self._auth, "Accept": "application/json"})
        try:
            with self._opener.open(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
            return json.loads(body) if body else None
        except urllib.error.HTTPError:
            return None
        except (urllib.error.URLError, OSError, TimeoutError, ValueError):
            return None


def get_lcu_from_paths(paths):
    for p in paths:
        info = read_lockfile(p)
        if info:
            return LcuClient(info[0], info[1]), p
    return None, None


def parse_champ_select(session, data) -> Optional[ChampSelectState]:
    """LCU /lol-champ-select/v1/session JSON -> ChampSelectState."""
    if not isinstance(session, dict):
        return None
    st = ChampSelectState()
    st.my_cell = int(session.get("localPlayerCellId", -1) or -1)

    def champ(num_key):
        if not num_key:
            return ""
        return data.from_numkey(num_key) or ""

    for p in session.get("myTeam") or []:
        cid = champ(p.get("championId")) or champ(p.get("championPickIntent"))
        if cid and cid not in st.ally_champions:
            st.ally_champions.append(cid)
        if int(p.get("cellId", -1) or -1) == st.my_cell:
            st.my_position = str(p.get("assignedPosition", "") or "").upper()
            st.my_champion_key = champ(p.get("championId")) or champ(p.get("championPickIntent"))
    for p in session.get("theirTeam") or []:
        cid = champ(p.get("championId"))
        if cid and cid not in st.enemy_champions:
            st.enemy_champions.append(cid)
    # actions: 적 팀 픽이 theirTeam에 아직 안 실렸을 때 actions에서 보완
    my_cell_ids = {int(p.get("cellId", -1) or -1) for p in (session.get("myTeam") or [])}
    for act in session.get("actions") or []:
        for a in act if isinstance(act, list) else [act]:
            if not isinstance(a, dict):
                continue
            if a.get("type") != "pick":
                continue
            cid = champ(a.get("championId"))
            actor = int(a.get("actorCellId", -1) or -1)
            if not cid:
                continue
            if actor in my_cell_ids:
                if actor == st.my_cell and (a.get("completed") or a.get("isInProgress")) and not st.my_champion_key:
                    st.my_champion_key = cid
                if cid not in st.ally_champions:
                    st.ally_champions.append(cid)
            else:
                if cid not in st.enemy_champions:
                    st.enemy_champions.append(cid)
    for b in session.get("bans") or []:
        cid = champ(b.get("championId"))
        if cid:
            st.bans.append(cid)
    try:
        st.timer_left = int(round(float((session.get("timer") or {}).get("adjustedTimeLeftInPhase", 0) or 0) / 1000.0))
    except (TypeError, ValueError):
        st.timer_left = 0
    return st


def poll_champ_select(lockfile_path=None):
    """챔프 셀렉트 중이면 ChampSelectState, 아니면 None."""
    paths = candidate_lockfiles(lockfile_path or config.load_config().get("lockfile_path"))
    lcu, _used = get_lcu_from_paths(paths)
    if lcu is None:
        return None
    session = lcu.get("/lol-champ-select/v1/session")
    if not session:
        return None
    from .champdata import get_default_data

    return parse_champ_select(session, get_default_data())
