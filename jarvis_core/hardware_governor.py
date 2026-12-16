"""
jarvis_core/hardware_governor.py
─────────────────────────────────────────────────────────────────────────────
Dynamic Hardware Capability Governor for J.A.R.V.I.S. (Phase B — Section 6).

Replaces static hardcoded RAM thresholds with dynamic hardware detection,
three adaptive profiles (LOW_RESOURCE / BALANCED / MAINFRAME), hysteresis-based
pressure state transitions, thread-safe RAM/VRAM memory reservation, OOM guard,
and pressure-eviction callbacks.

Honesty constraint (MASTER_DIRECTIVE Section 6):
- Never fabricates sensor telemetry (returns None when CPU/GPU sensors are
  unavailable on the host OS).
- Explicitly reports thermal_control_supported=False and
  cpu_pinning_supported=False until hardware-verified implementations exist.
"""

from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple

import psutil

logger = logging.getLogger("JARVIS.HardwareGovernor")


class HardwareProfile(str, Enum):
    LOW_RESOURCE = "LOW_RESOURCE"
    BALANCED = "BALANCED"
    MAINFRAME = "MAINFRAME"


class PressureState(str, Enum):
    NORMAL = "NORMAL"
    ELEVATED = "ELEVATED"
    CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class ProfilePolicy:
    profile: HardwareProfile
    ai_strategy: str  # "cloud_first" | "hybrid" | "local_first"
    max_background_workers: int
    max_loaded_models: int
    lazy_loading: bool
    enable_local_stt: bool
    enable_local_vision: bool
    enable_remote_services: bool
    max_vision_fps: float
    min_free_ram_reserve_mb: float
    min_free_vram_reserve_mb: float
    ram_enter_elevated_pct: float
    ram_exit_elevated_pct: float
    ram_enter_critical_pct: float
    ram_exit_critical_pct: float
    cpu_enter_critical_pct: float
    cpu_exit_critical_pct: float

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["profile"] = self.profile.value
        return d


PROFILE_POLICIES: Dict[HardwareProfile, ProfilePolicy] = {
    HardwareProfile.LOW_RESOURCE: ProfilePolicy(
        profile=HardwareProfile.LOW_RESOURCE,
        ai_strategy="cloud_first",
        max_background_workers=2,
        max_loaded_models=1,
        lazy_loading=True,
        enable_local_stt=False,
        enable_local_vision=False,
        enable_remote_services=False,
        max_vision_fps=1.0,
        min_free_ram_reserve_mb=1024.0,
        min_free_vram_reserve_mb=384.0,
        ram_enter_elevated_pct=78.0,
        ram_exit_elevated_pct=68.0,
        ram_enter_critical_pct=88.0,
        ram_exit_critical_pct=78.0,
        cpu_enter_critical_pct=92.0,
        cpu_exit_critical_pct=78.0,
    ),
    HardwareProfile.BALANCED: ProfilePolicy(
        profile=HardwareProfile.BALANCED,
        ai_strategy="hybrid",
        max_background_workers=4,
        max_loaded_models=2,
        lazy_loading=True,
        enable_local_stt=True,
        enable_local_vision=False,
        enable_remote_services=True,
        max_vision_fps=5.0,
        min_free_ram_reserve_mb=2048.0,
        min_free_vram_reserve_mb=768.0,
        ram_enter_elevated_pct=80.0,
        ram_exit_elevated_pct=70.0,
        ram_enter_critical_pct=90.0,
        ram_exit_critical_pct=80.0,
        cpu_enter_critical_pct=93.0,
        cpu_exit_critical_pct=80.0,
    ),
    HardwareProfile.MAINFRAME: ProfilePolicy(
        profile=HardwareProfile.MAINFRAME,
        ai_strategy="local_first",
        max_background_workers=12,
        max_loaded_models=4,
        lazy_loading=False,
        enable_local_stt=True,
        enable_local_vision=True,
        enable_remote_services=True,
        max_vision_fps=15.0,
        min_free_ram_reserve_mb=8192.0,
        min_free_vram_reserve_mb=2048.0,
        ram_enter_elevated_pct=82.0,
        ram_exit_elevated_pct=72.0,
        ram_enter_critical_pct=92.0,
        ram_exit_critical_pct=82.0,
        cpu_enter_critical_pct=95.0,
        cpu_exit_critical_pct=82.0,
    ),
}


