"""
tests/test_daily_reliability_smoke.py
─────────────────────────────────────────────────────
Fast, offline, zero-quota End-to-End Smoke Test Suite for J.A.R.V.I.S.
Run after every code change:
    pytest tests/test_daily_reliability_smoke.py -v
"""

import ast
import os
import py_compile
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)


def _load_function_from_jarvis(func_name: str, extra_ns: dict = None):
    jarvis_path = os.path.join(ROOT_DIR, "jarvis.py")
    with open(jarvis_path, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=jarvis_path)
    fn_node = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == func_name
    )
    ns = dict(extra_ns or {})
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), jarvis_path, "exec"), ns)
    return ns[func_name]


def test_core_files_compile():
    targets = [
        "jarvis.py",
        "jarvis_auto_ingest.py",
        os.path.join("jarvis_core", "reliability.py"),
        os.path.join("jarvis_core", "media_generator.py"),
        os.path.join("jarvis_core", "rag_ingest.py"),
        os.path.join("jarvis_core", "health_diagnostics.py"),
        os.path.join("jarvis_core", "memory_summarizer.py"),
        os.path.join("jarvis_core", "iot_bridge.py"),
        os.path.join("jarvis_core", "vision_hud.py"),
        os.path.join("jarvis_core", "research_wall.py"),
        os.path.join("jarvis_core", "lan_http_control.py"),
        os.path.join("jarvis_core", "deep_product_intel.py"),
        os.path.join("modules", "native_hud_windows.py"),
        os.path.join("jarvis_core", "tool_registry.py"),
        os.path.join("jarvis_core", "ai_router.py"),
        os.path.join("jarvis_core", "intent_router.py"),
        os.path.join("jarvis_core", "smarthome_telemetry.py"),
        os.path.join("jarvis_core", "cognitive", "knowledge_graph.py"),
        os.path.join("jarvis_core", "cognitive", "thought_engine.py"),
        os.path.join("jarvis_core", "desktop_copilot.py"),
        os.path.join("jarvis_core", "video_intel.py"),
        os.path.join("jarvis_core", "device_onboarding.py"),
        os.path.join("modules", "jarvis_slm_bridge.py"),
        os.path.join("modules", "jarvis_screen_takeover.py"),
        os.path.join("modules", "jarvis_screen_takeover_overlay.py"),
    ]
    for rel in targets:
        full = os.path.join(ROOT_DIR, rel)
        assert os.path.exists(full), f"Missing core file: {rel}"
        py_compile.compile(full, doraise=True)


def test_reliability_monitor_lifecycle():
    from jarvis_core import reliability

    reliability.reset_for_tests()
    assert reliability.get_overall_status() == "ok"

    reliability.record_provider_failure("groq", "429 Rate limit exceeded", latency_ms=120.5)
    assert reliability.get_overall_status() == "degraded"
    snap = reliability.get_health_snapshot()
    assert snap["groq"]["status"] == "degraded"
    assert snap["groq"]["consecutive_failures"] == 1

    reliability.record_provider_failure("groq", "503 Service unavailable")
    reliability.record_provider_failure("groq", "503 Service unavailable")
    assert reliability.get_health_snapshot()["groq"]["status"] == "down"

    reliability.record_fallback("groq", "gemini", reason="503 Service unavailable")
    events = reliability.get_recent_events(limit=5)
    assert len(events) == 1
    assert events[0]["from"] == "groq"
    assert events[0]["to"] == "gemini"

    report = reliability.format_thai_status_report()
    assert "DEGRADED" in report or "CRITICAL" in report
    assert "groq -> gemini" in report

    reliability.record_provider_ok("groq", latency_ms=85.0)
    assert reliability.get_health_snapshot()["groq"]["status"] == "ok"
    assert reliability.get_health_snapshot()["groq"]["active_fallback"] is None
    reliability.reset_for_tests()


def test_circuit_breaker_trips_and_recovers():
    from modules.jarvis_circuit_breaker import APICircuitBreaker, CircuitOpenException, CircuitState

    cb = APICircuitBreaker(failure_threshold=2, recovery_timeout=0)

    def _boom():
        raise RuntimeError("503 overloaded")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            cb.call(_boom)
    assert cb.state == CircuitState.OPEN

    cb.recovery_timeout = 60
    with pytest.raises(CircuitOpenException):
        cb.call(lambda: "should-not-run")

    cb.recovery_timeout = 0
    cb.last_failure_time = 0.0
    assert cb.call(lambda: "recovered") == "recovered"
    assert cb.state == CircuitState.CLOSED


def test_ai_router_silent_fallback_and_tracking():
    from jarvis_core import ai_router, reliability
    from modules.jarvis_circuit_breaker import groq_breaker

    reliability.reset_for_tests()
    groq_breaker.reset()

    with (
        patch.object(ai_router, "get_active_model", return_value="groq"),
        patch.object(ai_router, "call_groq_model", side_effect=RuntimeError("429 TPM limit")),
        patch.object(
            ai_router,
            "call_gemini_fallback",
            return_value={"content": "ตอบกลับจากตัวสำรองครับท่าน"},
        ),
        patch.dict(os.environ, {"JARVIS_SKIP_EAR_CLEANER": "1", "GROQ_API_KEY": "dummy"}),
    ):
        res = ai_router.call_nachapol_core(
            [{"role": "user", "content": "ทดสอบระบบสลับตัวสำรองครับ"}],
            model="groq",
        )

    assert "content" in res and "ตัวสำรอง" in res["content"]
    snap = reliability.get_health_snapshot()
    assert snap["groq"]["total_failures"] >= 1
    assert snap["gemini"]["total_ok"] >= 1
    events = reliability.get_recent_events(limit=5)
    assert any(e["from"] == "groq" and e["to"] == "gemini" for e in events)
    reliability.reset_for_tests()
    groq_breaker.reset()


def test_image_magic_bytes_validation():
    from jarvis_core.media_generator import is_valid_image_bytes

    assert not is_valid_image_bytes(b"")
    assert not is_valid_image_bytes(b"<html>503 Service Unavailable</html>" * 20)
    assert is_valid_image_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 512)  # JPEG
    assert is_valid_image_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 512)  # PNG
    assert is_valid_image_bytes(b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 512)  # WEBP


def test_image_generation_fallback_chain():
    from jarvis_core import media_generator, reliability

    reliability.reset_for_tests()
    fake_jpeg = b"\xff\xd8\xff\xe0" + b"\x01" * 512

    class _FakeResp:
        def __init__(self, body, ctype="image/jpeg"):
            self._body = body
            self.headers = {"Content-Type": ctype}

        def read(self):
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    call_log = []

    def _fake_urlopen(req, timeout=20):
        call_log.append(req.full_url)
        if "model=flux" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, None)
        return _FakeResp(fake_jpeg)

    with tempfile.TemporaryDirectory() as td:
        with (
            patch("urllib.request.urlopen", side_effect=_fake_urlopen),
            patch.dict(os.environ, {"GEMINI_API_KEY": ""}),
        ):
            out, meta = media_generator.generate_image_with_fallback(
                prompt="iron man reactor",
                base_dir=td,
                temp_images_dir=os.path.join(td, "temp_images"),
            )

    assert len(call_log) == 2
    assert meta is not None and meta["provider"] == "image_pollinations"
    assert "สลับใช้ตัวสำรอง image_pollinations อัตโนมัติ" in out
    snap = reliability.get_health_snapshot()
    assert snap["image_pollinations_flux"]["total_failures"] == 1
    assert snap["image_pollinations"]["total_ok"] == 1
    events = reliability.get_recent_events(limit=5)
    assert events and events[0]["from"] == "image_pollinations_flux" and events[0]["to"] == "image_pollinations"
    reliability.reset_for_tests()


