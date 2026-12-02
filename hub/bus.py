"""In-process pub/sub feeding Server-Sent Events (thread-safe publish)."""
from __future__ import annotations

import asyncio
import json
from typing import Any


class Bus:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self._subs: dict[str, set[asyncio.Queue]] = {}

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    def subscribe(self, channel: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        self._subs.setdefault(channel, set()).add(queue)
        return queue

    def unsubscribe(self, channel: str, queue: asyncio.Queue) -> None:
        self._subs.get(channel, set()).discard(queue)

    def _fanout(self, channel: str, data: str) -> None:
        for queue in list(self._subs.get(channel, ())):
            if queue.full():
                continue
            queue.put_nowait(data)

    def publish(self, channel: str, payload: dict[str, Any]) -> None:
        data = json.dumps(payload, separators=(",", ":"), default=str)
        if self.loop is None or self.loop.is_closed():
            return
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is self.loop:
            self._fanout(channel, data)
        else:
            self.loop.call_soon_threadsafe(self._fanout, channel, data)

    def listeners(self, channel: str) -> int:
        return len(self._subs.get(channel, ()))
