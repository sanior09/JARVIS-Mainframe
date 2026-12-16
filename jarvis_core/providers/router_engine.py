"""
jarvis_core/providers/router_engine.py
─────────────────────────────────────────────────────────────────────────────
Intelligent AI Router Engine (Phase B — Section 5).

Provides:
- Unified Provider Registry & Capability Discovery
- Multi-factor Intelligent Routing (complexity, capabilities, RAM/VRAM via
  DynamicHardwareGovernor, CPU/GPU pressure, latency EWMA, rate limits,
  cost budget, privacy boundary)
- Per-provider Thread-Safe Circuit Breaker
- Bounded Retry with Exponential Backoff (never retries infinitely)
- Bounded Concurrency Limit & Request Queue
- Strict Local-to-Cloud Privacy Boundary enforcement
"""

from __future__ import annotations

import logging
import os
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from jarvis_core.hardware_governor import (
    DynamicHardwareGovernor,
    HardwareProfile,
    PressureState,
    get_hardware_governor,
)
from jarvis_core.providers.base import (
    BaseModelProvider,
    ProviderCancelledError,
    ProviderHealth,
    ProviderOverloadedError,
    ProviderRateLimitError,
    ProviderRequest,
)

logger = logging.getLogger("JARVIS.IntelligentRouter")


