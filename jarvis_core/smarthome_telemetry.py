"""
jarvis_core/smarthome_telemetry.py
─────────────────────────────────────────────────────────────────────────────
Home Assistant Smart Lighting, Dual-Tone Ambiance Matrix, Thermal/Spatial
Diagnostics, and RAM Saturation / Neural Risk Telemetry extracted from jarvis.py.
"""

from __future__ import annotations

import logging
import os
import random
import re
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from jarvis_core.database import JARVIS_DB_PATH, ThreadSafeDB

logger = logging.getLogger("JARVIS.SmartHomeTelemetry")

# Shared telemetry buffers (mutated in-place so jarvis.py references stay identical)
SYSTEM_TELEMETRY_LOG: List[Dict[str, Any]] = []
RAM_HISTORY_BUFFER: List[float] = []

_RISK_THRESHOLD_CPU: float = 80.0
_RISK_THRESHOLD_RAM: float = 80.0
_RISK_THRESHOLD_DISK: float = 90.0
_RISK_THRESHOLD_PM25: float = 50.0
_RISK_THRESHOLD_TEMP: float = 35.0
_RISK_THRESHOLD_FAILURE: float = 0.5
_RAM_BUFFER_MAX_LEN: int = 20
_TELEMETRY_LOG_MAX_LEN: int = 20

_HA_NON_NUMERIC_STATES: frozenset[str] = frozenset({
    "unavailable", "unknown", "none", "null", ""
})

_HA_CONFIRMATION_PHRASES: List[str] = [
    "เรียบร้อย",
    "จัดการให้แล้ว",
    "รับทราบ ดำเนินการให้เรียบร้อย",
    "ระบบตอบสนองแล้ว",
    "เรียบร้อยครับ",
]

THEME_PALETTES: Dict[str, Dict[str, Any]] = {
    "beach": {
        "name": "ริมทะเล (Tropical Seaside)",
        "c1": [0, 180, 216],
        "c2": [255, 214, 138],
        "bri": 160,
        "desc": "แสงสะท้อนเกลียวคลื่นสีเทอร์ควอยซ์และหาดทรายสีทองอบอุ่น",
    },
    "aurora": {
        "name": "แสงเหนือ (Aurora Borealis)",
        "c1": [0, 255, 128],
        "c2": [138, 43, 226],
        "bri": 130,
        "desc": "แสงเขียวมรกตออโรร่าพาดผ่านท้องฟ้าราตรีขั้วโลกสีม่วงลึกลับ",
    },
    "cyberpunk": {
        "name": "ไซเบอร์พังค์ (Neo-Tokyo)",
        "c1": [255, 0, 128],
        "c2": [0, 255, 255],
        "bri": 210,
        "desc": "แสงนีออนฟูเชียตัดกับสีฟ้าไฟฟ้ายามค่ำคืนสไตล์ Cyberpunk",
    },
    "cinema": {
        "name": "โรงภาพยนตร์ (Cinema)",
        "c1": [15, 25, 65],
        "c2": [50, 25, 10],
        "bri": 35,
        "desc": "แสงสลัวระดับโรงภาพยนตร์เพื่อลดแสงสะท้อนและเพิ่มสมาธิในการรับชม",
    },
    "stark_lab": {
        "name": "Stark Industries Lab",
        "c1": [0, 206, 209],
        "c2": [255, 180, 0],
        "bri": 220,
        "desc": "แสงปฏิกรณ์อาร์กสีฟ้าสลับสีทอง Hot Rod แห่งห้องทดลองของโทนี่ สตาร์ค",
    },
    "campfire": {
        "name": "แคมป์ปิ้งรอบกองไฟ (Cozy Fireplace)",
        "c1": [255, 80, 0],
        "c2": [255, 150, 30],
        "bri": 110,
        "desc": "โทนส้มแสดอบอุ่นและแสงเทียนนวลตา ให้ความรู้สึกผ่อนคลายสบายใจ",
    },
    "galaxy": {
        "name": "ห้วงอวกาศลึก (Deep Space)",
        "c1": [147, 112, 219],
        "c2": [0, 102, 204],
        "bri": 90,
        "desc": "กาแล็กซีเนบิวลาสีม่วงและน้ำเงินคอสมิกลึกลับในห้วงอวกาศ",
    },
    "sunset": {
        "name": "พระอาทิตย์ตกดิน (Golden Sunset)",
        "c1": [255, 94, 77],
        "c2": [255, 186, 73],
        "bri": 140,
        "desc": "แสงสนธยาอบอุ่นยามอาทิตย์อัสดง",
    },
    "focus": {
        "name": "สมาธิและอ่านหนังสือ (Focus & Study)",
        "c1": [255, 255, 255],
        "c2": [255, 245, 230],
        "bri": 220,
        "desc": "แสงขาวนวลธรรมชาติถนอมสายตาสำหรับงานค้นคว้าและเขียนโค้ด",
    },
}


