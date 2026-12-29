"""
jarvis_core/iot_bridge.py
─────────────────────────────────────────────────────
Lightweight HTTP Polling IoT / ESP32 Bridge for J.A.R.V.I.S.
No external MQTT broker required — works cleanly on a 8 GB RAM host and home LAN:
  - ESP32 nodes POST readings to /api/iot/telemetry every 10–30s
  - Server validates bounds, checks safety alerts, persists compact history,
    and returns piggybacked pending commands (relay_on/off, led_set, etc.).
"""

from __future__ import annotations

import hmac
import json
import os
import sqlite3
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

_LOCK = threading.RLock()
_DEVICES: Dict[str, Dict[str, Any]] = {}
_COMMAND_QUEUES: Dict[str, Deque[Dict[str, Any]]] = {}
_ALERTS: Deque[Dict[str, Any]] = deque(maxlen=40)

ALLOWED_ACTIONS = frozenset({
    "relay_on",
    "relay_off",
    "relay_toggle",
    "led_set",
    "reboot",
    "status_ping",
})

ONLINE_SEC = 90.0
STALE_SEC = 300.0


def verify_iot_token(provided_token: Optional[str]) -> bool:
    """
    If JARVIS_IOT_TOKEN is configured in env, enforce constant-time check.
    When unset (local trusted LAN dev), allow access.
    """
    expected = (os.getenv("JARVIS_IOT_TOKEN") or "").strip()
    if not expected:
        return True
    given = (provided_token or "").strip()
    return hmac.compare_digest(expected, given)


def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


def _evaluate_alerts(device_id: str, metrics: Dict[str, Any], now: float) -> List[Dict[str, Any]]:
    alerts: List[Dict[str, Any]] = []
    temp = metrics.get("temperature_c")
    hum = metrics.get("humidity_pct")
    volt = metrics.get("voltage_v")
    if temp is not None and temp >= 38.0:
        alerts.append({"device_id": device_id, "level": "warn", "code": "HIGH_TEMP", "message": f"อุณหภูมิสูง {temp}°C", "timestamp": now})
    if hum is not None and hum >= 85.0:
        alerts.append({"device_id": device_id, "level": "warn", "code": "HIGH_HUMIDITY", "message": f"ความชื้นสูง {hum}%", "timestamp": now})
    if volt is not None and 0.0 < volt < 3.0:
        alerts.append({"device_id": device_id, "level": "critical", "code": "LOW_VOLTAGE", "message": f"แรงดันไฟต่ำผิดปกติ {volt}V (เสี่ยง brownout)", "timestamp": now})
    return alerts


def _persist_reading(db_path: Optional[str], device_id: str, metrics: Dict[str, Any], now: float) -> None:
    if not db_path:
        return
    try:
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        conn = sqlite3.connect(db_path, timeout=5)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS iot_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_id TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    metrics_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "INSERT INTO iot_telemetry (device_id, timestamp, metrics_json) VALUES (?, ?, ?)",
                (device_id, now, json.dumps(metrics, ensure_ascii=False)),
            )
            # Keep DB compact (retain latest 2,000 rows)
            conn.execute(
                "DELETE FROM iot_telemetry WHERE id NOT IN "
                "(SELECT id FROM iot_telemetry ORDER BY id DESC LIMIT 2000)"
            )
            conn.commit()
        finally:
            conn.close()
    except sqlite3.Error:
        pass