def test_chroma_router_and_auto_ingest_watcher():
    import jarvis_auto_ingest
    from jarvis_core.rag_ingest import resolve_ingest_target

    cols = {
        "research_notes": "RES",
        "personal_memories": "PER",
        "jarvis_document_brain": "DOC",
    }
    assert resolve_ingest_target(r"C:\JARVIS\data\trending_news\latest_trends.md", ".md", "ingested_knowledge", cols)[1] == "research_notes"
    assert resolve_ingest_target(r"C:\JARVIS\notes\personal_diary.txt", ".txt", "ingested_knowledge", cols)[1] == "personal_memories"
    assert resolve_ingest_target(r"C:\JARVIS\docs\esp32_datasheet.pdf", ".pdf", "ingested_knowledge", cols)[1] == "jarvis_document_brain"

    seen = []
    with tempfile.TemporaryDirectory() as td:
        docs_dir = os.path.join(td, "docs")
        os.makedirs(docs_dir, exist_ok=True)
        with open(os.path.join(docs_dir, "spec.txt"), "w", encoding="utf-8") as f:
            f.write("ESP32 spec")
        jarvis_auto_ingest.run_ingestion(None, td, ingest_fn=lambda d: seen.append(d) or "ok", only_changed=False)
        assert len(seen) == 3
        seen.clear()
        jarvis_auto_ingest.run_ingestion(None, td, ingest_fn=lambda d: seen.append(d) or "ok", only_changed=True)
        assert seen == []
        with open(os.path.join(docs_dir, "ignore.tmp"), "w", encoding="utf-8") as f:
            f.write("tmp")
        jarvis_auto_ingest.run_ingestion(None, td, ingest_fn=lambda d: seen.append(d) or "ok", only_changed=True)
        assert seen == []


def test_knowledge_graph_filter_and_real_sqlite_integrity():
    from jarvis_core.cognitive.knowledge_graph import KnowledgeGraphEngine

    prev_singleton = KnowledgeGraphEngine._instance
    KnowledgeGraphEngine._instance = None
    try:
        with tempfile.TemporaryDirectory() as td:
            kg = KnowledgeGraphEngine(db_path=os.path.join(td, "kg.db"))
            kg.extract_and_store("ตอบเป็นภาษาไทยเท่านั้น")
            kg.extract_and_store("คุณคือใคร")
            kg.extract_and_store("[บริบทความจำ]\nข้อความล่าสุดของเจ้านาย: สวัสดีครับ")
            assert kg.conn.execute("SELECT COUNT(*) FROM triplets").fetchone()[0] == 0
            kg.extract_and_store("ESP32 เชื่อมต่อกับ BME280")
            assert kg.conn.execute("SELECT COUNT(*) FROM triplets").fetchone()[0] == 1
            kg.conn.close()
    finally:
        KnowledgeGraphEngine._instance = prev_singleton

    for rel in (
        os.path.join("data", "jarvis.db"),
        os.path.join("data", "jarvis_knowledge_graph.db"),
        os.path.join("data", "jarvis_checkpoints.sqlite"),
        os.path.join("data", "memory_core.db"),
    ):
        db_file = os.path.join(ROOT_DIR, rel)
        assert os.path.exists(db_file), f"Missing DB: {rel}"
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
        status = conn.execute("PRAGMA quick_check").fetchone()[0]
        conn.close()
        assert status == "ok", f"SQLite quick_check failed for {rel}: {status}"


def test_health_payload_contract():
    from jarvis_core.health_diagnostics import build_health_payload

    payload = build_health_payload(ROOT_DIR)
    for key in (
        "status",
        "uptime_sec",
        "active_model",
        "ram",
        "databases",
        "auto_ingest_alive",
        "providers",
        "recent_fallbacks",
    ):
        assert key in payload, f"Missing health key: {key}"
    assert payload["databases"]["jarvis_db"]["exists"] is True
    assert payload["databases"]["vector_db"]["exists"] is True


def test_memory_summarizer_compaction_and_idempotency():
    from datetime import datetime
    from jarvis_core import memory_summarizer

    with tempfile.TemporaryDirectory() as td:
        jdb = os.path.join(td, "jarvis.db")
        tdb = os.path.join(td, "tiered.db")
        mdir = os.path.join(td, "summaries")
        now = datetime(2026, 12, 29, 18, 0, 0)
        ts_str = now.strftime("%Y-%m-%d %H:%M:%S")

        conn = sqlite3.connect(jdb)
        conn.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, timestamp TEXT, content TEXT)")
        conn.execute("CREATE TABLE episodic_memory (id INTEGER PRIMARY KEY, timestamp TEXT, user_text TEXT)")
        conn.execute("CREATE TABLE mobile_chat_messages (id INTEGER PRIMARY KEY, created_at REAL, role TEXT, content TEXT)")
        conn.execute("CREATE TABLE knowledge_graph (id INTEGER PRIMARY KEY, created_at REAL, entity_a TEXT, relation TEXT, entity_b TEXT)")
        conn.execute("INSERT INTO memories (timestamp, content) VALUES (?, ?)", (ts_str, "ESP32 ใช้ไฟ 3.3V เท่านั้น"))
        conn.execute("INSERT INTO episodic_memory (timestamp, user_text) VALUES (?, ?)", (ts_str, "โหมดสนทนาธรรมชาติ: ตอบเป็นภาษาไทยเท่านั้น\nข้อความล่าสุดของเจ้านาย: ทดสอบวงจร BME280"))
        conn.execute("INSERT INTO mobile_chat_messages (created_at, role, content) VALUES (?, 'user', ?)", (now.timestamp(), "ขอสรุป pinout ESP32"))
        conn.execute("INSERT INTO mobile_chat_messages (created_at, role, content) VALUES (?, 'assistant', 'llvm gibberish noise')", (now.timestamp(),))
        conn.execute("INSERT INTO knowledge_graph (created_at, entity_a, relation, entity_b) VALUES (?, 'ESP32', 'USES', 'BME280')", (now.timestamp(),))
        conn.commit()
        conn.close()

        daily1 = memory_summarizer.generate_summary(jdb, tdb, period="daily", now=now, mirror_dir=mdir)
        daily2 = memory_summarizer.generate_summary(jdb, tdb, period="daily", now=now, mirror_dir=mdir)
        weekly = memory_summarizer.generate_summary(jdb, tdb, period="weekly", now=now, mirror_dir=mdir)

        assert daily1["content_hash"] == daily2["content_hash"]
        assert "โหมดสนทนาธรรมชาติ" not in daily1["content"]
        assert "llvm gibberish" not in daily1["content"]
        assert "ESP32 ใช้ไฟ 3.3V เท่านั้น" in daily1["content"]
        assert "ทดสอบวงจร BME280" in daily1["content"]
        assert weekly["tier"] == "weekly_summary"

        summaries = memory_summarizer.get_latest_summaries(tdb, limit=10)
        assert len(summaries) == 2  # idempotent: 1 daily + 1 weekly
        ctx = memory_summarizer.get_compact_summary_context(tdb, max_chars=500)
        assert ctx.startswith("[CROSS-TIME MEMORY SUMMARY]:")
        assert os.path.exists(os.path.join(mdir, "latest_daily_summary.md"))
        assert os.path.exists(os.path.join(mdir, "latest_weekly_summary.md"))

        assert memory_summarizer.is_garbled_llm_output("llvm describesutzer keyst.sn mappings()/ GKitra") is True
        assert memory_summarizer.is_garbled_llm_output("FileNotFoundExceptionWritableDatabaseCodigodden Spiel") is True
        assert memory_summarizer.is_garbled_llm_output("รับทราบครับเจ้านาย ESP32 พร้อมใช้งาน") is False
        assert memory_summarizer.is_garbled_llm_output(
            "วิธีดึงข้อมูลระบบ $([System.Environment]::OSVersion.VersionString) ครับท่าน"
        ) is False


