"""
Unit and Flask API tests for modules/hologram_3d_studio.py (Thai-First Commands) and web asset wiring.
"""

from flask import Flask
import pytest

from modules.hologram_3d_studio import (
    Hologram3DStudioManager,
    MODELS_CATALOG,
    register_hologram_3d_routes,
)


def test_hologram_3d_manager_lifecycle():
    mgr = Hologram3DStudioManager()
    assert mgr.initialize({"mode": "test"}) is True
    tel = mgr.get_telemetry()
    assert tel["name"] == "Hologram3DStudio"
    assert tel["active"] is True
    assert tel["active_model"] == "gaming_pc"

    res = mgr.execute_intent("command", {"command": "แยกชิ้นส่วน"})
    assert res["status"] == "success"
    assert res["result"]["state"]["exploded"] is True
    assert res["result"]["state"]["xray_active"] is True
    assert res["result"]["state"]["center_badge"] == "แยกชิ้นส่วน 3 มิติ"
    assert "แยกชิ้นส่วน" in res["result"]["reply_th"]

    mgr.shutdown()
    assert mgr.get_telemetry()["active"] is False


def test_hologram_3d_thai_commands_and_thermal_modes():
    mgr = Hologram3DStudioManager()
    mgr.initialize()

    # แยกชิ้นส่วน & ประกอบกลับ
    res = mgr.process_command("แยกชิ้นส่วน")
    assert res["state"]["exploded"] is True
    assert res["state"]["xray_active"] is True
    assert res["state"]["center_badge"] == "แยกชิ้นส่วน 3 มิติ"

    st = mgr.process_command("ประกอบกลับ")["state"]
    assert st["exploded"] is False
    assert st["power_level"] == 35
    assert st["cpu_temp_c"] == 36
    assert st["center_badge"] == "สร้างในรูปแบบ 3 มิติ"

    # เดินเครื่องเต็มกำลัง 100%
    st = mgr.process_command("เต็มกำลัง")["state"]
    assert st["power_level"] == 100
    assert st["cpu_temp_c"] == 71
    assert st["gpu_temp_c"] == 74
    assert st["center_badge"] == "เร่งกำลังสูงสุด 100%"

    # ดูทิศทางลมและความร้อน
    st = mgr.process_command("ประกอบกลับ")["state"]
    st = mgr.process_command("ดูทิศทางลม")["state"]
    assert st["airflow_active"] is True
    assert st["heat_active"] is True
    assert st["center_badge"] == "ทิศทางลมและความร้อน"

    # โฟกัสการ์ดจอ RTX 5090
    res = mgr.process_command("ดูการ์ดจอ")
    assert res["state"]["active_model"] == "gaming_pc"
    assert res["state"]["selected_component"] == "gpu_rtx5090"
    assert res["state"]["center_badge"] == "การ์ดจอ RTX 5090"
    assert "RTX 5090" in res["reply_th"]

    # โฟกัสชิ้นส่วนเฉพาะภาษาไทยโดยไม่ชนกับโหมดอื่น
    st = mgr.process_command("หม้อน้ำ")["state"]
    assert st["selected_component"] == "top_radiator"

    # เครื่องยนต์เจ็ท TF-02 และห้องเผาไหม้ 1,890°C
    st = mgr.process_command("เครื่องยนต์เจ็ท")["state"]
    assert st["active_model"] == "jet_engine"
    assert st["center_badge"] == "เครื่องยนต์เจ็ท TF-02"

    st = mgr.process_command("ปลอกหุ้มเครื่องยนต์")["state"]
    assert st["selected_component"] == "nacelle_casing"

    st = mgr.process_command("ท่อขับไอพ่น")["state"]
    assert st["selected_component"] == "exhaust_nozzle"

    res = mgr.process_command("ห้องเผาไหม้")
    assert res["state"]["active_model"] == "jet_engine"
    assert res["state"]["selected_component"] == "combustion_chamber"
    assert res["state"]["exploded"] is True
    assert res["state"]["cpu_temp_c"] == 1890
    assert "1,890" in res["reply_th"]

    # เตาปฏิกรณ์อาร์คธาตุใหม่ (Mark VI) และเตาปฏิกรณ์อาร์ครุ่นสร้างในถ้ำ (Mark I)
    st = mgr.process_command("เตาอาร์คธาตุใหม่")["state"]
    assert st["active_model"] == "mark6_reactor"
    assert st["center_badge"] == "เตาอาร์คธาตุใหม่ MK VI"

    st = mgr.process_command("โครงเหล็กคางหมู")["state"]
    assert st["selected_component"] == "trapezoid_bridges"

    st = mgr.process_command("เตาอาร์ครุ่นถ้ำ")["state"]
    assert st["active_model"] == "cave_reactor"
    assert st["center_badge"] == "เตาอาร์ครุ่นถ้ำ MK I"

    st = mgr.process_command("แกนพัลเลเดียม")["state"]
    assert st["selected_component"] == "palladium_core"

    # สลับโหมดเอ็กซเรย์และมือโฮโลแกรม
    mgr.process_command("ประกอบกลับ")
    st = mgr.process_command("เอ็กซเรย์")["state"]
    assert st["xray_active"] is True
    st = mgr.process_command("สลับมือโฮโลแกรม")["state"]
    assert st["gesture_active"] is False


