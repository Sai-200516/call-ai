"""Bounded async ring buffer of PCM frames.

Single-producer / single-consumer. Drops oldest on overflow, which is
the right behaviour for real-time speech (we'd rather skip than lag).
"""
from __future__ import annotations

import asyncio
from collections import deque
from typing import Deque


class FrameRing:
    def __init__(self, max_frames: int = 50) -> None:
        self._dq: Deque[bytes] = deque(maxlen=max_frames)
        self._cond = asyncio.Condition()

    def push(self, frame: bytes) -> None:
        # Non-blocking; drops oldest when full (deque maxlen).
        self._dq.append(frame)
        # Wake any waiter without holding the lock for long.
        loop = asyncio.get_event_loop()
        loop.call_soon_threadsafe(self._notify)

    def _notify(self) -> None:
        async def _do() -> None:
            async with self._cond:
                self._cond.notify_all()
        asyncio.create_task(_do())

    async def pop(self, timeout: float | None = None) -> bytes | None:
        async with self._cond:
            if not self._dq:
                try:
                    await asyncio.wait_for(self._cond.wait(), timeout=timeout)
                except asyncio.TimeoutError:
                    return None
            if not self._dq:
                return None
            return self._dq.popleft()

    def clear(self) -> None:
        self._dq.clear()

    def __len__(self) -> int:  # pragma: no cover
        return len(self._dq)
