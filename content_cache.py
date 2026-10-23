"""Small process-local TTL caches for shared Gemini text (tip / routine).

Keys must NOT include the real user name — generate with NAME_PLACEHOLDER
and personalize after a cache hit.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class TtlLruCache(Generic[T]):
    def __init__(self, *, max_items: int = 256, ttl_seconds: float = 86400.0) -> None:
        self._max_items = max(8, max_items)
        self._ttl = max(60.0, ttl_seconds)
        self._lock = threading.Lock()
        self._data: OrderedDict[str, tuple[float, T]] = OrderedDict()

    def get(self, key: str) -> T | None:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            expires_at, value = item
            if now >= expires_at:
                del self._data[key]
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value: T) -> None:
        expires_at = time.monotonic() + self._ttl
        with self._lock:
            self._data[key] = (expires_at, value)
            self._data.move_to_end(key)
            while len(self._data) > self._max_items:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __contains__(self, key: str) -> bool:
        return self.get(key) is not None


# Shared across users with the same skin/phase/weather/lang bucket for the day.
daily_tip_cache: TtlLruCache[str] = TtlLruCache(max_items=400, ttl_seconds=36 * 3600)

# Profile routines rarely change — keep longer.
skin_routine_cache: TtlLruCache[dict[str, Any]] = TtlLruCache(
    max_items=300,
    ttl_seconds=7 * 86400,
)
