"""
jarvis_core/channels/line_image_policy.py
─────────────────────────────────────────────────────────────────────────────
Extracted LINE Image Cache & Follow-up Classification Policy (Phase B — Section 4).

Replaces unbounded raw dict storage with a memory-bounded `BoundedTTLCache`
(default: max 12 users, 8 MB total budget, 600s TTL) and hooks into
`DynamicHardwareGovernor` pressure callbacks so base64 image payloads never
cause OOM on 8GB RAM laptops.
"""

from __future__ import annotations

import logging
import time
from typing import Dict, Optional

from jarvis_core.hardware_governor import PressureState, get_hardware_governor
from jarvis_core.memory.chroma_proxy import BoundedTTLCache

logger = logging.getLogger("JARVIS.LineImagePolicy")

IMAGE_CACHE_TTL = 600  # 10 minutes
AUTO_ATTACH_WINDOW_SEC = 60
FOLLOWUP_WINDOW_SEC = 180

IMAGE_FOLLOWUP_EXPLICIT_KEYWORDS = [
    "รูปนี้", "ในรูป", "ดูรูป", "จากรูป", "ภาพนี้", "ในภาพ", "รูปที่ส่ง", "ภาพที่ส่ง",
    "รูปเมื่อกี้", "ภาพเมื่อกี้", "ของในรูป", "คนในรูป", "สินค้าในรูป", "สถานที่ในรูป",
    "อ่านข้อความในรูป", "แปลข้อความในรูป", "ข้อความในภาพ", "ตัวหนังสือในรูป",
    "อันนี้คืออะไร", "นี่คืออะไร", "สิ่งนี้คืออะไร", "ตัวนี้คืออะไร", "ชิ้นนี้คืออะไร",
    "ที่นี่คือที่ไหน", "สถานที่นี้คือที่ไหน", "ตรงนี้คือที่ไหน",
    "แบรนด์อะไร", "ยี่ห้ออะไร", "รุ่นอะไร", "ราคาเท่าไหร่", "กี่บาท",
    "ของแท้ไหม", "ของแท้หรือเปล่า", "ของแท้หรือปลอม",
    "what is in the image", "in the picture", "this picture", "this image", "what is this", "where is this",
]

NON_IMAGE_QUERY_KEYWORDS = [
    "ลิมิต", "limit", "groq", "arc reactor", "ประมวลผล", "เซิร์ฟเวอร์", "server", "แรม", "ram", "cpu",
    "สถานะ", "status", "ระบบเป็นอะไร", "เป็นอะไร", "ทำไม", "รีเซ็ต", "reset", "restart",
    "เปิดไฟ", "ปิดไฟ", "เปิดแอร์", "ปิดแอร์", "กี่โมง", "เวลา", "สภาพอากาศ", "อากาศ", "ข่าว",
    "คอร์ดเพลง", "เล่นเพลง", "เปิดเพลง", "สวัสดี", "ขอบคุณ", "สบายดีไหม", "ใครสร้างคุณ",
]

IMAGE_REFERENCE_HINTS = [
    "นี้ไง", "นี่ไง", "อันนี้", "ที่นี้", "ที่นี่", "รู้จัก", "นี่คือ", "นี้คือ", "ในนี้",
    "มันเป็นอะไร", "เป็นอะไร", "ทำไมเป็น", "นี้", "นี่", "this", "here",
]

STRICT_NON_IMAGE_KEYWORDS = [
    "ลิมิต", "limit", "groq", "arc reactor", "เซิร์ฟเวอร์", "server", "รีเซ็ต", "reset", "restart",
    "เปิดไฟ", "ปิดไฟ", "เปิดแอร์", "ปิดแอร์", "กี่โมง", "สภาพอากาศ", "ข่าว",
    "คอร์ดเพลง", "เล่นเพลง", "เปิดเพลง", "ใครสร้างคุณ",
]


