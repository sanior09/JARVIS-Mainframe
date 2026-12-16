"""
jarvis_core/gpu_scheduler.py
─────────────────────────────────────────────────────────────────────────────
GPU Resource Scheduler for Future RTX 3090 24GB & Multi-Workload VRAM Management
(Phase E — Section 20).

Features:
- Full Model Lifecycle: UNLOADED -> LOADING -> READY -> BUSY -> UNLOADING -> ERROR
- Priority-ordered scheduling for Local LLM, Vision Model, Whisper, Embeddings, Training
- Strict VRAM + KV-Cache / Context Budget accounting (never assumes Qwen 32B +
  Whisper Large-v3 + Vision LLM all fit simultaneously inside 24GB VRAM!)
- Automatic LRU eviction of idle lower-priority models + idle-timeout unloading
- CPU Fallback decision when VRAM is exhausted or GPU unavailable
- Training Maintenance Mode (evicts/blocks inference workloads while training runs)
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.GPUScheduler")


class ModelLifecycleState(str, Enum):
    UNLOADED = "UNLOADED"
    LOADING = "LOADING"
    READY = "READY"
    BUSY = "BUSY"
    UNLOADING = "UNLOADING"
    ERROR = "ERROR"


class WorkloadType(str, Enum):
    LOCAL_LLM = "local_llm"
    VISION_MODEL = "vision_model"
    WHISPER = "whisper"
    EMBEDDING_MODEL = "embedding_model"
    JARVISCORE_TRAINING = "jarviscore_training"


@dataclass
class GPUModelSlot:
    model_id: str
    workload_type: WorkloadType
    vram_weights_mb: float
    kv_cache_budget_mb: float = 0.0
    context_tokens: int = 4096
    priority: int = 50  # higher = more important to keep resident
    cpu_fallback_supported: bool = True
    idle_timeout_sec: float = 300.0
    state: ModelLifecycleState = ModelLifecycleState.UNLOADED
    running_on: str = "none"  # "gpu" | "cpu_fallback" | "none"
    last_used_ts: float = field(default_factory=time.time)
    last_error: Optional[str] = None

    @property
    def total_vram_mb(self) -> float:
        return round(self.vram_weights_mb + self.kv_cache_budget_mb, 1)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["workload_type"] = self.workload_type.value
        d["state"] = self.state.value
        d["total_vram_mb"] = self.total_vram_mb
        return d


class GPUResourceScheduler:
    """
    Deterministic VRAM scheduler with safety reserve, eviction, idle unloading,
    CPU fallback, and exclusive Training Maintenance Mode.
    """

    def __init__(
        self,
        total_vram_mb: float = 24576.0,  # e.g. RTX 3090 24GB (configurable for MX250 2048MB etc.)
        vram_safety_reserve_mb: float = 1536.0,
    ) -> None:
        self._lock = threading.RLock()
        self._total_vram_mb = max(0.0, float(total_vram_mb))
        self._safety_reserve_mb = max(0.0, float(vram_safety_reserve_mb))
        self._slots: Dict[str, GPUModelSlot] = {}
        self._training_maintenance_mode = False
        self._active_training_job: Optional[str] = None

    @property
    def usable_vram_mb(self) -> float:
        return max(0.0, round(self._total_vram_mb - self._safety_reserve_mb, 1))

    @property
    def allocated_vram_mb(self) -> float:
        with self._lock:
            return round(
                sum(
                    s.total_vram_mb
                    for s in self._slots.values()
                    if s.running_on == "gpu" and s.state in (ModelLifecycleState.LOADING, ModelLifecycleState.READY, ModelLifecycleState.BUSY)
                ),
                1,
            )

    @property
    def free_vram_mb(self) -> float:
        return max(0.0, round(self.usable_vram_mb - self.allocated_vram_mb, 1))

    def register_model(self, slot: GPUModelSlot) -> None:
        with self._lock:
            self._slots[slot.model_id] = slot

    def _evict_idle_for_space_locked(self, needed_mb: float, requester_priority: int, exclude_id: str) -> List[str]:
        """Evict idle GPU models with lowest priority / oldest last_used_ts until needed_mb is free."""
        evicted: List[str] = []
        candidates = [
            s
            for s in self._slots.values()
            if s.model_id != exclude_id
            and s.running_on == "gpu"
            and s.state == ModelLifecycleState.READY
            and s.priority <= requester_priority
        ]
        # Lowest priority first, then oldest last_used_ts (LRU)
        candidates.sort(key=lambda s: (s.priority, s.last_used_ts))

        for cand in candidates:
            if self.free_vram_mb >= needed_mb:
                break
            cand.state = ModelLifecycleState.UNLOADING
            cand.running_on = "none"
            cand.state = ModelLifecycleState.UNLOADED
            evicted.append(cand.model_id)
            logger.info(f"[GPUScheduler] Evicted idle model '{cand.model_id}' to reclaim {cand.total_vram_mb} MB VRAM.")
        return evicted

    def request_load(self, model_id: str, now: Optional[float] = None) -> Dict[str, Any]:
        """
        Attempt to load and mark a model READY on GPU.
        Evicts lower-priority idle models if needed, or routes to CPU fallback if VRAM is insufficient.
        """
        t = now if now is not None else time.time()
        with self._lock:
            slot = self._slots.get(model_id)
            if slot is None:
                return {"ok": False, "error": f"Unknown model_id '{model_id}'"}

            if self._training_maintenance_mode and slot.workload_type != WorkloadType.JARVISCORE_TRAINING:
                if slot.cpu_fallback_supported:
                    slot.state = ModelLifecycleState.READY
                    slot.running_on = "cpu_fallback"
                    slot.last_used_ts = t
                    return {
                        "ok": True,
                        "placement": "cpu_fallback",
                        "reason": "training_maintenance_mode_active",
                        "evicted": [],
                    }
                return {
                    "ok": False,
                    "placement": "rejected",
                    "error": "GPU locked in Training Maintenance Mode; CPU fallback unsupported.",
                }

            if slot.running_on == "gpu" and slot.state in (ModelLifecycleState.READY, ModelLifecycleState.BUSY):
                slot.last_used_ts = t
                return {"ok": True, "placement": "gpu", "evicted": [], "free_vram_mb": self.free_vram_mb}

            needed = slot.total_vram_mb
            evicted: List[str] = []
            if needed > self.usable_vram_mb:
                # Single model exceeds total usable GPU VRAM -> CPU fallback or reject
                if slot.cpu_fallback_supported:
                    slot.state = ModelLifecycleState.READY
                    slot.running_on = "cpu_fallback"
                    slot.last_used_ts = t
                    return {
                        "ok": True,
                        "placement": "cpu_fallback",
                        "reason": f"model_vram({needed}MB)_exceeds_usable_vram({self.usable_vram_mb}MB)",
                        "evicted": [],
                    }
                slot.state = ModelLifecycleState.ERROR
                slot.last_error = "Insufficient GPU VRAM"
                return {"ok": False, "placement": "rejected", "error": slot.last_error}

            if self.free_vram_mb < needed:
                evicted = self._evict_idle_for_space_locked(needed, slot.priority, exclude_id=model_id)

            if self.free_vram_mb >= needed:
                slot.state = ModelLifecycleState.LOADING
                slot.running_on = "gpu"
                slot.state = ModelLifecycleState.READY
                slot.last_used_ts = t
                slot.last_error = None
                return {"ok": True, "placement": "gpu", "evicted": evicted, "free_vram_mb": self.free_vram_mb}

            # Busy higher-priority models hold the GPU -> CPU fallback if supported
            if slot.cpu_fallback_supported:
                slot.state = ModelLifecycleState.READY
                slot.running_on = "cpu_fallback"
                slot.last_used_ts = t
                return {
                    "ok": True,
                    "placement": "cpu_fallback",
                    "reason": "gpu_vram_occupied_by_busy_or_higher_priority_models",
                    "evicted": evicted,
                }
            return {
                "ok": False,
                "placement": "rejected",
                "error": f"Insufficient free VRAM ({self.free_vram_mb} MB < {needed} MB)",
            }

    def mark_busy(self, model_id: str, busy: bool = True, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.time()
        with self._lock:
            slot = self._slots.get(model_id)
            if not slot or slot.state == ModelLifecycleState.UNLOADED:
                return False
            slot.state = ModelLifecycleState.BUSY if busy else ModelLifecycleState.READY
            slot.last_used_ts = t
            return True

    def unload_model(self, model_id: str) -> bool:
        with self._lock:
            slot = self._slots.get(model_id)
            if not slot:
                return False
            slot.state = ModelLifecycleState.UNLOADING
            slot.running_on = "none"
            slot.state = ModelLifecycleState.UNLOADED
            return True

    def sweep_idle_models(self, now: Optional[float] = None) -> List[str]:
        """Unload GPU models whose idle duration exceeds their idle_timeout_sec."""
        t = now if now is not None else time.time()
        unloaded: List[str] = []
        with self._lock:
            for slot in self._slots.values():
                if (
                    slot.running_on == "gpu"
                    and slot.state == ModelLifecycleState.READY
                    and (t - slot.last_used_ts) >= slot.idle_timeout_sec
                ):
                    slot.state = ModelLifecycleState.UNLOADING
                    slot.running_on = "none"
                    slot.state = ModelLifecycleState.UNLOADED
                    unloaded.append(slot.model_id)
        return unloaded

    def enter_training_maintenance_mode(self, job_name: str) -> Dict[str, Any]:
        """Unload all idle inference workloads on GPU to isolate VRAM for training."""
        with self._lock:
            busy_inference = [
                s.model_id
                for s in self._slots.values()
                if s.running_on == "gpu" and s.state == ModelLifecycleState.BUSY and s.workload_type != WorkloadType.JARVISCORE_TRAINING
            ]
            if busy_inference:
                return {"ok": False, "error": f"Cannot enter training mode while inference models are BUSY: {busy_inference}"}

            evicted: List[str] = []
            for s in self._slots.values():
                if s.running_on == "gpu" and s.workload_type != WorkloadType.JARVISCORE_TRAINING:
                    s.state = ModelLifecycleState.UNLOADING
                    s.running_on = "none"
                    s.state = ModelLifecycleState.UNLOADED
                    evicted.append(s.model_id)
            self._training_maintenance_mode = True
            self._active_training_job = job_name
            return {
                "ok": True,
                "training_maintenance_mode": True,
                "job_name": job_name,
                "evicted_inference_models": evicted,
                "free_vram_mb": self.free_vram_mb,
            }

    def exit_training_maintenance_mode(self) -> None:
        with self._lock:
            self._training_maintenance_mode = False
            self._active_training_job = None

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "total_vram_mb": self._total_vram_mb,
                "safety_reserve_mb": self._safety_reserve_mb,
                "usable_vram_mb": self.usable_vram_mb,
                "allocated_vram_mb": self.allocated_vram_mb,
                "free_vram_mb": self.free_vram_mb,
                "training_maintenance_mode": self._training_maintenance_mode,
                "active_training_job": self._active_training_job,
                "models": {k: v.to_dict() for k, v in self._slots.items()},
            }