@dataclass
class ProviderCircuitState:
    failure_threshold: int = 3
    recovery_timeout_sec: float = 30.0
    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    failure_count: int = 0
    last_failure_ts: float = 0.0
    rate_limited_until: float = 0.0
    ewma_latency_ms: Optional[float] = None
    success_count: int = 0
    total_failures: int = 0

    def is_available(self, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.time()
        if t < self.rate_limited_until:
            return False
        if self.state == "OPEN":
            if (t - self.last_failure_ts) >= self.recovery_timeout_sec:
                self.state = "HALF_OPEN"
                return True
            return False
        return True

    def record_success(self, latency_ms: float) -> None:
        self.state = "CLOSED"
        self.failure_count = 0
        self.success_count += 1
        if self.ewma_latency_ms is None:
            self.ewma_latency_ms = round(latency_ms, 2)
        else:
            self.ewma_latency_ms = round(0.7 * self.ewma_latency_ms + 0.3 * latency_ms, 2)

    def record_failure(self, now: Optional[float] = None, rate_limit_sec: Optional[float] = None) -> None:
        t = now if now is not None else time.time()
        self.failure_count += 1
        self.total_failures += 1
        self.last_failure_ts = t
        if rate_limit_sec is not None:
            self.rate_limited_until = max(self.rate_limited_until, t + rate_limit_sec)
        if self.state == "HALF_OPEN" or self.failure_count >= self.failure_threshold:
            self.state = "OPEN"


class IntelligentRouterEngine:
    """
    Production multi-provider routing engine with bounded retry, circuit breakers,
    concurrency control, hardware-aware scoring, and strict privacy guardrails.
    """

    MAX_HARD_RETRIES = 3  # Non-negotiable upper bound (MASTER_DIRECTIVE Section 5: never infinite retry)

    def __init__(
        self,
        governor: Optional[DynamicHardwareGovernor] = None,
        max_concurrent_requests: int = 6,
        max_queue_depth: int = 16,
        max_retries_per_provider: int = 2,
        base_backoff_sec: float = 0.25,
        sleep_fn: Optional[Callable[[float], None]] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._providers: Dict[str, BaseModelProvider] = {}
        self._circuits: Dict[str, ProviderCircuitState] = {}
        self._health_cache: Dict[str, ProviderHealth] = {}
        self._governor = governor or get_hardware_governor()

        self._max_concurrent = max(1, int(max_concurrent_requests))
        self._max_queue_depth = max(1, int(max_queue_depth))
        self._semaphore = threading.Semaphore(self._max_concurrent)
        self._in_flight = 0
        self._queued = 0

        self._max_retries = min(self.MAX_HARD_RETRIES, max(0, int(max_retries_per_provider)))
        self._base_backoff_sec = max(0.01, float(base_backoff_sec))
        self._sleep = sleep_fn or time.sleep

    def register_provider(
        self,
        provider: BaseModelProvider,
        failure_threshold: int = 3,
        recovery_timeout_sec: float = 30.0,
    ) -> None:
        with self._lock:
            self._providers[provider.name] = provider
            self._circuits[provider.name] = ProviderCircuitState(
                failure_threshold=failure_threshold,
                recovery_timeout_sec=recovery_timeout_sec,
            )

    def get_provider(self, name: str) -> Optional[BaseModelProvider]:
        with self._lock:
            return self._providers.get(name)

    def list_providers(self) -> List[str]:
        with self._lock:
            return list(self._providers.keys())

    def discover_capabilities(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {
                name: {
                    "configured": prov.is_configured(),
                    "capabilities": prov.capabilities().to_dict(),
                }
                for name, prov in self._providers.items()
            }

    def check_provider_health(self, name: str, timeout_sec: float = 2.0) -> Optional[ProviderHealth]:
        prov = self.get_provider(name)
        if prov is None:
            return None
        health = prov.health_check(timeout_sec=timeout_sec)
        with self._lock:
            self._health_cache[name] = health
        return health

    def _allow_local_to_cloud_failover(self) -> bool:
        return os.getenv("ALLOW_LOCAL_TO_CLOUD_FAILOVER", "false").lower() in ("true", "1", "yes")

    def select_candidates(self, request: ProviderRequest) -> List[BaseModelProvider]:
        """
        Rank eligible providers using multi-factor scoring:
        1) Hard filters: configured, capabilities (vision/tools/structured),
           cost budget, strict privacy boundary, circuit availability, OOM guard.
        2) Soft scoring: preferred_provider, hardware profile strategy,
           complexity tier, EWMA latency, failure history.
        """
        now = time.time()
        snap = self._governor.sample_hardware(include_network=False)
        policy = self._governor.get_policy(snap)
        pressure = self._governor.pressure_state

        preferred = (request.preferred_provider or "").strip().lower()
        preferred_is_local = False
        with self._lock:
            if preferred in self._providers:
                preferred_is_local = self._providers[preferred].capabilities().is_local
            providers_snapshot = list(self._providers.items())
            circuits_snapshot = dict(self._circuits)

        enforce_local_only = request.privacy_local_only or (
            preferred_is_local and not self._allow_local_to_cloud_failover()
        )

        scored: List[Tuple[float, BaseModelProvider]] = []
        for name, prov in providers_snapshot:
            if not prov.is_configured():
                continue
            caps = prov.capabilities()

            # Hard capability & privacy constraints
            if enforce_local_only and not caps.is_local:
                continue
            if request.require_vision and not caps.vision:
                continue
            if request.require_tools and not caps.tool_calling:
                continue
            if request.require_structured and not caps.structured_output:
                continue
            if caps.cost_tier > request.cost_budget_tier:
                continue

            circuit = circuits_snapshot[name]
            if not circuit.is_available(now):
                continue

            # OOM Guard for local models with known RAM/VRAM footprint
            if caps.is_local and caps.estimated_ram_mb > 0:
                if not self._governor.can_allocate(caps.estimated_ram_mb, kind="ram", snapshot=snap):
                    # Allow only if strictly local-only and no other option exists; penalize heavily
                    if not enforce_local_only:
                        continue
            if caps.is_local and caps.estimated_vram_mb > 0:
                if not self._governor.can_allocate(caps.estimated_vram_mb, kind="vram", snapshot=snap):
                    if not enforce_local_only:
                        continue

            score = 50.0
            if name == preferred:
                score += 100.0

            # Hardware profile strategy alignment
            if policy.ai_strategy == "cloud_first":
                score += 20.0 if not caps.is_local else -10.0
            elif policy.ai_strategy == "local_first":
                score += 25.0 if caps.is_local else -5.0
            else:  # hybrid
                if request.complexity_tier <= 1 and caps.is_local:
                    score += 15.0
                elif request.complexity_tier >= 3 and not caps.is_local:
                    score += 15.0

            # Under elevated/critical pressure, prefer off-device cloud when privacy allows
            if pressure in (PressureState.ELEVATED, PressureState.CRITICAL) and not enforce_local_only:
                if caps.is_local and caps.estimated_ram_mb > 0:
                    score -= 35.0
                else:
                    score += 15.0

            # Complexity vs context length fit
            if request.complexity_tier >= 3 and caps.context_length >= 32768:
                score += 10.0
            if request.complexity_tier >= 2 and caps.context_length < 2048:
                score -= 20.0

            # Latency EWMA penalty (prefer faster healthy providers)
            if circuit.ewma_latency_ms is not None:
                score -= min(25.0, circuit.ewma_latency_ms / 400.0)

            # Cost preference tiebreaker
            score -= caps.cost_tier * 2.0
            scored.append((score, prov))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [prov for _, prov in scored]

    def _call_with_bounded_retry(self, provider: BaseModelProvider, request: ProviderRequest) -> Dict[str, Any]:
        last_exc: Optional[Exception] = None
        for attempt in range(self._max_retries + 1):
            request.check_cancelled()
            t0 = time.perf_counter()
            try:
                result = provider.generate(request)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                with self._lock:
                    self._circuits[provider.name].record_success(latency_ms)
                if isinstance(result, dict):
                    result.setdefault("provider", provider.name)
                    result.setdefault("latency_ms", round(latency_ms, 2))
                return result
            except ProviderCancelledError:
                raise
            except ProviderRateLimitError as exc:
                last_exc = exc
                with self._lock:
                    self._circuits[provider.name].record_failure(rate_limit_sec=exc.retry_after_sec)
                # Rate limited -> failover immediately to next provider rather than blocking
                raise
            except Exception as exc:
                last_exc = exc
                is_last = attempt >= self._max_retries
                if is_last:
                    with self._lock:
                        self._circuits[provider.name].record_failure()
                    raise
                delay = self._base_backoff_sec * (2 ** attempt) + random.uniform(0.0, 0.05)
                self._sleep(delay)
        raise RuntimeError(f"Provider '{provider.name}' failed: {last_exc}")

    def route(self, request: ProviderRequest) -> Dict[str, Any]:
        """
        Execute request through bounded concurrency queue, multi-factor routing,
        bounded retry, and privacy-safe automatic failover.
        """
        request.check_cancelled()
        with self._lock:
            if self._queued >= self._max_queue_depth:
                raise ProviderOverloadedError(
                    f"AI router queue full ({self._queued}/{self._max_queue_depth})."
                )
            self._queued += 1

        acquired = False
        try:
            acquired = self._semaphore.acquire(timeout=max(0.5, request.timeout_sec))
            if not acquired:
                raise ProviderOverloadedError("Timed out waiting for AI router concurrency slot.")
            with self._lock:
                self._queued = max(0, self._queued - 1)
                self._in_flight += 1

            candidates = self.select_candidates(request)
            if not candidates:
                return {
                    "error_message": "No eligible AI providers available under current capability, hardware, or privacy constraints."
                }

            errors: List[str] = []
            for prov in candidates:
                request.check_cancelled()
                try:
                    return self._call_with_bounded_retry(prov, request)
                except ProviderCancelledError:
                    raise
                except Exception as exc:
                    errors.append(f"{prov.name}: {exc}")
                    logger.warning(f"[IntelligentRouter] Failover from '{prov.name}': {exc}")

            return {"error_message": f"All eligible AI providers failed: {'; '.join(errors)}"}
        finally:
            if acquired:
                with self._lock:
                    self._in_flight = max(0, self._in_flight - 1)
                self._semaphore.release()
            else:
                with self._lock:
                    self._queued = max(0, self._queued - 1)

    def get_provider_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "in_flight": self._in_flight,
                "queued": self._queued,
                "max_concurrent": self._max_concurrent,
                "max_queue_depth": self._max_queue_depth,
                "providers": {
                    name: {
                        "configured": prov.is_configured(),
                        "capabilities": prov.capabilities().to_dict(),
                        "circuit": {
                            "state": self._circuits[name].state,
                            "failure_count": self._circuits[name].failure_count,
                            "success_count": self._circuits[name].success_count,
                            "ewma_latency_ms": self._circuits[name].ewma_latency_ms,
                            "rate_limited": time.time() < self._circuits[name].rate_limited_until,
                        },
                        "last_health": self._health_cache[name].to_dict() if name in self._health_cache else None,
                    }
                    for name, prov in self._providers.items()
                },
            }