def test_iot_bridge_telemetry_alerts_commands_and_auth():
    from jarvis_core import iot_bridge

    iot_bridge.reset_for_tests()
    with tempfile.TemporaryDirectory() as td:
        mdb = os.path.join(td, "memory_core.db")

        # Token enforcement
        with patch.dict(os.environ, {"JARVIS_IOT_TOKEN": "s3cr3t-lab"}):
            assert iot_bridge.verify_iot_token("s3cr3t-lab") is True
            assert iot_bridge.verify_iot_token("wrong") is False
            assert iot_bridge.verify_iot_token(None) is False

        # Reject invalid command
        ok, bad = iot_bridge.enqueue_command("esp32_desk_01", "rm_rf_root")
        assert ok is False and "not allowed" in bad["error"]

        # Enqueue valid command before ESP32 polls
        ok, queued = iot_bridge.enqueue_command("esp32_desk_01", "relay_on", now=1000.0)
        assert ok is True and queued["queue_depth"] == 1

        # ESP32 posts high-temp + low-voltage reading and receives command
        resp = iot_bridge.record_sensor_reading(
            "esp32_desk_01",
            {
                "temperature_c": 39.2,
                "humidity_pct": 60.0,
                "voltage_v": 2.85,
                "relay_on": False,
                "room": "lab_desk",
            },
            db_path=mdb,
            now=1005.0,
        )
        assert resp["status"] == "ok"
        assert len(resp["commands"]) == 1 and resp["commands"][0]["action"] == "relay_on"
        alert_codes = {a["code"] for a in resp["alerts"]}
        assert "HIGH_TEMP" in alert_codes and "LOW_VOLTAGE" in alert_codes

        snap_online = iot_bridge.get_devices_snapshot(now=1020.0)
        assert snap_online["online"] == 1 and snap_online["devices"][0]["state"] == "online"
        snap_offline = iot_bridge.get_devices_snapshot(now=1400.0)
        assert snap_offline["online"] == 0 and snap_offline["devices"][0]["state"] == "offline"
        assert "esp32_desk_01" in iot_bridge.format_thai_iot_summary(now=1020.0)

        conn = sqlite3.connect(mdb)
        cnt = conn.execute("SELECT COUNT(*) FROM iot_telemetry").fetchone()[0]
        conn.close()
        assert cnt == 1
    iot_bridge.reset_for_tests()


def test_vision_hud_rose_sequence_and_command_parser():
    from jarvis_core import vision_hud

    vision_hud.reset_for_tests()
    assert vision_hud.parse_vision_command("เปิดกล้อง")["action"] == "open_camera"
    assert vision_hud.parse_vision_command("highlight the pumpkin")["targets"] == ["pumpkin"]
    p_add = vision_hud.parse_vision_command("what about the mouse as well")
    assert p_add["action"] == "add" and "mouse" in p_add["targets"]
    p_keep = vision_hud.parse_vision_command("ล้างทั้งหมดเหลือแค่ฟักทอง")
    assert p_keep["action"] == "keep_only" and "ฟักทอง" in p_keep["targets"]

    fake_boxes = {
        "pumpkin": [500, 420, 720, 580],
        "keyboard": [300, 250, 490, 620],
        "coffee cup": [290, 660, 480, 790],
        "mouse": [520, 120, 680, 230],
    }

    def _mock_detector(_b64, targets):
        out = []
        for t in targets:
            box = fake_boxes.get(t.lower(), [100, 100, 200, 200])
            out.append({"label": t, "box_norm": box, "confidence": 0.96})
        return out

    st = vision_hud.apply_vision_command("open_camera")
    assert st["camera_open"] is True

    st = vision_hud.apply_vision_command("highlight", ["pumpkin"], image_base64="ZmFrZQ==", detector_fn=_mock_detector)
    assert st["count"] == 1

    st = vision_hud.apply_vision_command("highlight", ["keyboard", "coffee cup", "pumpkin"], image_base64="ZmFrZQ==", detector_fn=_mock_detector)
    assert st["count"] == 3

    st = vision_hud.apply_vision_command("add", ["mouse"], image_base64="ZmFrZQ==", detector_fn=_mock_detector)
    assert st["count"] == 4

    st = vision_hud.apply_vision_command("keep_only", ["pumpkin"])
    assert st["count"] == 1 and st["boxes"][0]["label"] == "pumpkin"

    st = vision_hud.apply_vision_command("clear")
    assert st["count"] == 0
    vision_hud.reset_for_tests()


def test_research_wall_pulls_real_local_library_cards():
    from jarvis_core import research_wall

    research_wall.reset_for_tests()
    st = research_wall.pull_research_wall("ESP32", ROOT_DIR)
    assert st["visible"] is True
    assert st["count"] >= 1
    assert any("esp32" in (c["title"] + c["body"]).lower() for c in st["cards"])
    assert len(st["activity_log"]) >= 1

    # Verify exact filename / reference doc ranks above unrelated alphabetical docs
    st_rank = research_wall.pull_research_wall("ESP32 DevKit V1", ROOT_DIR)
    doc_titles = [c["title"] for c in st_rank["cards"] if c.get("kind") == "doc"]
    assert doc_titles, "Expected doc cards for ESP32 DevKit V1"
    assert doc_titles[0] == "esp32_arduino_reference.md", f"Expected esp32_arduino_reference.md first, got {doc_titles}"
    doc_scores = [c["score"] for c in st_rank["cards"] if c.get("kind") == "doc"]
    assert doc_scores == sorted(doc_scores, reverse=True)

    # Synthetic tie-break test: filename + heading match beats single body mention even if alphabetically later
    with tempfile.TemporaryDirectory() as td:
        docs_dir = os.path.join(td, "docs")
        os.makedirs(docs_dir, exist_ok=True)
        with open(os.path.join(docs_dir, "A_AUDIT_LOG.md"), "w", encoding="utf-8") as f:
            f.write("# Audit\nChecked bme280 sensor once.\n")
        with open(os.path.join(docs_dir, "z_bme280_wiring_guide.md"), "w", encoding="utf-8") as f:
            f.write("# BME280 Wiring Guide\nConnect VCC to 3.3V and SDA/SCL for bme280.\n")
        syn_docs = research_wall._search_docs(td, ["bme280", "wiring"], max_cards=4)
        assert syn_docs[0]["title"] == "z_bme280_wiring_guide.md"
        assert syn_docs[0]["score"] > syn_docs[1]["score"]

    cleared = research_wall.clear_research_wall()
    assert cleared["visible"] is False and cleared["count"] == 0
    assert not os.path.exists(os.path.join(ROOT_DIR, "templates", "live_hud.html"))
    assert os.path.exists(os.path.join(ROOT_DIR, "modules", "native_hud_windows.py"))
    research_wall.reset_for_tests()


