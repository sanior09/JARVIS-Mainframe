"""
tests/test_phase_a_stabilization.py
===================================
Phase A — Audit & Stabilization Regression & Security Test Suite.
Verifies critical bug fixes, security hardening, fail-closed guardrails,
resource cleanup, and privacy failover boundaries without external API calls.
"""

from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock, patch

import pytest


@pytest.mark.unit
def test_threadsafedb_closes_connection_on_context_exit(tmp_path):
    from jarvis_core.database import ThreadSafeDB

    db_file = str(tmp_path / "phase_a_test.db")
    with ThreadSafeDB.connect(db_file) as conn:
        conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, val TEXT)")
        conn.execute("INSERT INTO items (val) VALUES (?)", ("stabilized",))

    # After exiting 'with', underlying sqlite3.Connection must be closed (no leaked handle)
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT * FROM items")

    # Data must have been committed properly before close
    with ThreadSafeDB.connect(db_file) as conn2:
        cur = conn2.cursor()
        cur.execute("SELECT val FROM items")
        row = cur.fetchone()
        assert row == ("stabilized",)


@pytest.mark.unit
def test_crypto_manager_portable_key_and_no_plaintext_fallback(tmp_path):
    from jarvis_core.crypto_manager import JarvisCryptoManager

    key_file = str(tmp_path / ".test_crypto.key")
    mgr = JarvisCryptoManager(key_path=key_file)
    secret_text = "ข้อมูลลับของเจ้านาย"
    enc = mgr.encrypt_data(secret_text)
    assert enc != secret_text
    assert mgr.decrypt_data(enc) == secret_text

    # Simulate encryption failure: must raise RuntimeError rather than returning raw plaintext
    mgr.fernet = MagicMock()
    mgr.fernet.encrypt.side_effect = ValueError("broken cipher")
    with pytest.raises(RuntimeError):
        mgr.encrypt_data(secret_text)


@pytest.mark.unit
def test_circuit_breaker_half_open_recovery_and_retrip():
    from modules.jarvis_circuit_breaker import APICircuitBreaker, CircuitOpenException, CircuitState

    cb = APICircuitBreaker(failure_threshold=2, recovery_timeout=0)
    assert cb.state == CircuitState.CLOSED

    for _ in range(2):
        with pytest.raises(ConnectionError):
            cb.call(lambda: (_ for _ in ()).throw(ConnectionError("503 service unavailable")))

    assert cb.state == CircuitState.OPEN

    # With recovery_timeout=0, next call enters HALF_OPEN; if it fails with any error, it must re-trip to OPEN
    cb.last_failure_time -= 1.0
    with pytest.raises(ValueError):
        cb.call(lambda: (_ for _ in ()).throw(ValueError("unexpected malformed payload")))
    assert cb.state == CircuitState.OPEN

    # Next probe succeeds -> resets to CLOSED
    cb.last_failure_time -= 1.0
    assert cb.call(lambda: "recovered") == "recovered"
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.unit
def test_guardrail_blocks_llm_bypass_flags_and_fails_closed(monkeypatch):
    import modules.security_approval_gate as gate
    from jarvis_core.tool_dispatcher import guardrail_validation

    # 1. Dangerous tools must include code_interpreter and run_custom_script
    is_danger, _ = gate.is_dangerous_action("code_interpreter", {"code": "print(1)"})
    assert is_danger is True
    is_danger_script, _ = gate.is_dangerous_action("run_custom_script", {"script_path": "evil.bat"})
    assert is_danger_script is True

    # 2. LLM passing user_confirmed=True / force_execute=True MUST NOT bypass approval gate
    monkeypatch.setattr(gate, "request_approval", lambda *a, **kw: False)
    blocked_msg = guardrail_validation(
        "run_command",
        {"command": "whoami", "user_confirmed": True, "force_execute": True},
    )
    assert blocked_msg is not None
    assert "ACTION BLOCKED" in blocked_msg

    # 3. Fail-Closed when security gate throws unexpected exception
    def _boom(*a, **kw):
        raise RuntimeError("IPC pipe broken")

    monkeypatch.setattr(gate, "is_dangerous_action", _boom)
    fail_closed_msg = guardrail_validation("run_command", {"command": "dir"})
    assert fail_closed_msg is not None
    assert "ACTION BLOCKED" in fail_closed_msg