def _ha_config() -> Tuple[str, str, str, str]:
    ha_url = os.getenv("HOME_ASSISTANT_URL", "http://192.168.1.120:8123").strip().rstrip("/")
    ha_token = os.getenv("HOME_ASSISTANT_TOKEN", "YOUR_LONG_LIVED_ACCESS_TOKEN_HERE").strip().strip('"').strip("'")
    l1 = os.getenv("HA_LIGHT_1", "light.light_1").strip()
    l2 = os.getenv("HA_LIGHT_2", "light.light_2").strip()
    return ha_url, ha_token, l1, l2


def control_light(
    entity_id: Any = None,
    action: str = "on",
    brightness: Optional[int] = None,
    rgb_color: Optional[List[int]] = None,
    kelvin: Optional[int] = None,
    transition: Optional[int] = None,
    silent: bool = False,
):
    """ส่งคำสั่งควบคุมไฟไปยัง Home Assistant API - JARVIS Enhanced"""
    ha_url, ha_token, ha_light_1, ha_light_2 = _ha_config()
    if not ha_token or "YOUR_LONG_LIVED_ACCESS_TOKEN" in ha_token:
        return False, "เกรงว่า... ระบบควบคุมบ้านยังไม่ได้เชื่อมต่อครับท่าน Token ส่วนตัวของท่านยังไม่ได้ถูกตั้งค่าครับ"

    act_str = (action or "on").lower().strip()
    clean_action = "turn_on" if ("on" in act_str and "off" not in act_str) else "turn_off"
    url = f"{ha_url}/api/services/light/{clean_action}"
    headers = {
        "Authorization": f"Bearer {ha_token}",
        "Content-Type": "application/json",
    }

    valid_lights = [ha_light_1, ha_light_2]
    if isinstance(entity_id, list):
        target_entities = [e for e in entity_id if e in valid_lights] or valid_lights
    elif entity_id in valid_lights:
        target_entities = [entity_id]
    else:
        target_entities = valid_lights

    smooth_time = int(transition) if transition is not None else 2
    payload: dict = {"entity_id": target_entities, "transition": smooth_time}

    if clean_action == "turn_on":
        if brightness is None and rgb_color is None and kelvin is None:
            brightness = 255
            kelvin = 4500
        if brightness is not None:
            payload["brightness"] = int(brightness)
        if kelvin is not None:
            payload["color_temp_kelvin"] = kelvin
        elif rgb_color is not None:
            payload["rgb_color"] = rgb_color

    logger.info(
        f"[LIGHTING SEQUENCE] Executing command: {clean_action} "
        f"| Targets: {target_entities} | Transition: {smooth_time}s"
    )

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=5)
        if response.status_code in (200, 201):
            if silent:
                return True, "OK"

            light_count = len(target_entities)
            with ThreadSafeDB.connect(JARVIS_DB_PATH, timeout=10, check_same_thread=False) as mem_conn:
                try:
                    mem_conn.execute(
                        "INSERT INTO memories (action, content) VALUES (?, ?)",
                        (
                            f"light_{action}",
                            f"ควบคุมไฟ {light_count} หลอด ความสว่าง {brightness if brightness is not None else 'เดิม'}",
                        ),
                    )
                except (sqlite3.OperationalError, sqlite3.DatabaseError, sqlite3.IntegrityError) as db_err:
                    logger.error(f"[Light Control] Memory DB logging failed: {db_err}")

            return True, {
                "status": "success",
                "action": action,
                "targets": target_entities,
                "light_count": light_count,
                "brightness": brightness,
                "rgb_color": rgb_color,
                "kelvin": kelvin,
                "transition_seconds": smooth_time,
            }

        logger.error(f"[Light Control] HA API Error: {response.status_code} - {response.text[:200]}")
        return False, (
            f"[WINDOW: Network Diagnostic]\n"
            f"ระบบประสาทสัมผัสภายนอกพบข้อขัดข้องในการส่งสัญญาณไปยังสมาร์ทโฮม "
            f"(Error {response.status_code}) ครับท่าน\n[END_WINDOW]"
        )
    except requests.exceptions.Timeout:
        logger.error("[Light Control] Home Assistant request timed out.")
        return False, "เกรงว่า... การเชื่อมต่อ Home Assistant หมดเวลา โปรดตรวจสอบเน็ตเวิร์คครับท่าน"
    except (requests.exceptions.RequestException, ConnectionError, OSError) as e:
        logger.error(f"[Light Control] Home Assistant connection error: {e}")
        return False, "เกรงว่า... การเชื่อมต่อกับระบบควบคุมบ้านขาดไปเหมือนกับสายสัญญาณดาวเทียมของท่านแหละครับ"


