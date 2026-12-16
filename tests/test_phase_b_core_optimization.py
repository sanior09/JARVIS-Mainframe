"""
tests/test_phase_b_core_optimization.py
─────────────────────────────────────────────────────────────────────────────
Comprehensive verification suite for Phase B — Core Optimization:
  1. Dynamic Hardware Governor (profiles, hysteresis, OOM guard, reservations, pressure callbacks)
  2. Unified Model Providers (all 7 providers, capability discovery, bounded retry,
     circuit breaker, failover, cancellation, strict Local-to-Cloud privacy boundary)
  3. Mainframe Modular Extractions (EventBus, ServiceRegistry, BoundedTTLCache,
     LockedCollectionProxy, LineImageCache/Policy, HTTP Security Guard)
  4. Circular Import Elimination Verification (AST checks on decoupled modules + PEP 562 lazy init)
"""

from __future__ import annotations

import ast
import threading
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

from jarvis_core.channels.line_image_policy import (
    LineImageCache,
    should_use_image_cache,
    text_refers_to_missing_image,
)
from jarvis_core.cognitive.brain_throttle import HardwareGovernor as LegacyHardwareGovernor
from jarvis_core.event_bus import EventBus, ServiceRegistry
from jarvis_core.hardware_governor import (
    DynamicHardwareGovernor,
    HardwareProfile,
    HardwareSnapshot,
    PressureState,
    classify_hardware_profile,
)
from jarvis_core.memory.chroma_proxy import BoundedTTLCache, LockedCollectionProxy
from jarvis_core.providers import (
    BaseModelProvider,
    IntelligentRouterEngine,
    ProviderCapabilities,
    ProviderCancelledError,
    ProviderHealth,
    ProviderOverloadedError,
    ProviderRateLimitError,
    ProviderRequest,
    build_default_router_engine,
)
from jarvis_core.security.http_guard import evaluate_http_request_auth, is_safe_alert_image_path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_snapshot(
    total_ram_mb: float = 8192.0,
    ram_percent: float = 55.0,
    cpu_percent: float = 25.0,
    vram_total_mb: float | None = 2048.0,
    vram_available_mb: float | None = 1536.0,
) -> HardwareSnapshot:
    used = total_ram_mb * (ram_percent / 100.0)
    avail = max(0.0, total_ram_mb - used)
    return HardwareSnapshot(
        total_ram_mb=total_ram_mb,
        available_ram_mb=avail,
        used_ram_mb=used,
        ram_percent=ram_percent,
        cpu_percent=cpu_percent,
        cpu_count_logical=8,
        cpu_temp_c=None,
        gpu_name="Test GPU" if vram_total_mb else None,
        gpu_util_percent=15.0 if vram_total_mb else None,
        vram_total_mb=vram_total_mb,
        vram_available_mb=vram_available_mb,
        gpu_temp_c=None,
    )


# ─────────────────────────────────────────────────────────────────────────────
# 1. Dynamic Hardware Governor Tests
# ─────────────────────────────────────────────────────────────────────────────


def test_hardware_profile_classification():
    # Current Lenovo IdeaPad S340: 8GB RAM + MX250 2GB VRAM -> LOW_RESOURCE
    assert classify_hardware_profile(8192.0, 2048.0, override="") == HardwareProfile.LOW_RESOURCE
    # Mid-range workstation: 16GB RAM + 8GB VRAM -> BALANCED
    assert classify_hardware_profile(16384.0, 8192.0, override="") == HardwareProfile.BALANCED
    # Future 9U Mainframe: 64GB RAM + RTX 3090 24GB VRAM -> MAINFRAME
    assert classify_hardware_profile(65536.0, 24576.0, override="") == HardwareProfile.MAINFRAME
    # Explicit override respected
    assert classify_hardware_profile(8192.0, 2048.0, override="MAINFRAME") == HardwareProfile.MAINFRAME