def test_desktop_card_scatter_random_non_repeating_and_close_signal():
    from modules.native_hud_windows import (
        _close_signal_path,
        compute_desktop_card_positions,
        signal_close_desktop_cards,
    )

    with tempfile.TemporaryDirectory() as td:
        p1 = compute_desktop_card_positions(1920, 1080, 6, base_dir=td)
        p2 = compute_desktop_card_positions(1920, 1080, 6, base_dir=td)
        assert len(p1) == 6 and len(p2) == 6
        assert p1 != p2, "Consecutive scatter launches must never repeat the same layout"

        # Verify cards are genuinely scattered across the screen width (not locked to 2 fixed X columns)
        unique_xs = {x for x, _ in p1}
        assert len(unique_xs) >= 3, f"Expected full-screen scatter, got X={unique_xs}"

        assert signal_close_desktop_cards(base_dir=td) is True
        assert os.path.exists(_close_signal_path(td))


def test_lan_http_control_ssrf_guard_and_hello_world():
    from jarvis_core import lan_http_control, reliability

    reliability.reset_for_tests()
    # Must block public internet, cloud metadata, loopback, and non-http schemes
    for blocked in (
        "https://google.com",
        "http://169.254.169.254/latest/meta-data/",
        "http://127.0.0.1:5050/api/status",
        "file:///C:/JARVIS/.env",
        "http://8.8.8.8/",
    ):
        ok, _ = lan_http_control.validate_lan_url(blocked)
        assert ok is False, f"SSRF guard failed to block {blocked}"

    for allowed in ("http://192.168.1.153/api/display", "http://10.0.0.42/api", "http://172.16.5.10/status"):
        ok, _ = lan_http_control.validate_lan_url(allowed)
        assert ok is True, f"Should allow LAN URL {allowed}"

    class _FakeResp:
        status = 200

        def read(self, _n=-1):
            return b'{"result":"ok"}'

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    with patch("urllib.request.urlopen", return_value=_FakeResp()):
        res = lan_http_control.send_lan_http_request(
            url="http://192.168.1.153/api/display",
            method="POST",
            payload={"text": "Hello, World!"},
        )
    assert res["status"] == "ok" and res["http_status"] == 200
    assert reliability.get_health_snapshot()["lan_http_control"]["total_ok"] == 1
    reliability.reset_for_tests()


def test_deep_product_intel_camera_and_all_platforms():
    from jarvis_core import deep_product_intel

    def _mock_identify(_b64):
        return {
            "name": "Zippo Classic Chrome Lighter",
            "brand": "Zippo",
            "category": "Everyday Carry",
            "search_query": "Zippo Classic Chrome Lighter",
            "summary_th": "ไฟแช็กโลหะ Zippo รุ่นคลาสสิกสีโครเมียม",
        }

    def _mock_search(q, max_results=4):
        assert " OR " not in q, f"Unparenthesized OR query risks irrelevant hits: {q}"
        if "site:youtube.com" in q:
            return [
                {"title": "Good YT review", "href": "https://www.youtube.com/watch?v=abc123", "body": "Solid build"},
                {"title": "Leak Pantip spam", "href": "https://pantip.com/topic/999", "body": "Should be filtered out"},
            ]
        return [
            {
                "title": f"Review hit for {q[:28]}",
                "href": "https://example.com/review",
                "body": "รีวิวใช้งานดีมาก ราคา ฿890 - ฿1,200 ของแท้รับประกันตลอดชีพ",
            }
        ]

    def _mock_img_search(q, max_results=4):
        return [{"title": f"{q} photo", "image": "https://example.com/img.jpg", "url": "https://example.com"}]

    with tempfile.TemporaryDirectory() as td:
        cache_file = os.path.join(td, "intel.json")
        res = deep_product_intel.gather_deep_product_cards(
            image_base64="ZmFrZV9jYW1lcmFfZnJhbWU=",
            base_dir=ROOT_DIR,
            search_fn=_mock_search,
            image_search_fn=_mock_img_search,
            identify_fn=_mock_identify,
            use_llm_synthesis=False,
            cache_path=cache_file,
        )
        assert res["status"] == "ok"
        assert res["query"] == "Zippo Classic Chrome Lighter"
        kinds = {c["kind"] for c in res["cards"]}
        for expected in ("overview", "price", "google", "youtube", "tiktok", "facebook", "instagram", "x", "reddit", "images"):
            assert expected in kinds, f"Missing platform card: {expected}"
        price_card = next(c for c in res["cards"] if c["kind"] == "price")
        assert "฿" in price_card["body"]
        yt_card = next(c for c in res["cards"] if c["kind"] == "youtube")
        assert "Leak Pantip spam" not in yt_card["body"]
        assert "Good YT review" in yt_card["body"]
        assert all(c.get("links") for c in res["cards"] if c["kind"] != "doc")

        cached = deep_product_intel.load_last_intel_cache(cache_file)
        assert cached is not None and cached["count"] == res["count"]
        assert all("image_base64" not in c for c in cached["cards"])

        # Text-only mode (image_base64=None) must never crash
        res_txt = deep_product_intel.gather_deep_product_cards(
            query="ESP32 DevKit V1",
            image_base64=None,
            base_dir=ROOT_DIR,
            search_fn=_mock_search,
            image_search_fn=_mock_img_search,
            use_llm_synthesis=False,
            cache_path=None,
        )
        assert res_txt["status"] == "ok" and res_txt["count"] >= 10