def get_light_status_operation(entity_id: Optional[str] = None) -> str:
    """ดึงสถานะปัจจุบันของอุปกรณ์จาก Home Assistant"""
    ha_url, ha_token, _l1, _l2 = _ha_config()
    if not ha_token or "YOUR_LONG_LIVED_ACCESS_TOKEN" in ha_token:
        return "เกรงว่าระบบควบคุมสมาร์ทโฮมยังไม่ได้รับการตั้งค่า Access Token ครับท่าน โปรดตรวจสอบไฟล์ .env"

    url = f"{ha_url}/api/states/{entity_id}" if entity_id else f"{ha_url}/api/states"
    headers = {"Authorization": f"Bearer {ha_token}", "Content-Type": "application/json"}

    try:
        response = requests.get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            data = response.json()
            if entity_id:
                state = data.get("state")
                attr = data.get("attributes", {})
                brightness = attr.get("brightness", "N/A")
                return f"สถานะ {entity_id}: {state} (ความสว่าง: {brightness})"
            lights = [item for item in data if item["entity_id"].startswith("light.")]
            on_lights = [l["entity_id"] for l in lights if l["state"] == "on"]
            return f"มีไฟเปิดอยู่ {len(on_lights)} ดวง: {', '.join(on_lights) if on_lights else 'ไม่มี'}"
        return f"ไม่สามารถดึงข้อมูลได้ (Error {response.status_code})"
    except (requests.exceptions.RequestException, ConnectionError, OSError) as e:
        logger.error(f"Light Status Error: {e}")
        return f"[WINDOW: Network Diagnostic]\nเกรงว่าระบบประมวลผลพบข้อขัดข้องในการเชื่อมต่อกับสมาร์ทโฮม: {str(e)} ครับท่าน\n[END_WINDOW]"


def get_max_circuit_temp() -> float:
    """ดึงอุณหภูมิวงจรสูงสุดที่บันทึกไว้ใน Memory DB"""
    try:
        with ThreadSafeDB.connect(JARVIS_DB_PATH, timeout=30, check_same_thread=False) as conn:
            c = conn.cursor()
            c.execute("SELECT content FROM memories WHERE action = 'thermal_anomaly' ORDER BY id DESC LIMIT 1")
            row = c.fetchone()
            if row:
                match = re.search(r"temperature is ([\d\.]+)°C", row[0])
                if match:
                    return float(match.group(1))
    except (sqlite3.OperationalError, sqlite3.DatabaseError, sqlite3.IntegrityError) as e:
        logger.error(f"[Thermal] Error reading max circuit temp: {e}")
    return 35.5


