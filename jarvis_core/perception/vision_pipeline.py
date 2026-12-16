"""
jarvis_core/perception/vision_pipeline.py
─────────────────────────────────────────────────────────────────────────────
Event-Driven Computer Vision Pipeline with User Consent, Duplicate Frame Gate,
Adaptive Resolution, and Bounded Vision Request Queue (Phase D — Section 13).

Honesty & Privacy Constraints (Section 13):
- Screen/camera capture requires explicit user consent, exposes a visible active
  indicator, and supports instant emergency stop.
- Separates Lightweight Event CV (duplicate/change gate) from Semantic Vision LLM
  so GPU/API quota is never wasted sending every frame to a multimodal LLM.
- NEVER claims 60 FPS semantic LLM vision.
"""

from __future__ import annotations

import hashlib
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, Optional, Tuple

from jarvis_core.event_bus import get_event_bus
from jarvis_core.hardware_governor import HardwareProfile, get_hardware_governor

ADAPTIVE_RESOLUTIONS: Dict[HardwareProfile, Tuple[int, int]] = {
    HardwareProfile.LOW_RESOURCE: (640, 360),
    HardwareProfile.BALANCED: (1280, 720),
    HardwareProfile.MAINFRAME: (1920, 1080),
}


@dataclass
class VisionRequest:
    request_id: str
    mode: str  # "on_demand_screenshot" | "image_analysis" | "ocr" | "ui_understanding" | "event_trigger"
    frame_hash: str
    resolution: Tuple[int, int]
    timestamp: float = field(default_factory=time.time)
    prompt: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class EventDrivenVisionPipeline:
    """
    Lightweight event-gated vision controller that filters duplicate frames,
    enforces user consent + emergency stop, adapts resolution to HardwareProfile,
    and bounds the multimodal LLM queue.
    """

    SUPPORTS_60FPS_LLM_SEMANTIC_VISION = False

    def __init__(
        self,
        max_queue_size: int = 8,
        min_frame_interval_sec: float = 1.0,
    ) -> None:
        self._lock = threading.RLock()
        self._user_consented = False
        self._capture_active = False
        self._last_frame_hash: Optional[str] = None
        self._last_dispatch_ts: float = 0.0
        self._min_interval_sec = max(0.2, float(min_frame_interval_sec))
        self._queue: Deque[VisionRequest] = deque(maxlen=max(2, int(max_queue_size)))
        self._frames_seen = 0
        self._frames_dedup_skipped = 0
        self._frames_enqueued = 0

    def grant_consent(self) -> None:
        with self._lock:
            self._user_consented = True
        get_event_bus().publish("vision.consent", {"consented": True}, source="vision_pipeline")

    def revoke_consent_and_stop(self) -> int:
        """Immediate kill-switch: stops capture, revokes consent, clears pending frames."""
        with self._lock:
            self._user_consented = False
            self._capture_active = False
            dropped = len(self._queue)
            self._queue.clear()
        get_event_bus().publish(
            "vision.emergency_stop",
            {"capture_active": False, "consented": False, "dropped_requests": dropped},
            source="vision_pipeline",
        )
        return dropped

    @property
    def capture_active(self) -> bool:
        with self._lock:
            return self._capture_active and self._user_consented

    def adaptive_resolution(self, profile: Optional[HardwareProfile] = None) -> Tuple[int, int]:
        prof = profile or get_hardware_governor().get_profile()
        return ADAPTIVE_RESOLUTIONS.get(prof, (640, 360))

    @staticmethod
    def frame_digest(frame_bytes: bytes) -> str:
        return hashlib.sha256(frame_bytes).hexdigest()[:16]

    def submit_frame(
        self,
        frame_bytes: bytes,
        mode: str = "event_trigger",
        prompt: str = "",
        force_on_demand: bool = False,
        now: Optional[float] = None,
    ) -> Tuple[bool, str]:
        """
        Event-driven gate: rejects without user consent, skips duplicate frames and
        sub-interval bursts for continuous feeds, and enqueues changed frames cleanly.
        """
        t = now if now is not None else time.time()
        with self._lock:
            if not self._user_consented:
                return (False, "denied_no_user_consent")
            self._capture_active = True
            self._frames_seen += 1
            digest = self.frame_digest(frame_bytes)

            if not force_on_demand:
                if digest == self._last_frame_hash:
                    self._frames_dedup_skipped += 1
                    return (False, "skipped_duplicate_frame")
                if (t - self._last_dispatch_ts) < self._min_interval_sec:
                    self._frames_dedup_skipped += 1
                    return (False, "skipped_rate_sampled")

            if len(self._queue) >= (self._queue.maxlen or 8):
                return (False, "queue_full")

            req = VisionRequest(
                request_id=f"vis_{digest}_{int(t)}",
                mode=mode,
                frame_hash=digest,
                resolution=self.adaptive_resolution(),
                timestamp=t,
                prompt=prompt[:240],
            )
            self._queue.append(req)
            self._last_frame_hash = digest
            self._last_dispatch_ts = t
            self._frames_enqueued += 1
            return (True, req.request_id)

    def pop_next_request(self) -> Optional[VisionRequest]:
        with self._lock:
            return self._queue.popleft() if self._queue else None

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "user_consented": self._user_consented,
                "capture_active": self.capture_active,
                "adaptive_resolution": self.adaptive_resolution(),
                "queue_depth": len(self._queue),
                "queue_capacity": self._queue.maxlen,
                "frames_seen": self._frames_seen,
                "frames_dedup_skipped": self._frames_dedup_skipped,
                "frames_enqueued": self._frames_enqueued,
                "supports_60fps_llm_semantic_vision": self.SUPPORTS_60FPS_LLM_SEMANTIC_VISION,
            }