@dataclass
class HardwareSnapshot:
    total_ram_mb: float
    available_ram_mb: float
    used_ram_mb: float
    ram_percent: float
    cpu_percent: float
    cpu_count_logical: int
    cpu_temp_c: Optional[float] = None
    gpu_name: Optional[str] = None
    gpu_util_percent: Optional[float] = None
    vram_total_mb: Optional[float] = None
    vram_available_mb: Optional[float] = None
    gpu_temp_c: Optional[float] = None
    storage_total_gb: Optional[float] = None
    storage_free_gb: Optional[float] = None
    storage_percent: Optional[float] = None
    network_latency_ms: Optional[float] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _probe_cpu_temp() -> Optional[float]:
    """Return real CPU temperature in Celsius if supported by OS/psutil, else None."""
    try:
        fn = getattr(psutil, "sensors_temperatures", None)
        if not callable(fn):
            return None
        temps = fn() or {}
        for key in ("coretemp", "k10temp", "cpu_thermal", "acpitz"):
            entries = temps.get(key)
            if entries:
                vals = [e.current for e in entries if getattr(e, "current", None) is not None]
                if vals:
                    return round(max(vals), 1)
    except Exception:
        pass
    return None


def _probe_nvidia_gpu() -> Tuple[Optional[str], Optional[float], Optional[float], Optional[float], Optional[float]]:
    """
    Safely probe NVIDIA GPU telemetry: (name, util_pct, vram_total_mb, vram_free_mb, temp_c).
    Uses pynvml when available, falls back to fast nvidia-smi CLI, and returns all-None if unavailable.
    """
    try:
        import pynvml  # type: ignore

        pynvml.nvmlInit()
        try:
            if pynvml.nvmlDeviceGetCount() > 0:
                handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                raw_name = pynvml.nvmlDeviceGetName(handle)
                name = raw_name.decode("utf-8", errors="ignore") if isinstance(raw_name, bytes) else str(raw_name)
                mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
                util = pynvml.nvmlDeviceGetUtilizationRates(handle)
                temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
                return (
                    name,
                    float(util.gpu),
                    round(mem.total / (1024 * 1024), 1),
                    round(mem.free / (1024 * 1024), 1),
                    float(temp),
                )
        finally:
            pynvml.nvmlShutdown()
    except Exception:
        pass

    smi = shutil.which("nvidia-smi")
    if not smi:
        return (None, None, None, None, None)

    try:
        out = subprocess.check_output(
            [
                smi,
                "--query-gpu=name,utilization.gpu,memory.total,memory.free,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=1.5,
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        if not out:
            return (None, None, None, None, None)
        first_line = out.splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        if len(parts) >= 5:
            def _to_float(val: str) -> Optional[float]:
                try:
                    return float(val)
                except ValueError:
                    return None

            return (
                parts[0] or None,
                _to_float(parts[1]),
                _to_float(parts[2]),
                _to_float(parts[3]),
                _to_float(parts[4]),
            )
    except Exception:
        pass

    return (None, None, None, None, None)


def _probe_network_latency(host: str = "1.1.1.1", port: int = 443, timeout: float = 0.8) -> Optional[float]:
    """Optional lightweight TCP connect latency probe in ms (returns None if offline/blocked)."""
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return round((time.perf_counter() - t0) * 1000.0, 2)
    except OSError:
        return None


def classify_hardware_profile(
    total_ram_mb: float,
    vram_total_mb: Optional[float] = None,
    override: Optional[str] = None,
) -> HardwareProfile:
    """
    Classify host into LOW_RESOURCE / BALANCED / MAINFRAME based on real hardware capacity.
    """
    env_override = override if override is not None else os.getenv("JARVIS_HARDWARE_PROFILE", "").strip().upper()
    if env_override in ("LOW_RESOURCE", "BALANCED", "MAINFRAME"):
        return HardwareProfile(env_override)

    vram = float(vram_total_mb or 0.0)
    if total_ram_mb >= 48_000.0 and vram >= 20_000.0:
        return HardwareProfile.MAINFRAME
    if total_ram_mb >= 14_000.0 or vram >= 6_000.0:
        return HardwareProfile.BALANCED
    return HardwareProfile.LOW_RESOURCE


class DynamicHardwareGovernor:
    """
    Adaptive resource governor with hysteresis, memory reservation ledger,
    OOM prevention, and pressure-triggered cache eviction callbacks.
    """

    thermal_control_supported: bool = False
    cpu_pinning_supported: bool = False

    def __init__(
        self,
        probe_fn: Optional[Callable[[bool], HardwareSnapshot]] = None,
        gpu_cache_ttl_sec: float = 15.0,
        storage_path: Optional[str] = None,
        profile_override: Optional[str] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._probe_fn = probe_fn
        self._gpu_cache_ttl_sec = max(1.0, float(gpu_cache_ttl_sec))
        self._storage_path = storage_path or os.path.abspath(os.sep)
        self._profile_override = profile_override

        self._gpu_cache: Tuple[float, Tuple[Optional[str], Optional[float], Optional[float], Optional[float], Optional[float]]] = (
            0.0,
            (None, None, None, None, None),
        )
        self._last_snapshot: Optional[HardwareSnapshot] = None
        self._pressure_state: PressureState = PressureState.NORMAL
        self._reservations_ram_mb: Dict[str, float] = {}
        self._reservations_vram_mb: Dict[str, float] = {}
        self._pressure_callbacks: Dict[str, Callable[[PressureState, HardwareSnapshot], None]] = {}

    def _collect_gpu_cached(self) -> Tuple[Optional[str], Optional[float], Optional[float], Optional[float], Optional[float]]:
        now = time.time()
        ts, cached = self._gpu_cache
        if ts > 0.0 and (now - ts) < self._gpu_cache_ttl_sec:
            return cached
        fresh = _probe_nvidia_gpu()
        self._gpu_cache = (now, fresh)
        return fresh

    def sample_hardware(self, include_network: bool = False) -> HardwareSnapshot:
        """Collect current hardware telemetry snapshot (never fabricates unavailable sensors)."""
        if self._probe_fn is not None:
            snap = self._probe_fn(include_network)
        else:
            mem = psutil.virtual_memory()
            cpu_pct = float(psutil.cpu_percent(interval=None))
            cpu_logical = int(psutil.cpu_count(logical=True) or 1)
            cpu_temp = _probe_cpu_temp()
            gpu_name, gpu_util, vram_total, vram_avail, gpu_temp = self._collect_gpu_cached()

            st_total = st_free = st_pct = None
            try:
                du = psutil.disk_usage(self._storage_path)
                st_total = round(du.total / (1024 ** 3), 2)
                st_free = round(du.free / (1024 ** 3), 2)
                st_pct = float(du.percent)
            except Exception:
                pass

            net_ms = _probe_network_latency() if include_network else None

            snap = HardwareSnapshot(
                total_ram_mb=round(mem.total / (1024 * 1024), 1),
                available_ram_mb=round(mem.available / (1024 * 1024), 1),
                used_ram_mb=round(mem.used / (1024 * 1024), 1),
                ram_percent=float(mem.percent),
                cpu_percent=cpu_pct,
                cpu_count_logical=cpu_logical,
                cpu_temp_c=cpu_temp,
                gpu_name=gpu_name,
                gpu_util_percent=gpu_util,
                vram_total_mb=vram_total,
                vram_available_mb=vram_avail,
                gpu_temp_c=gpu_temp,
                storage_total_gb=st_total,
                storage_free_gb=st_free,
                storage_percent=st_pct,
                network_latency_ms=net_ms,
                timestamp=time.time(),
            )

        with self._lock:
            self._last_snapshot = snap
            prev_state = self._pressure_state
            new_state = self._evaluate_pressure_with_hysteresis(snap, prev_state)
            self._pressure_state = new_state
            callbacks = list(self._pressure_callbacks.items()) if new_state != prev_state and new_state != PressureState.NORMAL else []

        for cb_name, cb in callbacks:
            try:
                cb(new_state, snap)
            except Exception as exc:
                logger.warning(f"[HardwareGovernor] Pressure callback '{cb_name}' failed: {exc}")

        return snap

    def get_profile(self, snapshot: Optional[HardwareSnapshot] = None) -> HardwareProfile:
        snap = snapshot or self._last_snapshot or self.sample_hardware(include_network=False)
        return classify_hardware_profile(
            total_ram_mb=snap.total_ram_mb,
            vram_total_mb=snap.vram_total_mb,
            override=self._profile_override,
        )

    def get_policy(self, snapshot: Optional[HardwareSnapshot] = None) -> ProfilePolicy:
        return PROFILE_POLICIES[self.get_profile(snapshot=snapshot)]

    @property
    def pressure_state(self) -> PressureState:
        with self._lock:
            return self._pressure_state

    def _evaluate_pressure_with_hysteresis(
        self,
        snap: HardwareSnapshot,
        current: PressureState,
    ) -> PressureState:
        """
        Separate enter/exit bands prevent rapid state flapping around thresholds.
        Also treats dangerously low free RAM (< min_free_ram_reserve_mb * 0.5) as CRITICAL.
        """
        policy = PROFILE_POLICIES[
            classify_hardware_profile(snap.total_ram_mb, snap.vram_total_mb, override=self._profile_override)
        ]
        ram_pct = snap.ram_percent
        cpu_pct = snap.cpu_percent
        low_free_critical = snap.available_ram_mb < (policy.min_free_ram_reserve_mb * 0.5)

        if current == PressureState.CRITICAL:
            if (
                ram_pct <= policy.ram_exit_critical_pct
                and cpu_pct <= policy.cpu_exit_critical_pct
                and not low_free_critical
            ):
                if ram_pct <= policy.ram_exit_elevated_pct:
                    return PressureState.NORMAL
                return PressureState.ELEVATED
            return PressureState.CRITICAL

        if current == PressureState.ELEVATED:
            if ram_pct >= policy.ram_enter_critical_pct or cpu_pct >= policy.cpu_enter_critical_pct or low_free_critical:
                return PressureState.CRITICAL
            if ram_pct <= policy.ram_exit_elevated_pct and cpu_pct <= policy.cpu_exit_critical_pct:
                return PressureState.NORMAL
            return PressureState.ELEVATED

        # current == NORMAL
        if ram_pct >= policy.ram_enter_critical_pct or cpu_pct >= policy.cpu_enter_critical_pct or low_free_critical:
            return PressureState.CRITICAL
        if ram_pct >= policy.ram_enter_elevated_pct:
            return PressureState.ELEVATED
        return PressureState.NORMAL

    # ── Memory Reservation & OOM Protection ──────────────────────────────────
    def get_reserved_mb(self, kind: str = "ram") -> float:
        with self._lock:
            table = self._reservations_vram_mb if kind.lower() == "vram" else self._reservations_ram_mb
            return round(sum(table.values()), 1)

    def can_allocate(
        self,
        estimated_mb: float,
        kind: str = "ram",
        snapshot: Optional[HardwareSnapshot] = None,
    ) -> bool:
        """OOM guard: checks free capacity minus safety reserve minus active reservations."""
        if estimated_mb <= 0:
            return True
        snap = snapshot or self.sample_hardware(include_network=False)
        policy = self.get_policy(snap)
        with self._lock:
            if kind.lower() == "vram":
                if snap.vram_available_mb is None:
                    return False
                reserved = sum(self._reservations_vram_mb.values())
                headroom = snap.vram_available_mb - reserved - policy.min_free_vram_reserve_mb
                return headroom >= estimated_mb
            reserved = sum(self._reservations_ram_mb.values())
            headroom = snap.available_ram_mb - reserved - policy.min_free_ram_reserve_mb
            return headroom >= estimated_mb

    def reserve_memory(
        self,
        owner: str,
        estimated_mb: float,
        kind: str = "ram",
        snapshot: Optional[HardwareSnapshot] = None,
    ) -> bool:
        """Atomically reserve RAM or VRAM if OOM guard permits."""
        if not owner or estimated_mb <= 0:
            return False
        snap = snapshot or self.sample_hardware(include_network=False)
        policy = self.get_policy(snap)
        with self._lock:
            table = self._reservations_vram_mb if kind.lower() == "vram" else self._reservations_ram_mb
            existing = table.get(owner, 0.0)
            delta = max(0.0, estimated_mb - existing)
            if kind.lower() == "vram":
                if snap.vram_available_mb is None:
                    return False
                headroom = snap.vram_available_mb - sum(table.values()) - policy.min_free_vram_reserve_mb
            else:
                headroom = snap.available_ram_mb - sum(table.values()) - policy.min_free_ram_reserve_mb
            if headroom < delta:
                logger.warning(
                    f"[HardwareGovernor] Denied {kind.upper()} reservation for '{owner}' "
                    f"({estimated_mb:.0f} MB requested, headroom={headroom:.0f} MB)."
                )
                return False
            table[owner] = float(estimated_mb)
            return True

    def release_memory(self, owner: str, kind: Optional[str] = None) -> None:
        with self._lock:
            if kind is None or kind.lower() == "ram":
                self._reservations_ram_mb.pop(owner, None)
            if kind is None or kind.lower() == "vram":
                self._reservations_vram_mb.pop(owner, None)

    def register_pressure_callback(
        self,
        name: str,
        callback: Callable[[PressureState, HardwareSnapshot], None],
    ) -> None:
        with self._lock:
            self._pressure_callbacks[name] = callback

    def unregister_pressure_callback(self, name: str) -> None:
        with self._lock:
            self._pressure_callbacks.pop(name, None)

    # ── Adaptive Recommendations ─────────────────────────────────────────────
    def recommended_worker_limit(self, snapshot: Optional[HardwareSnapshot] = None) -> int:
        snap = snapshot or self.sample_hardware(include_network=False)
        policy = self.get_policy(snap)
        state = self.pressure_state
        if state == PressureState.CRITICAL:
            return 1
        if state == PressureState.ELEVATED:
            return max(1, policy.max_background_workers // 2)
        return policy.max_background_workers

    def should_offload_to_cloud(self, snapshot: Optional[HardwareSnapshot] = None) -> bool:
        """
        True when system is under CRITICAL pressure or LOW_RESOURCE + ELEVATED pressure.
        (Does NOT override privacy boundaries — callers still enforce Local-only rules.)
        """
        snap = snapshot or self.sample_hardware(include_network=False)
        profile = self.get_profile(snap)
        state = self.pressure_state
        if state == PressureState.CRITICAL:
            return True
        if profile == HardwareProfile.LOW_RESOURCE and state == PressureState.ELEVATED:
            return True
        return False

    def get_health_report(self, include_network: bool = False) -> Dict[str, Any]:
        snap = self.sample_hardware(include_network=include_network)
        policy = self.get_policy(snap)
        return {
            "profile": policy.profile.value,
            "pressure_state": self.pressure_state.value,
            "is_critical": self.pressure_state == PressureState.CRITICAL,
            "cpu_percent": snap.cpu_percent,
            "ram_used_mb": snap.used_ram_mb,
            "ram_available_mb": snap.available_ram_mb,
            "ram_total_mb": snap.total_ram_mb,
            "ram_percent": snap.ram_percent,
            "reserved_ram_mb": self.get_reserved_mb("ram"),
            "reserved_vram_mb": self.get_reserved_mb("vram"),
            "recommended_workers": self.recommended_worker_limit(snap),
            "snapshot": snap.to_dict(),
            "policy": policy.to_dict(),
            "capabilities": {
                "thermal_control_supported": self.thermal_control_supported,
                "cpu_pinning_supported": self.cpu_pinning_supported,
            },
        }


_GLOBAL_GOVERNOR: Optional[DynamicHardwareGovernor] = None
_GOVERNOR_LOCK = threading.Lock()


def get_hardware_governor() -> DynamicHardwareGovernor:
    global _GLOBAL_GOVERNOR
    with _GOVERNOR_LOCK:
        if _GLOBAL_GOVERNOR is None:
            _GLOBAL_GOVERNOR = DynamicHardwareGovernor()
        return _GLOBAL_GOVERNOR
