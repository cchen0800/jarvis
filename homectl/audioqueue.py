"""Live audio stays recent; activity boundaries survive congestion."""
import asyncio
import time
import threading
from functools import wraps
from collections import deque


def synchronized(fn):
    @wraps(fn)
    def call(self, *a, **kw):
        with self._lock:
            return fn(self, *a, **kw)
    return call


class AudioQueue:
    def __init__(self, max_seconds=1.0, bytes_per_second=32000, startup=False):
        self._lock = threading.RLock()
        self._loop = None
        self.startup = startup
        self.bytes_per_second = bytes_per_second
        self.max_seconds = max_seconds
        self.max_bytes = int(max_seconds * bytes_per_second)
        self._items = deque()
        self._ready = asyncio.Event()
        self.dropped = 0

    def _trim(self):
        now = time.monotonic()
        age_limit = 20.0 if self.startup else self.max_seconds
        byte_limit = 14 * self.bytes_per_second if self.startup else self.max_bytes
        keep = deque()
        size = 0
        for at, item in reversed(self._items):
            if isinstance(item, bytes):
                size += len(item)
                if now - at > age_limit or size > byte_limit:
                    self.dropped += 1
                    continue
            keep.appendleft((at, item))
        self._items = keep

    @synchronized
    def put_nowait(self, item):
        # Preserve all queued turn boundaries. Bound pathological control
        # floods explicitly rather than silently corrupting the protocol.
        if not isinstance(item, bytes) and sum(
                not isinstance(v, bytes) for _, v in self._items) >= 64:
            raise asyncio.QueueFull("too many unsent activity boundaries")
        limit = 14 * self.bytes_per_second if self.startup else self.max_bytes
        if isinstance(item, bytes) and len(item) > limit:
            item = item[-limit:]
            self.dropped += 1
        self._items.append((time.monotonic(), item))
        self._trim()
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._ready.set)
        else:
            self._ready.set()

    @synchronized
    def get_nowait(self):
        self._trim()
        if not self._items:
            self._ready.clear()
            raise asyncio.QueueEmpty
        _, item = self._items.popleft()
        if not self._items:
            self._ready.clear()
        return item

    async def get(self):
        self._loop = asyncio.get_running_loop()
        while True:
            try:
                return self.get_nowait()
            except asyncio.QueueEmpty:
                await self._ready.wait()

    @synchronized
    def qsize(self):
        self._trim()
        return len(self._items)

    def empty(self):
        return self.qsize() == 0

    @synchronized
    def settled(self):
        """After the opening breath is sent, enforce the live latency budget."""
        if not self._items:
            self.startup = False