def record_sensor_reading(
    device_id: str,
    payload: Dict[str, Any],
    db_path: Optional[str] = None,
    now: Optional[float] = None,
) -> Dict[str, Any]:
    """Validate & record telemetry from an ESP32/IoT node, returning pending commands."""
    clean_id = (device_id or "").strip().lower()[:48]
    if not clean_id:
        raise ValueError("Missing device_id")

    ts = float(now if now is not None else time.time())
    metrics: Dict[str, Any] = {}
    for k in ("temperature_c", "humidity_pct", "pressure_hpa", "voltage_v", "lux", "rssi_dbm"):
        v = _safe_float(payload.get(k))
        if v is not None:
            metrics[k] = v
    if "relay_on" in payload:
        metrics["relay_on"] = bool(payload.get("relay_on"))
    if "presence" in payload:
        metrics["presence"] = bool(payload.get("presence"))
    if "firmware" in payload and isinstance(payload["firmware"], str):
        metrics["firmware"] = payload["firmware"][:32]

    device_type = str(payload.get("device_type") or "esp32_node")[:32]
    room = str(payload.get("room") or "desk")[:32]

    new_alerts = _evaluate_alerts(clean_id, metrics, ts)
    with _LOCK:
        _DEVICES[clean_id] = {
            "device_id": clean_id,
            "device_type": device_type,
            "room": room,
            "last_seen": ts,
            "metrics": metrics,
            "alerts": new_alerts,
        }
        for al in new_alerts:
            _ALERTS.append(al)
        q = _COMMAND_QUEUES.get(clean_id)
        commands = []
        if q:
            while q:
                commands.append(q.popleft())

    _persist_reading(db_path, clean_id, metrics, ts)
    return {
        "status": "ok",
        "device_id": clean_id,
        "timestamp": ts,
        "alerts": new_alerts,
        "commands": commands,
    }


def enqueue_command(
    device_id: str,
    action: str,
    value: Any = None,
    now: Optional[float] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """Queue a validated command for delivery on the device's next telemetry poll."""
    clean_id = (device_id or "").strip().lower()[:48]
    clean_action = (action or "").strip().lower()
    if not clean_id:
        return False, {"error": "Missing device_id"}
    if clean_action not in ALLOWED_ACTIONS:
        return False, {"error": f"Action '{clean_action}' not allowed. Allowed: {sorted(ALLOWED_ACTIONS)}"}

    cmd = {
        "action": clean_action,
        "value": value,
        "queued_at": float(now if now is not None else time.time()),
    }
    with _LOCK:
        q = _COMMAND_QUEUES.setdefault(clean_id, deque(maxlen=10))
        q.append(cmd)
        depth = len(q)
    return True, {"status": "queued", "device_id": clean_id, "command": cmd, "queue_depth": depth}


def get_devices_snapshot(now: Optional[float] = None) -> Dict[str, Any]:
    """Return online/stale/offline status for every registered IoT node."""
    cur = float(now if now is not None else time.time())
    devices = []
    with _LOCK:
        for dev in _DEVICES.values():
            age = max(0.0, cur - dev["last_seen"])
            if age <= ONLINE_SEC:
                state = "online"
            elif age <= STALE_SEC:
                state = "stale"
            else:
                state = "offline"
            devices.append({
                "device_id": dev["device_id"],
                "device_type": dev["device_type"],
                "room": dev["room"],
                "state": state,
                "age_sec": round(age, 1),
                "last_seen": dev["last_seen"],
                "metrics": dict(dev["metrics"]),
                "alerts": list(dev["alerts"]),
                "pending_commands": len(_COMMAND_QUEUES.get(dev["device_id"], ())),
            })
        recent_alerts = list(_ALERTS)[::-1][:10]
    return {
        "total": len(devices),
        "online": sum(1 for d in devices if d["state"] == "online"),
        "devices": sorted(devices, key=lambda x: x["device_id"]),
        "recent_alerts": recent_alerts,
    }


def format_thai_iot_summary(now: Optional[float] = None) -> str:
    snap = get_devices_snapshot(now=now)
    if snap["total"] == 0:
        return "ยังไม่มีอุปกรณ์ IoT/ESP32 ส่งสัญญาณเข้ามาในรอบนี้ครับท่าน"
    lines = [f"สถานะอุปกรณ์ IoT: ออนไลน์ {snap['online']}/{snap['total']} เครื่อง"]
    for d in snap["devices"]:
        m = d["metrics"]
        parts = []
        if "temperature_c" in m:
            parts.append(f"{m['temperature_c']}°C")
        if "humidity_pct" in m:
            parts.append(f"{m['humidity_pct']}%RH")
        if "relay_on" in m:
            parts.append("รีเลย์เปิด" if m["relay_on"] else "รีเลย์ปิด")
        detail = ", ".join(parts) if parts else "no metrics"
        lines.append(f"- [{d['state'].upper()}] {d['device_id']} ({d['room']}): {detail}")
    return "\n".join(lines)


def reset_for_tests() -> None:
    with _LOCK:
        _DEVICES.clear()
        _COMMAND_QUEUES.clear()
        _ALERTS.clear()