def test_phase2_extracted_modules_and_router_wiring():
    from jarvis_core import intent_router, smarthome_telemetry
    from jarvis_core.cognitive.thought_engine import AutonomousThoughtEngine
    from jarvis_core.tool_registry import TOOLS_DEFINITION

    def _names(q: str) -> set:
        return {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools(q, TOOLS_DEFINITION)}

    assert "pull_research_wall" in _names("กางข้อมูล ESP32 บนจอ")
    assert "deep_product_research" in _names("ช่วยหารีวิวสินค้าชิ้นนี้ให้หน่อย")
    assert "close_research_wall" in _names("ปิดการ์ดทั้งหมด")
    assert "vision_hud_command" in _names("ไฮไลท์คีย์บอร์ดในกล้อง")
    assert "check_scam_phone_number" in _names("ใครโทรมา 081-234-5678")

    # System 1 vs System 2 deterministic routing
    assert intent_router.analyze_system_1_routing("สวัสดีครับ") is True
    assert intent_router.analyze_system_1_routing("กางข้อมูล ESP32") is False
    assert intent_router.analyze_system_1_routing("ปิดการ์ด") is False
    assert intent_router.analyze_system_1_routing("081-234-5678") is False

    # Lazy WMI guarantee on AutonomousThoughtEngine boot
    eng = AutonomousThoughtEngine()
    assert eng._wmi_probed is False and eng.wmi_client is None
    eng.process_stimulus("ระบบมี bug พัง")
    assert eng.get_neuro_levels()["cortisol"] > 0.5
    eng.process_success()
    assert "[SYNTHETIC NEUROTRANSMITTERS MATRIX]" in eng.get_neuro_prompt()

    # RAM saturation forecast math
    smarthome_telemetry.RAM_HISTORY_BUFFER.clear()
    smarthome_telemetry.RAM_HISTORY_BUFFER.extend([60.0, 62.0, 64.0, 66.0, 68.0])
    pred, risky = smarthome_telemetry.predict_ram_saturation(forecast_minutes=15)
    assert pred > 95.0 and risky is True
    smarthome_telemetry.RAM_HISTORY_BUFFER.clear()


def test_jarviscore_ollama_bridge_and_router_loopback():
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from jarvis_core import ai_router
    from modules.jarvis_slm_bridge import JarvisCoreBridge, validate_loopback_ollama_url

    # Zero-Cloud loopback guardrail
    assert validate_loopback_ollama_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    for bad in ("https://api.openai.com/v1", "http://192.168.1.99:11434", "ftp://localhost:11434"):
        with pytest.raises(ValueError, match="Zero-Cloud Guardrail"):
            validate_loopback_ollama_url(bad)

    captured_models = []

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def _send(self, code, payload):
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/api/tags":
                self._send(200, {
                    "models": [
                        {"name": "qwen3-coder:30b", "size": 18 * 1024 * 1024 * 1024},
                        {"name": "qwen2.5:3b", "size": 1900 * 1024 * 1024},
                    ]
                })
            else:
                self._send(404, {})

        def do_POST(self):
            ln = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(ln).decode("utf-8")) if ln else {}
            if self.path == "/api/chat":
                captured_models.append(body.get("model"))
                self._send(200, {
                    "model": body.get("model"),
                    "message": {"role": "assistant", "content": "พร้อมปฏิบัติการจาก Local Ollama ครับท่าน"},
                    "done": True,
                })
            elif self.path == "/api/generate":
                self._send(200, {"model": body.get("model"), "response": "", "done": True})
            else:
                self._send(404, {})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        local_url = f"http://127.0.0.1:{port}"
        with patch.dict(os.environ, {
            "JARVISCORE_BACKEND": "ollama",
            "JARVISCORE_OLLAMA_URL": local_url,
            "JARVIS_OLLAMA_URL": local_url,
            "JARVISCORE_OLLAMA_MODEL": "qwen2.5:3b",
            "OLLAMA_MODEL": "qwen2.5:3b",
        }):
            br = JarvisCoreBridge()
            # Must never auto-pick 30B when compact model is available
            assert br.select_ollama_model([
                {"name": "qwen3-coder:30b", "size_mb": 18000.0},
                {"name": "qwen2.5-coder:1.5b", "size_mb": 940.0},
            ], requested="missing:tag") == "qwen2.5-coder:1.5b"

            assert br.initialize() is True
            assert br.mode == "ollama"
            assert br._ollama_model == "qwen2.5:3b"
            res = br.generate_persona_response("jocasta", "รายงานสถานะความปลอดภัย")
            assert res["ok"] is True
            assert res["engine"] == "jarviscore_ollama"
            assert "Local Ollama" in res["content"]
            br.shutdown()

            # Direct ai_router.call_ollama_fallback also routes via loopback /api/chat
            fb = ai_router.call_ollama_fallback([{"role": "user", "content": "สวัสดี"}])
            assert "Local Ollama" in fb["content"]
            assert all(m == "qwen2.5:3b" for m in captured_models)
    finally:
        srv.shutdown()
        srv.server_close()


def test_skydive_hybrid_desktop_copilot_and_diff_watcher():
    from PIL import Image, ImageDraw
    from jarvis_core import desktop_copilot, intent_router
    from jarvis_core.tool_registry import TOOLS_DEFINITION

    # 1. Dual-mode safety & UX policy
    assert desktop_copilot.decide_action_mode("เปิดปุ่ม Settings")[0] == "takeover"
    assert desktop_copilot.decide_action_mode("ปุ่ม Settings อยู่ตรงไหน")[0] == "show_me"
    assert desktop_copilot.decide_action_mode("ลบไฟล์ทั้งหมดถาวร", requested_mode="takeover")[0] == "show_me"
    assert desktop_copilot.decide_action_mode("Click OK", active_window_title="User Account Control")[0] == "show_me"
    assert desktop_copilot.decide_action_mode("กดปุ่ม Submit", confidence=0.40)[0] == "show_me"

    # 2. Hybrid execution: takeover -> fallback to show_me on click failure -> risky never clicks
    clicks, shown, ptrs = [], [], []

    def _vision(_b64, q):
        return [{"label": q, "note": "กดตรงนี้ครับ", "box_norm": [200, 300, 300, 500], "shape": "circle", "confidence": 0.92}]

    res_ok = desktop_copilot.run_hybrid_desktop_copilot(
        "ปุ่ม Settings",
        image_base64="ZmFrZQ==",
        vision_fn=_vision,
        click_fn=lambda x, y: clicks.append((x, y)) or True,
        annotate_fn=lambda items, b: shown.append((items, b)) or True,
        pointer_fn=lambda x, y, l: ptrs.append((x, y, l)) or True,
    )
    assert res_ok["mode_used"] == "takeover" and len(clicks) == 1 and len(ptrs) == 1

    # Click fails -> degrades seamlessly to Show-Me circle overlay
    res_fb = desktop_copilot.run_hybrid_desktop_copilot(
        "ปุ่ม Settings",
        image_base64="ZmFrZQ==",
        vision_fn=_vision,
        click_fn=lambda _x, _y: False,
        annotate_fn=lambda items, b: shown.append((items, b)) or True,
        pointer_fn=lambda x, y, l: ptrs.append((x, y, l)) or True,
    )
    assert res_fb["mode_used"] == "show_me" and res_fb["overlay_shown"] is True

    # Risky delete command -> NEVER clicks even with takeover requested
    clicks.clear()
    res_risk = desktop_copilot.run_hybrid_desktop_copilot(
        "ลบไฟล์ถาวร",
        mode="takeover",
        image_base64="ZmFrZQ==",
        vision_fn=_vision,
        click_fn=lambda x, y: clicks.append((x, y)) or True,
        annotate_fn=lambda items, b: shown.append((items, b)) or True,
        pointer_fn=lambda x, y, l: ptrs.append((x, y, l)) or True,
    )
    assert res_risk["mode_used"] == "show_me" and clicks == []

    # 3. Lightweight Frame-Diff Watcher
    watcher = desktop_copilot.DesktopFrameDiffWatcher(threshold=0.02)
    img1 = Image.new("RGB", (320, 180), (10, 10, 10))
    img2 = Image.new("RGB", (320, 180), (10, 10, 10))
    img3 = Image.new("RGB", (320, 180), (10, 10, 10))
    ImageDraw.Draw(img3).rectangle([200, 100, 300, 170], fill=(240, 240, 240))
    assert watcher.check_changed(img1)["changed"] is True  # initial baseline
    assert watcher.check_changed(img2)["changed"] is False
    d3 = watcher.check_changed(img3)
    assert d3["changed"] is True and d3["dirty_bbox_norm"] is not None

    # 4. Double-Esc & mouse override + steering queue
    ov = desktop_copilot.OverrideMonitor(double_esc_window=0.45, mouse_jitter_px=50)
    assert ov.check_double_esc(True, now=1.0) is False
    ov.check_double_esc(False, now=1.1)
    assert ov.check_double_esc(True, now=1.3) is True
    ov.note_agent_cursor(500, 500)
    assert ov.check_user_mouse_override((510, 515)) is False
    assert ov.check_user_mouse_override((620, 500)) is True

    desktop_copilot.clear_override()
    desktop_copilot.steer_copilot("หยุดก่อน")
    assert desktop_copilot.is_override_triggered() is True
    assert "หยุดก่อน" in desktop_copilot.consume_steering()
    desktop_copilot.clear_override()

    # 5. Intent Router wiring
    routed = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("ปุ่มตั้งค่าอยู่ตรงไหน", TOOLS_DEFINITION)}
    assert "desktop_copilot" in routed
    assert intent_router.analyze_system_1_routing("ปุ่มตั้งค่าอยู่ตรงไหน") is False