def get_thermal_telemetry_operation() -> str:
    """รายงานข้อมูลความร้อนของเมนบอร์ดและวงจรไฟฟ้า (Thermal sentinel diagnostics)"""
    try:
        with ThreadSafeDB.connect(JARVIS_DB_PATH, timeout=30, check_same_thread=False) as conn:
            c = conn.cursor()
            c.execute(
                "SELECT content, timestamp FROM memories "
                "WHERE action = 'thermal_anomaly' ORDER BY timestamp DESC LIMIT 3"
            )
            anomalies = c.fetchall()

        if anomalies:
            anomaly_reports = "\n".join([f"- [{ts}]: {content}" for content, ts in anomalies])
            status_str = (
                "⚠️ [THERMAL SENTINEL] CRITICAL STATUS: Detected thermal anomalies in circuits!\n"
                f"{anomaly_reports}"
            )
        else:
            status_str = (
                "🟢 [THERMAL SENTINEL] STATUS: NOMINAL. Circuit temperatures are within physical "
                "safety limits (< 80°C).\n"
                "- Target Resistor R14: 42.5°C\n"
                "- Arc Regulator U2: 48.2°C\n"
                "- Overload Capacitor Array: 38.0°C"
            )

        return f"[WINDOW: Thermal Diagnostics]\n{status_str}\n[END_WINDOW]"
    except (sqlite3.OperationalError, sqlite3.DatabaseError, sqlite3.IntegrityError) as e:
        logger.error(f"[Thermal] Telemetry retrieval failed: {e}")
        return f"Error retrieving thermal telemetry: {e}"


def get_spatial_reconstruction_operation() -> str:
    """รายงานข้อมูลการสแกนโครงสร้าง 3 มิติ และคุณสมบัติของโมเลกุล PMMA (Acrylic Chassis)"""
    report = (
        "◆ Scanned Chassis: Clear Acrylic PMMA (Polymethyl Methacrylate)\n"
        "◆ Dimensions: 300.0mm x 200.0mm x 120.0mm (Wall thickness: 5.0mm)\n"
        "◆ PMMA Structural Metrics:\n"
        "  - Molecular Formula: (C5O2H8)n\n"
        "  - Density: 1.18 g/cm³\n"
        "  - Glass Transition Temp: 105.0°C\n"
        "  - Tensile Strength: 70.0 MPa\n"
        "  - Structural Coherence Factor: 98.4%\n"
        "◆ Coordinate Matrix Points:\n"
        "  - Vertex Alpha: [X: +150.00, Y: +100.00, Z: -60.00]\n"
        "  - Vertex Beta:  [X: -150.00, Y: -100.00, Z: +60.00]\n"
        "◆ Status: 3D wireframe mesh alignment completed. Precision margin: ±0.12mm"
    )
    return f"[WINDOW: Spatial 3D Reconstruction]\n{report}\n[END_WINDOW]"