def test_governor_hysteresis_and_pressure_callbacks():
    current_snap = [_make_snapshot(8192.0, ram_percent=50.0, cpu_percent=20.0)]
    gov = DynamicHardwareGovernor(probe_fn=lambda _net: current_snap[0], profile_override="")

    events: List[PressureState] = []
    gov.register_pressure_callback("test_cb", lambda state, _s: events.append(state))

    # Start NORMAL
    gov.sample_hardware()
    assert gov.pressure_state == PressureState.NORMAL
    assert gov.get_profile() == HardwareProfile.LOW_RESOURCE
    assert gov.thermal_control_supported is False
    assert gov.cpu_pinning_supported is False

    # Spike to 90% RAM -> enters CRITICAL and fires callback
    current_snap[0] = _make_snapshot(8192.0, ram_percent=90.0, cpu_percent=40.0)
    gov.sample_hardware()
    assert gov.pressure_state == PressureState.CRITICAL
    assert gov.recommended_worker_limit() == 1
    assert gov.should_offload_to_cloud() is True
    assert events == [PressureState.CRITICAL]

    # Dip to 82% RAM (inside hysteresis band 78%-88%) -> MUST stay CRITICAL (no flapping)
    current_snap[0] = _make_snapshot(8192.0, ram_percent=82.0, cpu_percent=40.0)
    gov.sample_hardware()
    assert gov.pressure_state == PressureState.CRITICAL

    # Drop to 75% RAM (<= 78% exit_critical, > 68% exit_elevated) -> steps down to ELEVATED
    current_snap[0] = _make_snapshot(8192.0, ram_percent=75.0, cpu_percent=30.0)
    gov.sample_hardware()
    assert gov.pressure_state == PressureState.ELEVATED

    # Drop to 60% RAM (<= 68% exit_elevated) -> returns to NORMAL
    current_snap[0] = _make_snapshot(8192.0, ram_percent=60.0, cpu_percent=25.0)
    gov.sample_hardware()
    assert gov.pressure_state == PressureState.NORMAL


def test_governor_memory_reservation_and_oom_guard():
    # 8192 MB total, 50% used -> 4096 MB free; LOW_RESOURCE min_reserve = 1024 MB -> 3072 MB allocatable
    snap = _make_snapshot(8192.0, ram_percent=50.0, vram_total_mb=2048.0, vram_available_mb=1024.0)
    gov = DynamicHardwareGovernor(probe_fn=lambda _net: snap, profile_override="")

    assert gov.can_allocate(2000.0, kind="ram") is True
    assert gov.reserve_memory("ollama_3b", 2000.0, kind="ram") is True
    assert gov.get_reserved_mb("ram") == 2000.0

    # Remaining headroom is 1072 MB -> requesting 1500 MB must be denied by OOM guard
    assert gov.can_allocate(1500.0, kind="ram") is False
    assert gov.reserve_memory("second_model", 1500.0, kind="ram") is False

    # Releasing restores headroom
    gov.release_memory("ollama_3b", kind="ram")
    assert gov.get_reserved_mb("ram") == 0.0
    assert gov.can_allocate(2500.0, kind="ram") is True


def test_legacy_brain_throttle_facade_backward_compatible():
    snap = _make_snapshot(8192.0, ram_percent=45.0, cpu_percent=15.0)
    dyn = DynamicHardwareGovernor(probe_fn=lambda _net: snap, profile_override="")
    legacy = LegacyHardwareGovernor(governor=dyn)
    health = legacy.check_system_health()
    for key in ("cpu_percent", "ram_used_mb", "ram_total_mb", "ram_percent", "is_critical", "profile", "pressure_state"):
        assert key in health
    assert health["profile"] == "LOW_RESOURCE"
    assert health["is_critical"] is False


# ─────────────────────────────────────────────────────────────────────────────
# 2. Unified Model Providers & Intelligent Router Tests
# ─────────────────────────────────────────────────────────────────────────────