def test_native_video_intel_files_api_and_live_stream_contract():
    from types import SimpleNamespace
    from jarvis_core import intent_router, video_intel
    from jarvis_core.tool_registry import TOOLS_DEFINITION

    calls = {"upload": [], "get": 0, "delete": [], "gen": []}

    class _FakeFiles:
        def upload(self, file):
            calls["upload"].append(file)
            return SimpleNamespace(name="files/vid_123", state=SimpleNamespace(name="PROCESSING"))

        def get(self, name):
            calls["get"] += 1
            return SimpleNamespace(name=name, state=SimpleNamespace(name="ACTIVE"))

        def delete(self, name):
            calls["delete"].append(name)

    class _FakeModels:
        def generate_content(self, model, contents):
            calls["gen"].append((model, contents))
            return SimpleNamespace(text="สรุปคลิป: พบการใช้งานบอร์ด ESP32 ครับท่าน")

    fake_client = SimpleNamespace(files=_FakeFiles(), models=_FakeModels())

    with tempfile.TemporaryDirectory() as td:
        mp4 = os.path.join(td, "sample.mp4")
        with open(mp4, "wb") as f:
            f.write(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 128)

        res = video_intel.analyze_video_file(
            mp4,
            "ในคลิปมีอะไร",
            poll_interval_sec=0.01,
            client=fake_client,
        )
        assert res["status"] == "ok"
        assert res["mode"] == "native_files_api"
        assert res["deleted_remote"] is True
        assert "ESP32" in res["answer"]
        assert calls["upload"] == [mp4]
        assert calls["get"] == 1
        assert calls["delete"] == ["files/vid_123"]

        # Unsupported extension guard
        bad_ext = os.path.join(td, "notes.txt")
        with open(bad_ext, "w", encoding="utf-8") as f:
            f.write("not a video")
        with pytest.raises(ValueError, match="ไม่รองรับนามสกุล"):
            video_intel.analyze_video_file(bad_ext, client=fake_client)

    # Realtime Gemini Live video chunk schema (realtimeInput.video — mediaChunks is deprecated)
    chunk = video_intel.build_realtime_video_chunk("data:image/jpeg;base64,QUJD")
    vid = chunk["realtimeInput"]["video"]
    assert vid["mimeType"] == "image/jpeg" and vid["data"] == "QUJD"

    # Session clamps FPS safely & defaults to tuned model/voice/temp
    sess = video_intel.LiveVideoStreamSession(source="screen", fps=99.0)
    assert sess.fps == 2.0
    st = sess.get_status()
    assert st["running"] is False and st["source"] == "screen"
    assert "live" in st["model"].lower()

    # Router wiring
    r_vid = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("วิเคราะห์วิดีโอนี้ให้หน่อย", TOOLS_DEFINITION)}
    r_live = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("สตรีมจอสดให้หน่อย", TOOLS_DEFINITION)}
    assert "analyze_video_file" in r_vid
    assert "live_video_stream" in r_live
    assert intent_router.analyze_system_1_routing("วิเคราะห์วิดีโอนี้ให้หน่อย") is False
    assert intent_router.analyze_system_1_routing("สตรีมจอสดให้หน่อย") is False

    # Skydive mode unified routing & PCM player mute/flush contract
    r_sky = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("เปิดโหมด Skydive", TOOLS_DEFINITION)}
    assert "skydive_mode" in r_sky
    assert intent_router.analyze_system_1_routing("เปิดโหมด Skydive") is False
    assert intent_router.analyze_system_1_routing("ปิดโหมด Skydive") is False
    player = video_intel._LivePCMAudioPlayer()
    player.enqueue(b"\x00\x00" * 100)
    player.set_muted(True)
    assert player.is_muted() is True
    assert player._queue.empty() is True