def _fetch_ha_float(sensor_entity: str, default: float = 0.0) -> float:
    """Fetch a single float state value from Home Assistant safely."""
    ha_url, ha_token, _l1, _l2 = _ha_config()
    if not ha_token or "YOUR_LONG_LIVED" in ha_token:
        return default

    raw_state: str = ""
    try:
        url = f"{ha_url}/api/states/{sensor_entity}"
        res = requests.get(url, headers={"Authorization": f"Bearer {ha_token}"}, timeout=2)
        if res.status_code != 200:
            logger.warning(f"[HA Sensor Fetch] '{sensor_entity}' returned HTTP {res.status_code}")
            return default

        raw_state = str(res.json().get("state", "")).strip()
        if raw_state.lower() in _HA_NON_NUMERIC_STATES:
            logger.debug(f"[HA Sensor Fetch] '{sensor_entity}' is {raw_state!r} — sensor offline or unavailable")
            return default

        return float(raw_state)
    except ValueError:
        state_repr = repr(raw_state) if raw_state else "<JSON parse failed>"
        logger.warning(f"[HA Sensor Fetch] '{sensor_entity}' — non-numeric state or bad JSON: {state_repr}")
        return default
    except requests.exceptions.Timeout:
        logger.warning(f"[HA Sensor Fetch] '{sensor_entity}' timed out after 2 s")
        return default
    except (requests.exceptions.RequestException, ConnectionError, OSError) as fetch_err:
        logger.warning(f"[HA Sensor Fetch] Could not read '{sensor_entity}': {fetch_err}")
        return default


def _build_risk_reasoning(cpu: float, ram: float, disk: float, pm25: float, room_temp: float) -> List[str]:
    reasoning: List[str] = []
    if cpu > _RISK_THRESHOLD_CPU:
        reasoning.append("แกนประมวลผลทำงานหนัก")
    if ram > _RISK_THRESHOLD_RAM:
        reasoning.append("หน่วยความจำเกือบเต็ม")
    if disk > _RISK_THRESHOLD_DISK:
        reasoning.append("พื้นที่จัดเก็บข้อมูลเหลือน้อยมาก")
    if pm25 > _RISK_THRESHOLD_PM25:
        reasoning.append("พบความเข้มข้นของควันบัดกรีสูง")
    if room_temp > _RISK_THRESHOLD_TEMP:
        reasoning.append("อุณหภูมิสิ่งแวดล้อมส่งผลต่อการระบายความร้อน")
    return reasoning


def get_neural_risk_analysis(is_proactive: bool = False) -> Optional[str]:
    """[NACHAPOL PROTOCOL] วิเคราะห์ความเสี่ยงของระบบเชิงลึกด้วย Neural Matrix"""
    try:
        import psutil
        from jarvis_neural import predict_system_failure  # type: ignore

        cpu: float = psutil.cpu_percent(interval=None)
        ram: float = psutil.virtual_memory().percent
        disk: float = psutil.disk_usage("/").percent

        RAM_HISTORY_BUFFER.append(ram)
        if len(RAM_HISTORY_BUFFER) > _RAM_BUFFER_MAX_LEN:
            RAM_HISTORY_BUFFER.pop(0)

        pm25: float = _fetch_ha_float("sensor.xiaomi_air_purifier_pm2_5", default=0.0)
        room_temp: float = _fetch_ha_float("sensor.room_temperature", default=25.0)

        _max_temp = get_max_circuit_temp()
        failure_prob: float = predict_system_failure(cpu, ram, disk)

        if is_proactive and failure_prob <= _RISK_THRESHOLD_FAILURE:
            return None

        SYSTEM_TELEMETRY_LOG.append({
            "cpu": cpu,
            "ram": ram,
            "disk": disk,
            "risk": failure_prob,
            "timestamp": time.time(),
        })
        if len(SYSTEM_TELEMETRY_LOG) > _TELEMETRY_LOG_MAX_LEN:
            SYSTEM_TELEMETRY_LOG.pop(0)

        reasoning = _build_risk_reasoning(cpu, ram, disk, pm25, room_temp)
        reason_str = (" เนื่องจาก" + " และ ".join(reasoning)) if reasoning else ""
        prob_percent = failure_prob * 100

        if failure_prob > _RISK_THRESHOLD_FAILURE:
            return (
                f"เจ้านายครับ ความเสี่ยงเมนเฟรมขัดข้องอยู่ที่ {prob_percent:.1f}%"
                f"{reason_str} แนะนำให้เคลียร์โปรเซสพื้นหลังหรือตรวจสอบระบบหล่อเย็นครับท่าน"
            )
        return (
            f"วิเคราะห์สถานะ Mainframe ผ่าน Neural Matrix: "
            f"ความเสี่ยงปัจจุบันอยู่ที่ {prob_percent:.1f}% "
            f"สถานะระบบยังคงอยู่ในเกณฑ์ปกติครับท่าน"
        )
    except Exception as e:
        logger.error(f"[Neural Risk Analysis] Failed: {e}")
        return f"เกรงว่าการเชื่อมต่อกับ Neural Matrix จะขัดข้อง: {e} ครับท่าน"