class _MockProvider(BaseModelProvider):
    def __init__(
        self,
        name: str,
        *,
        is_local: bool = False,
        vision: bool = False,
        tools: bool = True,
        cost_tier: int = 1,
        estimated_ram_mb: float = 0.0,
        fail_times: int = 0,
        rate_limit: bool = False,
        configured: bool = True,
    ) -> None:
        self.name = name
        self._caps = ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=tools,
            structured_output=True,
            vision=vision,
            context_length=32768,
            cancellation=True,
            health_check=True,
            is_local=is_local,
            cost_tier=cost_tier,
            estimated_ram_mb=estimated_ram_mb,
        )
        self._configured = configured
        self.fail_times = fail_times
        self.rate_limit = rate_limit
        self.calls = 0

    def capabilities(self) -> ProviderCapabilities:
        return self._caps

    def is_configured(self) -> bool:
        return self._configured

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        return ProviderHealth(provider=self.name, healthy=self._configured, latency_ms=5.0)

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        self.calls += 1
        if self.rate_limit:
            raise ProviderRateLimitError(f"{self.name} 429", retry_after_sec=60.0)
        if self.calls <= self.fail_times:
            raise ConnectionError(f"{self.name} transient failure #{self.calls}")
        return {"content": f"reply from {self.name}", "tool_calls": []}


def test_default_router_registers_all_seven_providers():
    router = build_default_router_engine()
    expected = {
        "groq",
        "gemini",
        "ollama",
        "jarviscore",
        "openai_compatible",
        "custom_local",
        "remote_ai_server",
    }
    assert expected.issubset(set(router.list_providers()))
    caps = router.discover_capabilities()
    assert caps["ollama"]["capabilities"]["is_local"] is True
    assert caps["groq"]["capabilities"]["vision"] is True
    assert caps["remote_ai_server"]["capabilities"]["tool_calling"] is True


def test_router_hardware_aware_and_capability_selection():
    # LOW_RESOURCE favors cloud_first
    low_gov = DynamicHardwareGovernor(probe_fn=lambda _n: _make_snapshot(8192.0, 50.0, 20.0, 2048.0, 1500.0), profile_override="")
    router_low = IntelligentRouterEngine(governor=low_gov, sleep_fn=lambda _s: None)
    router_low.register_provider(_MockProvider("cloud_a", is_local=False, vision=True, cost_tier=1))
    router_low.register_provider(_MockProvider("local_a", is_local=True, vision=False, cost_tier=0, estimated_ram_mb=1500.0))

    res = router_low.route(ProviderRequest(messages=[{"role": "user", "content": "hi"}]))
    assert res["provider"] == "cloud_a"

    # MAINFRAME favors local_first
    mf_gov = DynamicHardwareGovernor(probe_fn=lambda _n: _make_snapshot(65536.0, 30.0, 10.0, 24576.0, 20000.0), profile_override="")
    router_mf = IntelligentRouterEngine(governor=mf_gov, sleep_fn=lambda _s: None)
    router_mf.register_provider(_MockProvider("cloud_a", is_local=False, vision=True, cost_tier=1))
    router_mf.register_provider(_MockProvider("local_a", is_local=True, vision=False, cost_tier=0, estimated_ram_mb=2000.0))

    res_mf = router_mf.route(ProviderRequest(messages=[{"role": "user", "content": "hi"}]))
    assert res_mf["provider"] == "local_a"

    # Vision capability requirement forces vision-capable provider even on MAINFRAME
    res_vis = router_mf.route(ProviderRequest(messages=[{"role": "user", "content": "see"}], require_vision=True))
    assert res_vis["provider"] == "cloud_a"


def test_router_privacy_blocks_local_to_cloud_failover(monkeypatch):
    monkeypatch.setenv("ALLOW_LOCAL_TO_CLOUD_FAILOVER", "false")
    gov = DynamicHardwareGovernor(probe_fn=lambda _n: _make_snapshot(16384.0, 40.0, 15.0, 8192.0, 6000.0), profile_override="")
    router = IntelligentRouterEngine(governor=gov, max_retries_per_provider=1, sleep_fn=lambda _s: None)
    local_bad = _MockProvider("ollama", is_local=True, cost_tier=0, fail_times=99)
    cloud_ok = _MockProvider("groq", is_local=False, cost_tier=1, fail_times=0)
    router.register_provider(local_bad)
    router.register_provider(cloud_ok)

    # Preferred local provider fails -> cloud MUST NOT be contacted
    res = router.route(ProviderRequest(messages=[{"role": "user", "content": "secret"}], preferred_provider="ollama"))
    assert "error_message" in res
    assert cloud_ok.calls == 0

    # Explicit privacy_local_only=True also guarantees zero cloud calls
    res2 = router.route(ProviderRequest(messages=[{"role": "user", "content": "secret"}], privacy_local_only=True))
    assert "error_message" in res2
    assert cloud_ok.calls == 0