def test_universal_device_onboarding_all_protocols_and_tool_gen():
    import importlib.util
    from jarvis_core import device_onboarding, intent_router, iot_bridge
    from jarvis_core.tool_registry import TOOLS_DEFINITION

    iot_bridge.reset_for_tests()
    with tempfile.TemporaryDirectory() as td:
        # Prepare a minimal jarvis.db to verify memory + knowledge_graph auto-logging
        db_dir = os.path.join(td, "data")
        os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(os.path.join(db_dir, "jarvis.db"))
        conn.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, action TEXT, content TEXT, tag TEXT)")
        conn.execute(
            "CREATE TABLE knowledge_graph ("
            "id INTEGER PRIMARY KEY, entity_a TEXT NOT NULL, relation TEXT NOT NULL, entity_b TEXT NOT NULL, "
            "valid_from REAL NOT NULL, valid_until REAL, confidence REAL DEFAULT 1.0, source TEXT, created_at REAL NOT NULL)"
        )
        conn.commit()
        conn.close()

        # 1. SSRF Guard blocks public IP & cloud metadata on onboarding
        for bad_ep in ("http://8.8.8.8/api", "http://169.254.169.254/latest/meta-data/"):
            with pytest.raises(PermissionError):
                device_onboarding.register_new_device(
                    "evil_box", "Evil Box", protocol="lan_http", endpoint=bad_ep, base_dir=td
                )

        # 2. Onboard DIY AR Glasses (LAN HTTP)
        reloaded = []
        res_ar = device_onboarding.register_new_device(
            device_id="AR Glasses 01",
            name="แว่น AR ซาเนียร์",
            device_type="ar_glasses",
            protocol="lan_http",
            endpoint="http://192.168.1.180",
            capabilities=["display", "camera", "battery"],
            description="DIY ESP32-S3 AR Glasses",
            base_dir=td,
            hot_reload_fn=lambda: reloaded.append(True),
        )
        assert res_ar["status"] == "ok"
        assert res_ar["db_recorded"] is True
        assert res_ar["hot_reloaded"] is True
        assert res_ar["warnings"] == []
        assert res_ar["device"]["device_id"] == "ar_glasses_01"
        assert os.path.exists(res_ar["manifest_path"])
        assert os.path.exists(res_ar["doc_path"])
        assert os.path.exists(res_ar["tool_path"])
        assert reloaded == [True]

        # Generated dynamic tool must import cleanly and expose TOOL_SCHEMA + execute()
        spec = importlib.util.spec_from_file_location("device_ar_glasses_01", res_ar["tool_path"])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        assert mod.TOOL_SCHEMA["function"]["name"] == "device_ar_glasses_01"
        assert callable(mod.execute)

        # Execute LAN HTTP action via universal dispatcher
        sent = []
        act_res = device_onboarding.execute_device_action(
            "ar_glasses_01",
            "display",
            payload={"text": "HUD Online"},
            base_dir=td,
            lan_sender_fn=lambda **kw: sent.append(kw) or {"status": "ok"},
        )
        assert act_res["status"] == "ok"
        assert sent[0]["url"] == "http://192.168.1.180/api/display"

        # 3. Onboard ESP32 (IoT Bridge) & 3D Printer (Serial)
        device_onboarding.register_new_device(
            "esp32_desk", "ESP32 โต๊ะทำงาน", "microcontroller", "iot_bridge",
            endpoint="esp32_desk_01", capabilities=["relay_on", "relay_off"], base_dir=td
        )
        iot_res = device_onboarding.execute_device_action("esp32_desk", "relay_on", base_dir=td)
        assert iot_res["status"] == "ok"

        device_onboarding.register_new_device(
            "ender3", "3D Printer", "printer", "serial",
            endpoint="COM4", capabilities=["status"], base_dir=td
        )
        assert len(device_onboarding.list_registered_devices(base_dir=td)) == 3

        # Verify invalid serial port is rejected
        with pytest.raises(PermissionError):
            device_onboarding.register_new_device(
                "bad_ser", "Bad Serial", protocol="serial", endpoint="; rm -rf /", base_dir=td
            )

        # Verify Memory + Knowledge Graph entries created
        conn = sqlite3.connect(os.path.join(db_dir, "jarvis.db"))
        assert conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 3
        assert conn.execute("SELECT COUNT(*) FROM knowledge_graph").fetchone()[0] == 3
        conn.close()

        # Verify clean unregister
        unreg = device_onboarding.unregister_device("ar_glasses_01", base_dir=td)
        assert unreg["status"] == "ok" and len(unreg["removed"]) == 3
        assert device_onboarding.get_device("ar_glasses_01", base_dir=td) is None

    # 4. Intent router wiring
    r_add = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("เพิ่มอุปกรณ์แว่น AR ตัวใหม่", TOOLS_DEFINITION)}
    r_list = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("ขอดูรายการอุปกรณ์ทั้งหมด", TOOLS_DEFINITION)}
    assert "register_new_device" in r_add
    assert "list_devices" in r_list
    assert intent_router.analyze_system_1_routing("เพิ่มอุปกรณ์แว่น AR ตัวใหม่") is False
    assert intent_router.analyze_system_1_routing("รายการอุปกรณ์") is False
    iot_bridge.reset_for_tests()


