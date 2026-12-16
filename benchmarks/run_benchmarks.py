#!/usr/bin/env python3
"""
benchmarks/run_benchmarks.py
─────────────────────────────────────────────────────────────────────────────
J.A.R.V.I.S. Measured Local Benchmark Suite (Phase G — Section 23).

Measures real host metrics on the current machine (never fabricates RTX 3090
benchmarks when running on Lenovo 8GB / MX250 hardware):
  - Core module lazy import startup time
  - Idle & peak process RSS RAM, host RAM%, CPU%
  - DynamicHardwareGovernor sample latency
  - EventBus publish/subscribe throughput
  - TieredMemoryManager SQLite write + hybrid query latency
  - IntelligentRouterEngine mock-provider dispatch latency
  - GPUResourceScheduler eviction/scheduling latency

Output is strictly tagged `measurement_type = "measured_benchmark"` and saved to
`benchmarks/latest_benchmark.json`.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

import psutil

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def run_all_benchmarks() -> Dict[str, Any]:
    proc = psutil.Process(os.getpid())
    rss_start_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    # 1. Lazy package import startup time
    t0 = time.perf_counter()
    import jarvis_core  # noqa: F401
    from jarvis_core.event_bus import EventBus
    from jarvis_core.gpu_scheduler import GPUModelSlot, GPUResourceScheduler, WorkloadType
    from jarvis_core.hardware_governor import DynamicHardwareGovernor
    from jarvis_core.memory.tiered_memory import MemoryTier, TieredMemoryManager
    from jarvis_core.providers import (
        BaseModelProvider,
        IntelligentRouterEngine,
        ProviderCapabilities,
        ProviderHealth,
        ProviderRequest,
    )

    lazy_import_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # 2. Hardware Governor real sample latency
    gov = DynamicHardwareGovernor()
    t0 = time.perf_counter()
    snap = gov.sample_hardware(include_network=False)
    gov_sample_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # 3. EventBus throughput (1,000 events)
    bus = EventBus(max_history=200)
    seen = [0]
    bus.subscribe("bench.ping", lambda _e: seen.__setitem__(0, seen[0] + 1))
    t0 = time.perf_counter()
    for i in range(1000):
        bus.publish("bench.ping", {"i": i})
    bus_dt_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    bus_eps = round(1000.0 / max(0.0001, bus_dt_ms / 1000.0), 1)

    # 4. TieredMemory SQLite write & hybrid search latency (isolated temp DB)
    with tempfile.TemporaryDirectory() as td:
        mgr = TieredMemoryManager(Path(td) / "bench_mem.db")
        t0 = time.perf_counter()
        for i in range(50):
            mgr.add_memory(
                f"Benchmark engineering note #{i} covering DynamicHardwareGovernor and QLoRA optimization.",
                tier=MemoryTier.EPISODIC,
                source="benchmark",
            )
        db_write_avg_ms = round(((time.perf_counter() - t0) * 1000.0) / 50.0, 3)

        t0 = time.perf_counter()
        hits = mgr.search_hybrid("DynamicHardwareGovernor QLoRA", top_k=5)
        db_query_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # 5. IntelligentRouterEngine dispatch overhead (mock provider — zero API cost)
    class _BenchProvider(BaseModelProvider):
        name = "mock_bench"

        def capabilities(self) -> ProviderCapabilities:
            return ProviderCapabilities(is_local=True, cost_tier=0)

        def is_configured(self) -> bool:
            return True

        def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
            return ProviderHealth(provider=self.name, healthy=True, latency_ms=0.1)

        def generate(self, request: ProviderRequest) -> Dict[str, Any]:
            return {"content": "ok", "tool_calls": []}

    router = IntelligentRouterEngine(governor=gov, sleep_fn=lambda _s: None)
    router.register_provider(_BenchProvider())
    t0 = time.perf_counter()
    for _ in range(100):
        router.route(ProviderRequest(messages=[{"role": "user", "content": "ping"}], preferred_provider="mock_bench"))
    router_dispatch_avg_ms = round(((time.perf_counter() - t0) * 1000.0) / 100.0, 3)

    # 6. GPUResourceScheduler eviction scheduling latency (simulation of 24GB scheduling logic)
    sched = GPUResourceScheduler(total_vram_mb=24576.0, vram_safety_reserve_mb=1536.0)
    sched.register_model(GPUModelSlot("qwen32b", WorkloadType.LOCAL_LLM, 19500.0, 1500.0, priority=80))
    sched.register_model(GPUModelSlot("whisper_v3", WorkloadType.WHISPER, 3500.0, 0.0, priority=60))
    t0 = time.perf_counter()
    sched.request_load("whisper_v3")
    load_res = sched.request_load("qwen32b")
    sched_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    rss_peak_mb = round(proc.memory_info().rss / (1024 * 1024), 2)

    report = {
        "measurement_type": "measured_benchmark",
        "timestamp": time.time(),
        "host_hardware": {
            "profile": gov.get_profile(snap).value,
            "total_ram_mb": snap.total_ram_mb,
            "available_ram_mb": snap.available_ram_mb,
            "ram_percent": snap.ram_percent,
            "cpu_percent": snap.cpu_percent,
            "gpu_name": snap.gpu_name,
            "vram_total_mb": snap.vram_total_mb,
        },
        "measured_metrics": {
            "lazy_import_startup_ms": lazy_import_ms,
            "process_rss_start_mb": rss_start_mb,
            "process_rss_peak_mb": rss_peak_mb,
            "hardware_governor_sample_ms": gov_sample_ms,
            "event_bus_1000_events_ms": bus_dt_ms,
            "event_bus_throughput_eps": bus_eps,
            "sqlite_write_avg_ms": db_write_avg_ms,
            "sqlite_hybrid_query_ms": db_query_ms,
            "sqlite_hybrid_hits": len(hits),
            "router_dispatch_avg_ms": router_dispatch_avg_ms,
            "gpu_scheduler_evict_and_load_ms": sched_ms,
            "gpu_scheduler_evicted": load_res.get("evicted", []),
        },
        "future_hardware_benchmarks": {
            "rtx_3090_24gb_qwen32b_tok_per_sec": "Pending Hardware Validation (RTX 3090 not present on host)",
            "rtx_3090_24gb_whisper_large_v3_wer": "Pending Hardware Validation (RTX 3090 not present on host)",
            "rtx_3090_24gb_vision_llm_latency": "Pending Hardware Validation (RTX 3090 not present on host)",
        },
    }
    return report


def main() -> None:
    report = run_all_benchmarks()
    out_path = REPO_ROOT / "benchmarks" / "latest_benchmark.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