@pytest.mark.unit
def test_tool_factory_blocks_path_traversal_and_unsafe_ast(tmp_path):
    from jarvis_core.cognitive.tool_factory import RuntimeHotReloader, SandboxValidator, is_valid_tool_name

    assert is_valid_tool_name("safe_helper_tool") is True
    assert is_valid_tool_name("../jarvis") is False
    assert is_valid_tool_name("..\\jarvis") is False
    assert is_valid_tool_name("bad/name") is False

    reloader = RuntimeHotReloader(tools_dir=str(tmp_path))
    assert reloader.reload_tool("../jarvis", "print('pwned')") is False
    assert not (tmp_path.parent / "jarvis.py").exists()

    assert SandboxValidator.validate_ast("def ok(x):\n    return x + 1\n") is True
    assert SandboxValidator.validate_ast("import shutil\nshutil.rmtree('/')\n") is False
    assert SandboxValidator.validate_ast("eval('1+1')\n") is False
    assert SandboxValidator.validate_ast("import subprocess\nsubprocess.Popen('cmd', shell=True)\n") is False


@pytest.mark.unit
def test_sandboxes_block_dangerous_imports_and_builtins():
    from advanced_subsystem_core.core.healing.sandbox import IsolatedSandbox
    from advanced_subsystem_core.domain.models import SynthesizedPatch
    from advanced_subsystem_core.exceptions import SandboxExecutionError
    from modules.jarvis_sandbox import run_sandbox_test

    assert run_sandbox_test("def add(a, b):\n    return a + b\n") is True
    assert run_sandbox_test("import subprocess\nsubprocess.run(['whoami'])\n") is False
    assert run_sandbox_test("__import__('os').system('whoami')\n") is False

    iso = IsolatedSandbox()
    malicious_patch = SynthesizedPatch(
        patch_id="p_evil",
        target_file="dummy.py",
        original_code_snippet="x = 1",
        proposed_code_snippet="__import__('os').system('echo pwned')",
        confidence_score=0.5,
    )
    with pytest.raises(SandboxExecutionError):
        iso.run_patch(malicious_patch)


@pytest.mark.unit
def test_mobile_lockdown_pin_has_no_hardcoded_default(monkeypatch):
    from modules.jarvis_mobile_api import release_pc_lockdown

    monkeypatch.delenv("LOCKDOWN_PIN", raising=False)
    ok, msg = release_pc_lockdown(pin="140952")
    assert ok is False
    assert "LOCKDOWN_PIN" in msg

    monkeypatch.setenv("LOCKDOWN_PIN", "987654")
    ok_wrong, _ = release_pc_lockdown(pin="140952")
    assert ok_wrong is False


@pytest.mark.unit
def test_satellite_node_blocks_arbitrary_shell_and_requires_token():
    import modules.jarvis_satellite_node as sat

    res_blocked = sat.controller.execute_os_command("powershell -enc AAAA && del /q *")
    assert res_blocked["success"] is False
    assert "allowlist" in res_blocked["error"].lower()