def test_hologram_3d_flask_endpoints_and_thai_custom_builder():
    app = Flask(__name__)
    register_hologram_3d_routes(app)
    client = app.test_client()

    # สถานะเริ่มต้น
    resp = client.get("/api/hologram_3d/state")
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["active_model"] == "gaming_pc"
    assert data["center_badge"] == "สร้างในรูปแบบ 3 มิติ"
    assert len(data["model_spec"]["components"]) == 10
    assert len(data["build_steps"]) == 11

    # สั่งงานภาษาไทยผ่าน API
    resp = client.post("/api/hologram_3d/command", json={"command": "แยกชิ้นส่วน"})
    assert resp.status_code == 200
    assert resp.get_json()["state"]["exploded"] is True

    # สร้างโมเดล 3 มิติด้วยคำสั่งภาษาไทยผ่าน /command และ /build
    resp = client.post("/api/hologram_3d/command", json={"command": "สร้างโดรนสี่ใบพัดอัตโนมัติ"})
    assert resp.status_code == 200
    built = resp.get_json()["state"]
    assert built["active_model"].startswith("custom_")
    assert built["center_badge"] == "สร้างในรูปแบบ 3 มิติ"
    assert built["power_level"] == 35
    assert len(built["model_spec"]["components"]) == 7

    resp = client.post("/api/hologram_3d/build", json={"prompt": "แขนกลหุ่นยนต์"})
    assert resp.status_code == 200
    built_arm = resp.get_json()["state"]
    assert built_arm["active_model"].startswith("custom_")
    assert len(built_arm["model_spec"]["components"]) == 5

    # รีเซ็ตกลับ
    resp = client.post("/api/hologram_3d/reset")
    assert resp.status_code == 200
    assert resp.get_json()["state"]["exploded"] is False


def test_hologram_3d_web_assets_and_thai_ui_present():
    from pathlib import Path

    root = Path(r"C:\JARVIS")
    assert (root / "web" / "hologram_3d_studio.css").exists()
    js_src = (root / "web" / "hologram_3d_studio.js").read_text(encoding="utf-8")
    html = (root / "web" / "index.html").read_text(encoding="utf-8")
    assert "hologram_3d_studio.css" in html
    assert "hologram_3d_studio.js" in html
    assert "toggleHologram3DStudio()" in html
    assert "โฮโลแกรม 3 มิติ" in html
    assert "แยกชิ้นส่วน" in js_src
    assert "ดูทิศทางลม" in js_src
    assert "เต็มกำลัง 100%" in js_src
    assert "ประกอบกลับ" in js_src
    assert "ห้องเผาไหม้" in js_src
    assert len(MODELS_CATALOG["gaming_pc"]["components"]) == 10
    assert len(MODELS_CATALOG["jet_engine"]["components"]) == 8
