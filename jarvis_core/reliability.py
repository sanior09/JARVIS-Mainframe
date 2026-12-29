"""
jarvis_core/reliability.py
─────────────────────────────────────────────────────
Lightweight, thread-safe Provider Health Monitor & Fallback Event Registry.
Tracks live status, latency, failure reasons, and silent failover transitions
across LLM, image generation, memory/DB, and background subsystems with minimal
memory overhead (bounded ring buffer, zero external dependencies).
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional

_LOCK = threading.RLock()
_BOOT_TIME = time.time()
_PROVIDERS: Dict[str, Dict[str, Any]] = {}
_FALLBACK_EVENTS: Deque[Dict[str, Any]] = deque(maxlen=50)

_DOWN_THRESHOLD = 3


def _short_err(err: Any, max_len: int = 180) -> str:
    txt = str(err or "").replace("\r", " ").replace("\n", " ").strip()
    if len(txt) > max_len:
        return txt[: max_len - 3] + "..."
    return txt


def _ensure_entry_unlocked(name: str) -> Dict[str, Any]:
    key = (name or "unknown").strip().lower()
    if key not in _PROVIDERS:
        _PROVIDERS[key] = {
            "name": key,
            "status": "idle",  # idle | ok | degraded | down
            "consecutive_failures": 0,
            "total_ok": 0,
            "total_failures": 0,
            "last_ok_at": None,
            "last_error_at": None,
            "last_error": None,
            "last_latency_ms": None,
            "active_fallback": None,
        }
    return _PROVIDERS[key]


def record_provider_ok(name: str, latency_ms: Optional[float] = None) -> None:
    """Record a successful call to a provider/subsystem."""
    now = time.time()
    with _LOCK:
        entry = _ensure_entry_unlocked(name)
        entry["status"] = "ok"
        entry["consecutive_failures"] = 0
        entry["total_ok"] += 1
        entry["last_ok_at"] = now
        entry["active_fallback"] = None
        if latency_ms is not None:
            entry["last_latency_ms"] = round(float(latency_ms), 1)


def record_provider_failure(name: str, error: Any, latency_ms: Optional[float] = None) -> None:
    """Record a failed call to a provider/subsystem."""
    now = time.time()
    with _LOCK:
        entry = _ensure_entry_unlocked(name)
        entry["consecutive_failures"] += 1
        entry["total_failures"] += 1
        entry["last_error_at"] = now
        entry["last_error"] = _short_err(error)
        if latency_ms is not None:
            entry["last_latency_ms"] = round(float(latency_ms), 1)
        if entry["consecutive_failures"] >= _DOWN_THRESHOLD:
            entry["status"] = "down"
        else:
            entry["status"] = "degraded"


def record_fallback(primary: str, fallback: str, reason: Any = "") -> None:
    """Record a failover transition from primary provider to backup provider."""
    now = time.time()
    p_key = (primary or "unknown").strip().lower()
    f_key = (fallback or "unknown").strip().lower()
    reason_txt = _short_err(reason)
    with _LOCK:
        p_entry = _ensure_entry_unlocked(p_key)
        p_entry["active_fallback"] = f_key
        _FALLBACK_EVENTS.append({
            "timestamp": now,
            "from": p_key,
            "to": f_key,
            "reason": reason_txt,
        })


def get_health_snapshot() -> Dict[str, Dict[str, Any]]:
    """Return a JSON-safe snapshot of all tracked providers."""
    with _LOCK:
        return {k: dict(v) for k, v in sorted(_PROVIDERS.items())}


def get_recent_events(limit: int = 10) -> List[Dict[str, Any]]:
    """Return the most recent failover events (newest first)."""
    with _LOCK:
        items = list(_FALLBACK_EVENTS)
    items.reverse()
    return items[: max(1, int(limit))]


def get_overall_status() -> str:
    """Compute overall system status: 'ok', 'degraded', or 'critical'."""
    with _LOCK:
        if not _PROVIDERS:
            return "ok"
        statuses = [v["status"] for v in _PROVIDERS.values()]
    down_count = statuses.count("down")
    degraded_count = statuses.count("degraded")
    if down_count >= 2:
        return "critical"
    if down_count >= 1 or degraded_count >= 1:
        return "degraded"
    return "ok"


def get_uptime_sec() -> float:
    return round(max(0.0, time.time() - _BOOT_TIME), 1)


def format_thai_status_report() -> str:
    """Format a concise Thai diagnostic report of providers & recent fallbacks."""
    snap = get_health_snapshot()
    events = get_recent_events(limit=5)
    overall = get_overall_status().upper()
    lines = [f"สถานะระบบรวม: {overall} (uptime {get_uptime_sec():.0f}s)"]
    if not snap:
        lines.append("- ยังไม่มีบันทึกการเรียกใช้ provider ในรอบนี้ครับ")
    else:
        badge_map = {"ok": "OK", "degraded": "WARN", "down": "DOWN", "idle": "IDLE"}
        for name, info in snap.items():
            badge = badge_map.get(info["status"], info["status"].upper())
            extra = []
            if info.get("last_latency_ms") is not None:
                extra.append(f"{info['last_latency_ms']}ms")
            if info.get("active_fallback"):
                extra.append(f"fallback->{info['active_fallback']}")
            if info.get("status") in ("degraded", "down") and info.get("last_error"):
                extra.append(info["last_error"])
            suffix = f" ({', '.join(extra)})" if extra else ""
            lines.append(f"- [{badge}] {name}{suffix}")
    if events:
        lines.append("การสลับตัวสำรองล่าสุด:")
        for ev in events:
            lines.append(f"  • {ev['from']} -> {ev['to']} ({ev['reason'] or 'no detail'})")
    return "\n".join(lines)


def reset_for_tests() -> None:
    """Clear all tracked state (intended strictly for unit/smoke tests)."""
    with _LOCK:
        _PROVIDERS.clear()
        _FALLBACK_EVENTS.clear()