class LineImageCache:
    """Memory-bounded LINE image cache with dict-like compatibility helpers."""

    def __init__(
        self,
        max_entries: int = 12,
        ttl_sec: float = IMAGE_CACHE_TTL,
        max_total_bytes: int = 8 * 1024 * 1024,
        register_pressure_hook: bool = True,
    ) -> None:
        self._cache: BoundedTTLCache[str] = BoundedTTLCache(
            max_entries=max_entries,
            default_ttl_sec=ttl_sec,
            max_total_bytes=max_total_bytes,
            size_fn=lambda b64: len(b64),
        )
        if register_pressure_hook:
            get_hardware_governor().register_pressure_callback(
                "line_image_cache",
                self._on_memory_pressure,
            )

    def _on_memory_pressure(self, state: PressureState, _snap: object) -> None:
        if state == PressureState.CRITICAL:
            evicted = self._cache.evict_fraction(1.0)
            if evicted:
                logger.info(f"[LineImageCache] Evicted {evicted} image(s) due to CRITICAL memory pressure.")
        elif state == PressureState.ELEVATED:
            evicted = self._cache.evict_fraction(0.5)
            if evicted:
                logger.info(f"[LineImageCache] Evicted {evicted} image(s) due to ELEVATED memory pressure.")

    def store(self, user_id: str, image_b64: str, timestamp: Optional[float] = None) -> None:
        self._cache.set(user_id, image_b64, timestamp=timestamp)
        logger.info(f"[IMAGE CACHE] Stored image for {user_id[:8]}... (TTL={IMAGE_CACHE_TTL}s)")

    def get_b64(self, user_id: str) -> Optional[str]:
        return self._cache.get(user_id)

    def get_entry(self, user_id: str, now: Optional[float] = None) -> Optional[Dict[str, object]]:
        res = self._cache.get_with_timestamp(user_id, now=now)
        if res is None:
            return None
        b64, ts = res
        return {"b64": b64, "timestamp": ts}

    # Backward-compatible dict-style accessors for tests/legacy callers
    def get(
        self,
        user_id: str,
        default: Optional[Dict[str, object]] = None,
        now: Optional[float] = None,
    ) -> Optional[Dict[str, object]]:
        entry = self.get_entry(user_id, now=now)
        return entry if entry is not None else default

    def __setitem__(self, user_id: str, entry: Dict[str, object]) -> None:
        b64 = str(entry.get("b64", ""))
        ts_raw = entry.get("timestamp")
        ts = float(ts_raw) if isinstance(ts_raw, (int, float)) else time.time()
        self.store(user_id, b64, timestamp=ts)

    def pop(self, user_id: str, default: object = None) -> object:
        return self._cache.pop(user_id, default)

    def clear(self) -> None:
        self._cache.clear()

    def __len__(self) -> int:
        return len(self._cache)

    def stats(self) -> Dict[str, object]:
        return self._cache.stats()


def should_use_image_cache(
    text: str,
    user_id: Optional[str],
    cache: LineImageCache | Dict[str, Dict[str, object]],
    now: Optional[float] = None,
) -> bool:
    """Decide accurately whether a LINE text query refers to a recently cached image."""
    t = text.lower().strip()
    if not user_id:
        return False
    entry = cache.get_entry(user_id, now=now) if isinstance(cache, LineImageCache) else cache.get(user_id)
    if not entry:
        return False

    cur_time = now if now is not None else time.time()
    age = cur_time - float(entry.get("timestamp", 0))
    if age > FOLLOWUP_WINDOW_SEC:
        return False

    if any(kw in t for kw in STRICT_NON_IMAGE_KEYWORDS):
        return False

    if age <= AUTO_ATTACH_WINDOW_SEC:
        return True

    if any(kw in t for kw in IMAGE_FOLLOWUP_EXPLICIT_KEYWORDS):
        return True
    if len(t) <= 40 and any(kw in t for kw in IMAGE_REFERENCE_HINTS):
        return True

    if any(kw in t for kw in NON_IMAGE_QUERY_KEYWORDS):
        return False
    return False


def text_refers_to_missing_image(text: str) -> bool:
    """Return True if the user explicitly references a sent image when no image is cached."""
    t = text.lower().strip()
    explicit = ("ดูรูปที่ส่ง", "รูปที่ส่ง", "ภาพที่ส่ง", "รูปนี้", "ภาพนี้", "ในรูป", "ในภาพ", "ดูรูป", "รูปเมื่อกี้")
    return any(k in t for k in explicit)