def test_device_onboarding_failure_loudness_and_subprocess_iot(caplog):
    import json as _json
    import subprocess
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from unittest.mock import patch
    from jarvis_core import device_onboarding

    with tempfile.TemporaryDirectory() as td:
        # 1. Broken DB schema MUST log a warning and return db_recorded=False (never fail silently!)
        db_dir = os.path.join(td, "data")
        os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(os.path.join(db_dir, "jarvis.db"))
        conn.execute("CREATE TABLE memories (id INTEGER PRIMARY KEY, action TEXT, content TEXT, tag TEXT)")
        # Deliberately omit valid_from / created_at to simulate schema drift
        conn.execute("CREATE TABLE knowledge_graph (id INTEGER PRIMARY KEY, entity_a TEXT, relation TEXT, entity_b TEXT)")
        conn.commit()
        conn.close()

        with caplog.at_level("WARNING", logger="JARVIS.DeviceOnboarding"):
            res = device_onboarding.register_new_device(
                "drift_dev", "Drift Test", protocol="generic", base_dir=td
            )
        assert res["status"] == "ok"
        assert res["db_recorded"] is False
        assert "valid_from" in res["db_error"]
        assert "คำเตือน" in res["message"]
        assert any("DB record FAILED" in r.message for r in caplog.records)

        # 2. Invalid action returns clean error dict (never unhandled ValueError)
        bad_act = device_onboarding.execute_device_action("drift_dev", "!!!", base_dir=td)
        assert bad_act["status"] == "error"

        # 3. JSON string payload is parsed cleanly (matches smaller LLM outputs)
        reg_str = device_onboarding.register_new_device(
            "str_payload_dev", "String Payload Dev", protocol="generic", base_dir=td
        )
        assert reg_str["status"] == "ok"
        sp_res = device_onboarding.execute_device_action(
            "str_payload_dev", "status", payload='{"brightness": 75}', base_dir=td
        )
        assert sp_res["payload"] == {"brightness": 75}

        # 4. Corrupt manifest logs warning and does not crash list_registered_devices
        bad_json = os.path.join(td, "data", "devices", "corrupt.json")
        with open(bad_json, "w", encoding="utf-8") as f:
            f.write("{not-json")
        assert all(d["device_id"] != "corrupt" for d in device_onboarding.list_registered_devices(base_dir=td))
        assert any("Skipping unreadable manifest" in r.message for r in caplog.records)

        # 5. Home Assistant error message MUST propagate status='error' (never fake 'ok')
        device_onboarding.register_new_device(
            "ha_lamp", "HA Lamp", protocol="home_assistant", endpoint="light.desk", base_dir=td
        )
        with patch(
            "jarvis_core.smarthome_telemetry.call_home_assistant_service",
            return_value="ระบบ Home Assistant ยังไม่ได้รับการตั้งค่า Access Token ครับท่าน",
        ):
            ha_res = device_onboarding.execute_device_action("ha_lamp", "turn_on", base_dir=td)
            assert ha_res["status"] == "error"

        # 6. Out-of-process CLI subprocess for iot_bridge:
        #    (a) fails LOUDLY when mainframe HTTP server is offline (no silent dead-queue drop)
        esp = device_onboarding.register_new_device(
            "esp_sub", "ESP Subprocess", protocol="iot_bridge", endpoint="esp_node_sub",
            capabilities=["relay_on", "relay_off"], base_dir=td,
        )
        env_down = dict(os.environ, JARVIS_PORT="59998", PYTHONPATH=ROOT_DIR)
        proc_down = subprocess.run(
            [sys.executable, esp["tool_path"], "--action", "relay_on"],
            capture_output=True, text=True, timeout=10, env=env_down,
        )
        assert proc_down.returncode == 0
        out_down = _json.loads(proc_down.stdout.strip())
        assert out_down["status"] == "error"
        assert out_down["delivery"] == "mainframe_http_failed"

        #    (b) succeeds and delivers to live loopback /api/iot/command server WITH token header!
        received = []

        class _Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length).decode("utf-8")
                received.append({
                    "path": self.path,
                    "token": self.headers.get("X-JARVIS-IOT-TOKEN"),
                    "body": _json.loads(body),
                })
                resp = _json.dumps({"status": "queued"}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

            def log_message(self, format, *args):
                return

        srv = HTTPServer(("127.0.0.1", 0), _Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            env_up = dict(os.environ, JARVIS_PORT=str(port), JARVIS_IOT_TOKEN="test_tok_123", PYTHONPATH=ROOT_DIR)
            proc_up = subprocess.run(
                [sys.executable, esp["tool_path"], "--action", "relay_on", "--payload", '{"pin": 2}'],
                capture_output=True, text=True, timeout=10, env=env_up,
            )
            assert proc_up.returncode == 0
            out_up = _json.loads(proc_up.stdout.strip())
            assert out_up["status"] == "ok"
            assert out_up["delivery"] == "mainframe_http"
            assert len(received) == 1
            assert received[0]["path"] == "/api/iot/command"
            assert received[0]["token"] == "test_tok_123"
            assert received[0]["body"] == {"device_id": "esp_node_sub", "action": "relay_on", "value": {"pin": 2}}
        finally:
            srv.shutdown()
            srv.server_close()


def test_zero_orphan_tools_prompt_awareness_and_thai_routing():
    import re
    from jarvis_core import intent_router
    from jarvis_core.tool_registry import TOOLS_DEFINITION

    # 1. Every registered tool MUST have a real handler in jarvis.py, tool_dispatcher.py, or dynamic_tools/
    reg_tools = [intent_router._get_tool_name(t) for t in TOOLS_DEFINITION]
    assert len(reg_tools) == len(set(reg_tools)), "Duplicate tool names in tool_registry.py"

    j_src = open(os.path.join(ROOT_DIR, "jarvis.py"), "r", encoding="utf-8").read()
    td_src = open(os.path.join(ROOT_DIR, "jarvis_core", "tool_dispatcher.py"), "r", encoding="utf-8").read()
    j_keys = set(re.findall(r'^\s+"([a-z0-9_]+)":\s*lambda\s+a:', j_src, flags=re.MULTILINE))
    j_keys.update(re.findall(r'if name == "([a-z0-9_]+)"', j_src))
    j_keys.update(re.findall(r'elif name == "([a-z0-9_]+)"', j_src))
    td_keys = set(re.findall(r'name == "([a-z0-9_]+)"', td_src))
    for m in re.findall(r'name in \(([^)]+)\)', td_src):
        td_keys.update(re.findall(r'"([a-z0-9_]+)"', m))
    dyn_dir = os.path.join(ROOT_DIR, "dynamic_tools")
    dyn_tools = {fn[:-3] for fn in os.listdir(dyn_dir) if fn.endswith(".py") and not fn.startswith("__")} if os.path.isdir(dyn_dir) else set()
    missing = [nm for nm in sorted(set(reg_tools)) if nm not in j_keys and nm not in td_keys and nm not in dyn_tools]
    assert missing == [], f"Orphan tools without handlers: {missing}"

    # 2. System prompt MUST declare all new capabilities & forbid AI-refusal excuses
    m_sp = re.search(r"def generate_adaptive_system_prompt.*?(?=\ndef |\Z)", j_src, flags=re.DOTALL)
    sp_txt = m_sp.group(0) if m_sp else ""
    for tool_name in (
        "skydive_mode", "desktop_copilot", "analyze_video_file", "live_video_stream",
        "deep_product_research", "pull_research_wall", "close_research_wall",
        "vision_hud_command", "send_lan_http_request",
        "register_new_device", "list_devices", "control_registered_device",
    ):
        assert tool_name in sp_txt, f"System prompt missing awareness of {tool_name}"
    assert "If you cannot see the user's screen, simply state" not in sp_txt
    assert "ANTI-REFUSAL OVERRIDE" in sp_txt

    # 3. Real-world Thai commands must route to System 2 with the right tool
    cases = [
        ("เปิดโหมดสกายไดฟ์", "skydive_mode"),
        ("ช่วยชี้ปุ่มส่งงานหน่อย", "desktop_copilot"),
        ("วงปุ่มนี้ให้ดูหน่อย", "desktop_copilot"),
        ("สอนผมใช้ปุ่มนี้หน่อย", "desktop_copilot"),
        ("ดูคลิป C:\\Videos\\test.mp4 ให้หน่อย", "analyze_video_file"),
        ("แชร์หน้าจอให้จาร์วิสดูสด", "live_video_stream"),
        ("หยุดแชร์จอ", "live_video_stream"),
        ("สแกนของชิ้นนี้แล้วหารีวิวใน tiktok youtube ให้หน่อย", "deep_product_research"),
        ("เอาข้อมูลเรื่อง ESP32 มากางให้ดูหน่อย", "pull_research_wall"),
        ("ปิดการ์ดบนจอทั้งหมด", "close_research_wall"),
        ("วงคีย์บอร์ดในกล้องให้หน่อย", "vision_hud_command"),
        ("ยิงข้อมูลไปที่ 192.168.1.150 ให้หน่อย", "send_lan_http_request"),
        ("เพิ่มเครื่องปริ้น 3D เข้าไปหน่อย", "register_new_device"),
        ("เชื่อมทีวีเครื่องใหม่ให้หน่อย", "register_new_device"),
        ("จำบอร์ด Arduino ตัวนี้ไว้หน่อย", "register_new_device"),
        ("ตอนนี้เชื่อมอุปกรณ์อะไรไว้บ้าง", "list_devices"),
        ("สั่งเปิดไฟ LED บนแว่น AR", "control_registered_device"),
    ]
    for phrase, expected in cases:
        assert intent_router.analyze_system_1_routing(phrase) is False, f"Wrongly hit S1: {phrase}"
        selected = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools(phrase, TOOLS_DEFINITION)}
        assert expected in selected, f"'{phrase}' missing '{expected}' in {sorted(selected)}"

    # 4. Hot-reloaded dynamic tools (`is_dynamic=True`) must ALWAYS pass through intent_router
    fake_dyn = {"type": "function", "is_dynamic": True, "function": {"name": "device_my_robot", "description": "test", "parameters": {}}}
    picked = {intent_router._get_tool_name(t) for t in intent_router.get_relevant_tools("สวัสดีครับ", list(TOOLS_DEFINITION) + [fake_dyn])}
    assert "device_my_robot" in picked