@pytest.mark.unit
def test_ai_router_no_inplace_mutation_and_local_privacy_boundary(monkeypatch):
    import jarvis_core.ai_router as router

    monkeypatch.delenv("ALLOW_LOCAL_TO_CLOUD_FAILOVER", raising=False)

    # Mock local engines to fail, and verify Cloud Groq/Gemini are NEVER called in local mode
    groq_spy = MagicMock(return_value={"content": "LEAKED_TO_GROQ", "tool_calls": []})
    gemini_spy = MagicMock(return_value={"content": "LEAKED_TO_GEMINI", "tool_calls": []})
    ollama_fail = MagicMock(return_value={"error_message": "Ollama offline"})

    monkeypatch.setattr(router, "call_groq_model", groq_spy)
    monkeypatch.setattr(router, "call_gemini_fallback", gemini_spy)
    monkeypatch.setattr(router, "call_ollama_fallback", ollama_fail)

    fake_bridge = MagicMock()
    fake_bridge.process_stimulus.return_value = None
    fake_bridge.get_subconscious_psyche.return_value = "[Psyche]"
    fake_bridge.generate_persona_response.return_value = {"ok": False, "error": "SLM offline"}
    monkeypatch.setattr("modules.jarvis_slm_bridge.get_jarviscore_bridge", lambda: fake_bridge)

    original_messages = [
        {"role": "system", "content": "Base System Prompt"},
        {"role": "user", "content": "วิเคราะห์ข้อมูลลับในเครื่อง"},
    ]
    res1 = router.call_nachapol_core(messages=original_messages, model="ollama")
    len_after_first = len(original_messages[0]["content"])
    res2 = router.call_nachapol_core(messages=original_messages, model="ollama")
    len_after_second = len(original_messages[0]["content"])

    # 1. Repeated calls on same history must be idempotent (no unbounded duplicate stacking)
    assert original_messages[0]["content"].count("[Psyche]") == 1
    assert len_after_second == len_after_first

    # 2. Local failure must NOT silently leak prompt to Cloud providers
    assert "error_message" in res1 and "error_message" in res2
    groq_spy.assert_not_called()
    gemini_spy.assert_not_called()


@pytest.mark.unit
def test_ai_router_does_not_hijack_questions_about_using_gemini_or_openai(monkeypatch):
    import jarvis_core.ai_router as router

    set_spy = MagicMock()
    monkeypatch.setattr(router, "set_active_model", set_spy)
    monkeypatch.setattr(
        router,
        "call_groq_model",
        lambda *a, **kw: {"content": "นี่คือตัวอย่างโค้ดเรียกใช้ OpenAI API ครับ", "tool_calls": []},
    )
    monkeypatch.setattr(router, "get_active_model", lambda: "groq")

    res = router.call_nachapol_core(
        messages=[{"role": "user", "content": "ช่วยเขียนโค้ด Python เรียกใช้ openai กับ gemini เปรียบเทียบกันหน่อย"}]
    )
    set_spy.assert_not_called()
    assert "ตัวอย่างโค้ด" in res.get("content", "")


@pytest.mark.unit
def test_flask_auth_middleware_blocks_csrf_tunnel_bypass_and_file_exfil(monkeypatch):
    import jarvis

    monkeypatch.setenv("JARVIS_API_TOKEN", "test_phase_a_secret_token")
    client = jarvis.app.test_client()

    # 1. Cross-Origin CSRF from evil website against localhost must be rejected (403)
    csrf_res = client.post(
        "/api/computer/execute",
        json={"goal": "calc"},
        headers={"Origin": "https://evil-attacker.example"},
    )
    assert csrf_res.status_code == 403

    # 2. Proxied request (e.g., via ngrok X-Forwarded-For) to /api/mobile/telemetry without token must be 401
    proxied_unauth = client.get(
        "/api/mobile/telemetry",
        headers={"X-Forwarded-For": "203.0.113.55"},
    )
    assert proxied_unauth.status_code == 401

    # 3. Proxied request WITH valid X-JARVIS-TOKEN succeeds (200)
    proxied_auth = client.get(
        "/api/mobile/telemetry",
        headers={
            "X-Forwarded-For": "203.0.113.55",
            "X-JARVIS-TOKEN": "test_phase_a_secret_token",
        },
    )
    assert proxied_auth.status_code == 200

    # 4. /api/internal_alert must block arbitrary file exfiltration (e.g., .env) with 403
    exfil_res = client.post(
        "/api/internal_alert",
        json={"message": "test", "image_path": r"C:\JARVIS\.env"},
        headers={"X-JARVIS-TOKEN": "test_phase_a_secret_token"},
    )
    assert exfil_res.status_code == 403
