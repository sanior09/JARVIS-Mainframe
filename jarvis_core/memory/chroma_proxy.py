"""
jarvis_core/memory/chroma_proxy.py
─────────────────────────────────────────────────────────────────────────────
Extracted Memory & Cache Primitives (Phase B — Sections 4 & Memory Optimization):
- `LockedCollectionProxy`: thread-safe ChromaDB proxy with graceful HNSW degradation.
- `BoundedTTLCache`: thread-safe LRU + TTL + byte-budget cache that registers with
  `DynamicHardwareGovernor` to automatically evict entries under memory pressure.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, Generic, Optional, Tuple, TypeVar

logger = logging.getLogger("JARVIS.Memory")

T = TypeVar("T")


class LockedCollectionProxy:
    """Thread-safe proxy around a ChromaDB Collection to prevent concurrent HNSW compaction corruption."""

    def __init__(self, collection: Any, lock: Optional[threading.RLock] = None) -> None:
        self._col = collection
        self._lock = lock or threading.RLock()

    @staticmethod
    def _is_index_error(exc: Exception) -> bool:
        msg = str(exc).lower()
        return any(k in msg for k in ("hnsw", "compaction", "pickle", "segment reader"))

    def add(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            try:
                return self._col.add(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                if not self._is_index_error(e):
                    raise
                logger.error(f"[CHROMA] Vector index error on add (degraded, write skipped): {e}")
                return None

    def upsert(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            try:
                return self._col.upsert(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                if not self._is_index_error(e):
                    raise
                logger.error(f"[CHROMA] Vector index error on upsert (degraded, write skipped): {e}")
                return None

    def query(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            try:
                return self._col.query(*args, **kwargs)
            except Exception as e:  # noqa: BLE001
                if not self._is_index_error(e):
                    raise
                logger.error(f"[CHROMA] Vector index error on query (degraded, empty result): {e}")
                return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}

    def get(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._col.get(*args, **kwargs)

    def update(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._col.update(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._col.delete(*args, **kwargs)

    def count(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._col.count(*args, **kwargs)

    def peek(self, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return self._col.peek(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._col, name)


class BoundedTTLCache(Generic[T]):
    """
    Thread-safe bounded LRU + TTL + optional byte-budget cache.
    Prevents unbounded RAM growth on 8GB machines and supports pressure eviction.
    """

    def __init__(
        self,
        max_entries: int = 64,
        default_ttl_sec: float = 600.0,
        max_total_bytes: Optional[int] = None,
        size_fn: Optional[Callable[[T], int]] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._max_entries = max(1, int(max_entries))
        self._default_ttl = max(1.0, float(default_ttl_sec))
        self._max_total_bytes = max_total_bytes
        self._size_fn = size_fn or (lambda v: len(str(v).encode("utf-8", errors="ignore")))
        # key -> (value, timestamp, size_bytes)
        self._store: OrderedDict[str, Tuple[T, float, int]] = OrderedDict()
        self._total_bytes = 0

    def _evict_expired_locked(self, now: float) -> int:
        evicted = 0
        expired_keys = [k for k, (_, ts, _) in self._store.items() if (now - ts) >= self._default_ttl]
        for k in expired_keys:
            _, _, sz = self._store.pop(k)
            self._total_bytes = max(0, self._total_bytes - sz)
            evicted += 1
        return evicted

    def _enforce_limits_locked(self) -> int:
        evicted = 0
        while len(self._store) > self._max_entries:
            _, (_, _, sz) = self._store.popitem(last=False)
            self._total_bytes = max(0, self._total_bytes - sz)
            evicted += 1
        if self._max_total_bytes is not None:
            while self._store and self._total_bytes > self._max_total_bytes:
                _, (_, _, sz) = self._store.popitem(last=False)
                self._total_bytes = max(0, self._total_bytes - sz)
                evicted += 1
        return evicted

    def set(self, key: str, value: T, timestamp: Optional[float] = None) -> None:
        now = timestamp if timestamp is not None else time.time()
        size_bytes = max(0, int(self._size_fn(value)))
        with self._lock:
            self._evict_expired_locked(now)
            if key in self._store:
                _, _, old_sz = self._store.pop(key)
                self._total_bytes = max(0, self._total_bytes - old_sz)
            self._store[key] = (value, now, size_bytes)
            self._total_bytes += size_bytes
            self._enforce_limits_locked()

    def get(self, key: str, now: Optional[float] = None) -> Optional[T]:
        t = now if now is not None else time.time()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            val, ts, sz = item
            if (t - ts) >= self._default_ttl:
                self._store.pop(key, None)
                self._total_bytes = max(0, self._total_bytes - sz)
                return None
            self._store.move_to_end(key)
            return val

    def get_with_timestamp(self, key: str, now: Optional[float] = None) -> Optional[Tuple[T, float]]:
        t = now if now is not None else time.time()
        with self._lock:
            item = self._store.get(key)
            if item is None:
                return None
            val, ts, sz = item
            if (t - ts) >= self._default_ttl:
                self._store.pop(key, None)
                self._total_bytes = max(0, self._total_bytes - sz)
                return None
            self._store.move_to_end(key)
            return (val, ts)

    def pop(self, key: str, default: Any = None) -> Any:
        with self._lock:
            item = self._store.pop(key, None)
            if item is None:
                return default
            val, _, sz = item
            self._total_bytes = max(0, self._total_bytes - sz)
            return val

    def evict_fraction(self, fraction: float = 0.5) -> int:
        """Evict oldest entries under memory pressure (e.g. 0.5 on ELEVATED, 1.0 on CRITICAL)."""
        frac = min(1.0, max(0.0, float(fraction)))
        with self._lock:
            if frac >= 1.0:
                n = len(self._store)
                self._store.clear()
                self._total_bytes = 0
                return n
            target_evict = max(1, int(len(self._store) * frac)) if self._store else 0
            evicted = 0
            for _ in range(target_evict):
                if not self._store:
                    break
                _, (_, _, sz) = self._store.popitem(last=False)
                self._total_bytes = max(0, self._total_bytes - sz)
                evicted += 1
            return evicted

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._total_bytes = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._store)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "entries": len(self._store),
                "max_entries": self._max_entries,
                "total_bytes": self._total_bytes,
                "max_total_bytes": self._max_total_bytes,
                "ttl_sec": self._default_ttl,
            }
