"""Bounded, thread-safe TTL caches.

Kept behind a tiny interface so a shared store (e.g. Redis) can replace it later.
"""
import threading
from typing import Any, Callable, Dict, Hashable

from cachetools import TTLCache

_MISSING = object()


class Cache:
    def __init__(self, maxsize: int = 1024, ttl: float = 300):
        self._data = TTLCache(maxsize=maxsize, ttl=ttl)
        self._lock = threading.RLock()
        self._key_locks: Dict[Hashable, threading.Lock] = {}

    def get(self, key: Hashable, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._data[key] = value

    def delete(self, key: Hashable) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def get_or_set(self, key: Hashable, factory: Callable[[], Any]) -> Any:
        """Return a cached value or compute it once, even under concurrent callers."""
        value = self.get(key, _MISSING)
        if value is not _MISSING:
            return value
        with self._lock:
            key_lock = self._key_locks.setdefault(key, threading.Lock())
        with key_lock:
            value = self.get(key, _MISSING)
            if value is _MISSING:
                value = factory()
                self.set(key, value)
        with self._lock:
            self._key_locks.pop(key, None)
        return value


# Shared caches, sized for a small multi-user deployment.
quote_cache = Cache(maxsize=2000, ttl=60)
chart_cache = Cache(maxsize=500, ttl=300)
research_cache = Cache(maxsize=500, ttl=600)
news_cache = Cache(maxsize=500, ttl=900)
ai_cache = Cache(maxsize=500, ttl=1800)
screener_cache = Cache(maxsize=50, ttl=900)
