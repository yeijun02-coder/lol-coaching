# -*- coding: utf-8 -*-
"""데이터 소스 — 라이브(Live Client Data + LCU 챔프 셀렉트) / 목(데모·리플레이)."""
from __future__ import annotations

import queue
import threading
import time
from typing import List, Optional

from . import config
from .live_client import LiveClient
from .lcu import candidate_lockfiles, get_lcu_from_paths, parse_champ_select
from .mock_source import Frame, Recorder


class LiveSource:
    """백그라운드 스레드에서 Live Client Data(1초)와 챔프 셀렉트(0.7초)를 읽어 큐에 넣는다."""

    def __init__(self, client=None, interval=None, lockfile_path=None, use_lcu=True, recorder=None):
        self.client = client or LiveClient()
        self.interval = interval or config.POLL_INTERVAL_SEC
        self.lockfile_path = lockfile_path
        self.use_lcu = use_lcu
        self.recorder = recorder
        self.q = queue.Queue()
        self._stop = False
        self._thread = None
        self.connected = False
        self.last_cs = None

    def start(self):
        self._stop = False
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True

    def _run(self):
        lcu = None
        lcu_checked_at = 0.0
        last_lcu_poll = 0.0
        last_data_at = 0.0
        while not self._stop:
            now = time.time()
            data = self.client.fetch()
            if data is not None:
                self.q.put(("game", data))
                if self.recorder is not None:
                    try:
                        gt = (data.get("gameData") or {}).get("gameTime", 0.0)
                        self.recorder.add(gt, data)
                    except Exception:  # noqa: BLE001
                        pass
                last_data_at = now
            elif last_data_at and now - last_data_at > 3.0:
                last_data_at = 0.0
                self.q.put(("disconnected", None))
            # 챔프 셀렉트 (게임 중이 아닐 때만)
            if self.use_lcu and data is None and now - last_lcu_poll >= 0.7:
                last_lcu_poll = now
                if lcu is None and now - lcu_checked_at >= 2.5:
                    lcu_checked_at = now
                    paths = candidate_lockfiles(self.lockfile_path)
                    lcu, _p = get_lcu_from_paths(paths)
                if lcu is not None:
                    session = lcu.get("/lol-champ-select/v1/session")
                    if session:
                        from .champdata import get_default_data

                        st = parse_champ_select(session, get_default_data())
                        if st is not None:
                            self.q.put(("champ_select", st))
                    else:
                        self.q.put(("champ_select", None))
                        # 게임이 시작되면 LCU 포트가 바뀌므로 다시 찾게 둠
                        lcu = None
            time.sleep(min(self.interval, 0.5))

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.q.get_nowait())
            except queue.Empty:
                break
        return out


class MockSource:
    """프레임 목록을 speed 배속으로 재생."""

    def __init__(self, frames: List[Frame], speed=15.0, loop=False):
        self.frames = frames
        self.speed = max(0.1, float(speed))
        self.loop = loop
        self._idx = 0
        self._started_at = None
        self._loop_offset = 0.0
        self.done = False

    def start(self):
        self._started_at = time.time()
        self._idx = 0
        self._loop_offset = 0.0
        self.done = False

    def stop(self):
        self.done = True

    def poll(self):
        if self._started_at is None:
            self.start()
        out = []
        elapsed_sim = (time.time() - self._started_at) * self.speed + self._loop_offset
        total = self.frames[-1].t if self.frames else 0.0
        while self._idx < len(self.frames) and self.frames[self._idx].t <= elapsed_sim:
            f = self.frames[self._idx]
            self._idx += 1
            out.append(("frame", f))
        if self._idx >= len(self.frames):
            if self.loop and self.frames:
                self._loop_offset += total + 1.0
                self._idx = 0
                self._started_at = time.time()
            elif not self.done:
                self.done = True
                out.append(("finished", None))
        return out


class LiveFrameFeeder:
    """라이브 소스 큐를 헤드리스 루프에서 쓸 수 있게 맞춘다."""

    def __init__(self, source: LiveSource):
        self.source = source

    def start(self):
        self.source.start()

    def close(self):
        self.source.stop()