def test_router_bounded_retry_circuit_breaker_and_cancellation():
    gov = DynamicHardwareGovernor(probe_fn=lambda _n: _make_snapshot(8192.0, 40.0, 15.0), profile_override="")
    router = IntelligentRouterEngine(
        governor=gov,
        max_retries_per_provider=2,  # 1 initial + 2 retries = 3 attempts max
        sleep_fn=lambda _s: None,
    )
    flaky = _MockProvider("primary", is_local=False, fail_times=99)
    backup = _MockProvider("backup", is_local=False, fail_times=0)
    router.register_provider(flaky, failure_threshold=1, recovery_timeout_sec=60.0)
    router.register_provider(backup, failure_threshold=3, recovery_timeout_sec=60.0)

    # First call: primary tries 3 times (bounded!), trips circuit OPEN, fails over to backup
    r1 = router.route(ProviderRequest(messages=[{"role": "user", "content": "ping"}], preferred_provider="primary"))
    assert r1["provider"] == "backup"
    assert flaky.calls == 3

    # Second call: primary circuit is OPEN -> skipped immediately (0 additional calls)
    r2 = router.route(ProviderRequest(messages=[{"role": "user", "content": "ping2"}], preferred_provider="primary"))
    assert r2["provider"] == "backup"
    assert flaky.calls == 3

    # Cancelled request aborts immediately
    ev = threading.Event()
    ev.set()
    with pytest.raises(ProviderCancelledError):
        router.route(ProviderRequest(messages=[{"role": "user", "content": "stop"}], cancel_event=ev))


# ─────────────────────────────────────────────────────────────────────────────
# 3. Extracted Core Modules (EventBus, Memory Cache, LINE Policy, HTTP Guard)
# ─────────────────────────────────────────────────────────────────────────────


def test_event_bus_and_service_registry():
    bus = EventBus(max_history=15)
    received = []

    def bad_handler(_evt):
        raise RuntimeError("subscriber boom")

    bus.subscribe("demo.topic", bad_handler)
    bus.subscribe("demo.topic", lambda e: received.append(e.payload["v"]))
    bus.publish("demo.topic", {"v": 42}, source="unit_test")
    assert received == [42]
    assert bus.stats()["history_size"] == 1

    reg = ServiceRegistry()
    reg.register("svc_a", {"ok": True})
    assert reg.has("svc_a") and reg.get("svc_a") == {"ok": True}
    reg.unregister("svc_a")
    assert reg.get("svc_a") is None


def test_bounded_ttl_cache_and_line_image_pressure_eviction():
    cache: BoundedTTLCache[str] = BoundedTTLCache(max_entries=3, default_ttl_sec=60.0, max_total_bytes=100)
    now = 1000.0
    cache.set("k1", "a" * 40, timestamp=now)
    cache.set("k2", "b" * 40, timestamp=now)
    cache.set("k3", "c" * 40, timestamp=now)  # exceeds 100 bytes -> evicts k1
    assert cache.get("k1", now=now + 1) is None
    assert cache.get("k2", now=now + 1) == "b" * 40
    assert cache.get("k3", now=now + 1) == "c" * 40
    # TTL expiration
    assert cache.get("k2", now=now + 61) is None

    # LineImageCache + pressure eviction
    img_cache = LineImageCache(max_entries=4, ttl_sec=600.0, register_pressure_hook=False)
    img_cache.store("u1", "b64data1", timestamp=now)
    assert should_use_image_cache("มันเป็นอะไร", "u1", img_cache, now=now + 10) is True
    assert should_use_image_cache("เช็คลิมิต groq", "u1", img_cache, now=now + 10) is False
    assert should_use_image_cache("รู้จักที่นี้มั้ย", "u1", img_cache, now=now + 120) is True
    assert text_refers_to_missing_image("ดูรูปที่ส่งให้") is True

    img_cache._on_memory_pressure(PressureState.CRITICAL, None)
    assert len(img_cache) == 0