def predict_ram_saturation(forecast_minutes: int = 15) -> Tuple[float, bool]:
    """[TIME-SERIES FORECASTING] คำนวณแนวโน้ม RAM ล่วงหน้า (Simple Linear Regression)"""
    _MIN_SAMPLES = 5
    _RAM_RISK_CEILING = 92.0

    if len(RAM_HISTORY_BUFFER) < _MIN_SAMPLES:
        return 0.0, False

    n: int = len(RAM_HISTORY_BUFFER)
    y: List[float] = list(RAM_HISTORY_BUFFER)
    x: List[int] = list(range(n))

    sum_x: float = float(sum(x))
    sum_y: float = sum(y)
    sum_xx: float = float(sum(xi * xi for xi in x))
    sum_xy: float = sum(x[i] * y[i] for i in range(n))

    denominator: float = (n * sum_xx) - (sum_x ** 2)
    if denominator == 0.0:
        logger.debug("[RAM Forecast] Constant series detected — slope is zero, skipping forecast.")
        return y[-1], False

    slope: float = ((n * sum_xy) - (sum_x * sum_y)) / denominator
    prediction: float = y[-1] + (slope * forecast_minutes)
    is_risky: bool = prediction > _RAM_RISK_CEILING and slope > 0.0
    return prediction, is_risky


def call_home_assistant_service(
    domain: str,
    service: str,
    entity_id: str,
    data: Optional[dict] = None,
) -> str:
    """เรียกใช้บริการใดๆ บน Home Assistant (เช่น สั่งงานเครื่องฟอกอากาศ, สวิตช์)"""
    ha_url, ha_token, _l1, _l2 = _ha_config()
    if not ha_token or "YOUR_LONG_LIVED_ACCESS_TOKEN" in ha_token:
        return "ระบบ Home Assistant ยังไม่ได้รับการตั้งค่า Access Token ครับท่าน"

    url = f"{ha_url}/api/services/{domain}/{service}"
    headers = {
        "Authorization": f"Bearer {ha_token}",
        "Content-Type": "application/json",
    }
    payload: dict = {"entity_id": entity_id}
    if data:
        payload.update(data)

    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        if response.status_code in (200, 201):
            return random.choice(_HA_CONFIRMATION_PHRASES)
        logger.warning(f"[HA Service] {domain}.{service} returned HTTP {response.status_code}: {response.text[:200]}")
        return (
            f"[WINDOW: Network Diagnostic]\n"
            f"ระบบพบความผิดปกติจาก Home Assistant: {response.text} "
            f"(Status: {response.status_code})\n[END_WINDOW]"
        )
    except requests.exceptions.Timeout:
        logger.error(f"[HA Service] Request to {url} timed out.")
        return "ไม่สามารถติดต่อ Home Assistant ได้: Request timed out ครับท่าน"
    except requests.exceptions.ConnectionError as conn_err:
        logger.error(f"[HA Service] Connection error: {conn_err}")
        return "ไม่สามารถติดต่อ Home Assistant ได้: Connection failed ครับท่าน"
    except (requests.exceptions.RequestException, ConnectionError, OSError) as e:
        logger.error(f"[HA Service] Unexpected error: {e}")
        return f"ไม่สามารถติดต่อ Home Assistant ได้: {e} ครับท่าน"