def test_locked_collection_proxy_graceful_degradation():
    class _BrokenCol:
        def query(self, *a, **k):
            raise RuntimeError("Error constructing hnsw segment reader")

        def add(self, *a, **k):
            raise RuntimeError("Error in compaction: pickle eval error")

        def get(self, *a, **k):
            raise ValueError("unrelated bug")

    proxy = LockedCollectionProxy(_BrokenCol())
    assert proxy.query(query_texts=["hi"]) == {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
    assert proxy.add(ids=["1"]) is None
    with pytest.raises(ValueError):
        proxy.get()


def test_http_guard_extraction_security_invariants(monkeypatch, tmp_path):
    monkeypatch.setenv("JARVIS_API_TOKEN", "top-secret-phase-b")
    monkeypatch.setenv("JARVIS_REQUIRE_LOCAL_AUTH", "false")

    # Untrusted Origin -> 403 CSRF block
    assert evaluate_http_request_auth("/api/chat", "chat", {"Origin": "https://evil.example"}, "127.0.0.1") == (
        403,
        "Forbidden Cross-Origin Request",
    )
    # Proxied tunnel without token -> 401
    assert evaluate_http_request_auth("/api/mobile/converse", "mobile", {"X-Forwarded-For": "203.0.113.5"}, "127.0.0.1") == (
        401,
        "Unauthorized Access",
    )
    # Proxied tunnel WITH valid Bearer token -> allowed
    assert (
        evaluate_http_request_auth(
            "/api/mobile/converse",
            "mobile",
            {"X-Forwarded-For": "203.0.113.5", "Authorization": "Bearer top-secret-phase-b"},
            "127.0.0.1",
        )
        is None
    )
    # Safe alert image path blocks .env and permits valid jpg inside allowed root
    allowed_dir = tmp_path / "temp_images"
    allowed_dir.mkdir()
    good_img = allowed_dir / "snap.jpg"
    good_img.write_bytes(b"\xff\xd8\xff")
    secret_env = tmp_path / ".env"
    secret_env.write_text("SECRET=1", encoding="utf-8")

    assert is_safe_alert_image_path(str(good_img), [str(allowed_dir)]) is True
    assert is_safe_alert_image_path(str(secret_env), [str(allowed_dir)]) is False


# ─────────────────────────────────────────────────────────────────────────────
# 4. Circular Import Elimination & Lazy Package Structure Verification
# ─────────────────────────────────────────────────────────────────────────────


def _imported_module_names(py_path: Path) -> set[str]:
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_circular_imports_eliminated_in_decoupled_modules():
    # Cycle #1 broken: ai_router.py must NOT import modules.dynamic_island
    assert "modules.dynamic_island" not in _imported_module_names(REPO_ROOT / "jarvis_core" / "ai_router.py")
    # Cycle #2 & #3 broken: security_approval_gate.py must NOT import dynamic_island or jarvis_discord_adapter
    sec_imports = _imported_module_names(REPO_ROOT / "modules" / "security_approval_gate.py")
    assert "modules.dynamic_island" not in sec_imports
    assert "modules.jarvis_discord_adapter" not in sec_imports
    # Cycle #6 broken: swarm.py must NOT import modules.agent_office
    assert "modules.agent_office" not in _imported_module_names(REPO_ROOT / "jarvis_core" / "cognitive" / "swarm.py")
    # Cycle #4 broken: jarvis_core/__init__.py uses PEP 562 lazy __getattr__ (does not eagerly import boot/tool_dispatcher)
    init_imports = _imported_module_names(REPO_ROOT / "jarvis_core" / "__init__.py")
    assert "jarvis_core.boot" not in init_imports
    assert "jarvis_core.tool_dispatcher" not in init_imports