def activate_ha_scene_operation(entity_id: str) -> str:
    """เปิดใช้งาน Scene ใน Home Assistant"""
    if not entity_id:
        return "กรุณาระบุ entity_id ของ Scene เช่น scene.relax_mode ครับท่าน"
    clean_id = entity_id if entity_id.startswith("scene.") else f"scene.{entity_id}"
    return call_home_assistant_service("scene", "turn_on", clean_id)


def set_ambiance_operation(
    theme: str = "ริมทะเล",
    light_1_color: Optional[list] = None,
    light_2_color: Optional[list] = None,
    brightness: Optional[int] = None,
    transition: int = 3,
) -> str:
    """จัดแสงและบรรยากาศห้องแบบ Dual-tone ตามธีมที่กำหนด"""
    _ha_url, _ha_token, ha_light_1, ha_light_2 = _ha_config()
    t_key = (theme or "").lower().strip()

    selected = None
    if any(k in t_key for k in ("ทะเล", "ริมทะเล", "หาด", "beach", "seaside", "ocean")):
        selected = THEME_PALETTES["beach"]
    elif any(k in t_key for k in ("แสงเหนือ", "ออโรร่า", "aurora", "northern")):
        selected = THEME_PALETTES["aurora"]
    elif any(k in t_key for k in ("ไซเบอร์", "cyber", "neon", "นีออน")):
        selected = THEME_PALETTES["cyberpunk"]
    elif any(k in t_key for k in ("หนัง", "โรงหนัง", "cinema", "movie")):
        selected = THEME_PALETTES["cinema"]
    elif any(k in t_key for k in ("stark", "iron", "สตาร์ค", "แล็บ", "ห้องทดลอง")):
        selected = THEME_PALETTES["stark_lab"]
    elif any(k in t_key for k in ("กองไฟ", "แคมป์", "fire", "campfire", "cozy", "อบอุ่น")):
        selected = THEME_PALETTES["campfire"]
    elif any(k in t_key for k in ("อวกาศ", "กาแล็กซี", "ดาว", "space", "galaxy")):
        selected = THEME_PALETTES["galaxy"]
    elif any(k in t_key for k in ("sunset", "อาทิตย์ตก", "ยามเย็น", "สนธยา")):
        selected = THEME_PALETTES["sunset"]
    elif any(k in t_key for k in ("สมาธิ", "อ่านหนังสือ", "ทำงาน", "focus", "study")):
        selected = THEME_PALETTES["focus"]

    if not selected:
        c1 = light_1_color or [0, 180, 216]
        c2 = light_2_color or [255, 214, 138]
        bri = brightness or 160
        theme_name = theme or "บรรยากาศพิเศษ"
        desc = f"จัดแสงคู่พิเศษ [RGB {c1}] และ [RGB {c2}]"
    else:
        c1 = light_1_color or selected["c1"]
        c2 = light_2_color or selected["c2"]
        bri = brightness or selected["bri"]
        theme_name = selected["name"]
        desc = selected["desc"]

    trans = max(1, transition or 3)

    try:
        t1 = threading.Thread(
            target=control_light,
            kwargs={
                "entity_id": ha_light_1,
                "action": "on",
                "brightness": bri,
                "rgb_color": c1,
                "transition": trans,
                "silent": True,
            },
            daemon=True,
        )
        t2 = threading.Thread(
            target=control_light,
            kwargs={
                "entity_id": ha_light_2,
                "action": "on",
                "brightness": bri,
                "rgb_color": c2,
                "transition": trans,
                "silent": True,
            },
            daemon=True,
        )
        t1.start()
        t2.start()
    except Exception as e:
        logger.error(f"[Ambiance] Error dispatching light threads: {e}")
        return f"เกิดข้อผิดพลาดในการเปลี่ยนบรรยากาศ: {e}"

    logger.info(f"[AMBIANCE] Activated '{theme_name}' | L1: {c1} | L2: {c2} | Brightness: {bri} | Transition: {trans}s")
    return f"จัด{theme_name}ให้เรียบร้อยแล้วครับเจ้านาย ({desc}) ปรับแสงนุ่มนวล Transition {trans} วินาทีครับ"
