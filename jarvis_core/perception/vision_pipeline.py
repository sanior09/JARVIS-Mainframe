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


@dataclass
class StreamFrame:
    frame_bytes: bytes
    timestamp: float
    digest: str
    motion_score: float
    resolution: Tuple[int, int]


class ContinuousStreamObserver:
    """
    Temporal video/screen stream observer that maintains a rolling ring buffer
    of frames with motion scoring, enabling video-like multi-frame sequence
    analysis instead of isolated single-screenshot guesses.
    """

    PROFILE_SAMPLE_INTERVAL: Dict[HardwareProfile, float] = {
        HardwareProfile.LOW_RESOURCE: 0.75,
        HardwareProfile.BALANCED: 0.40,
        HardwareProfile.MAINFRAME: 0.20,
    }

    def __init__(
        self,
        max_buffer_frames: int = 6,
        motion_threshold: float = 0.015,
    ) -> None:
        self._lock = threading.RLock()
        self._buffer: Deque[StreamFrame] = deque(maxlen=max(2, int(max_buffer_frames)))
        self._motion_threshold = max(0.0, float(motion_threshold))
        self._total_sampled = 0
        self._motion_events = 0

    @staticmethod
    def compute_motion_score(prev_bytes: Optional[bytes], curr_bytes: bytes) -> float:
        """Fast lightweight byte-sample difference ratio in [0.0, 1.0]."""
        if not prev_bytes or not curr_bytes:
            return 1.0
        if prev_bytes == curr_bytes:
            return 0.0
        # Sample up to 2048 evenly spaced bytes for O(1) latency
        min_len = min(len(prev_bytes), len(curr_bytes))
        step = max(1, min_len // 2048)
        diffs = 0
        samples = 0
        for i in range(0, min_len, step):
            samples += 1
            if prev_bytes[i] != curr_bytes[i]:
                diffs += 1
        len_penalty = abs(len(prev_bytes) - len(curr_bytes)) / max(len(prev_bytes), len(curr_bytes), 1)
        byte_ratio = diffs / max(1, samples)
        return round(min(1.0, max(byte_ratio, len_penalty)), 4)

    def recommended_interval_sec(self, profile: Optional[HardwareProfile] = None) -> float:
        prof = profile or get_hardware_governor().get_profile()
        return self.PROFILE_SAMPLE_INTERVAL.get(prof, 0.75)

    def push_frame(
        self,
        frame_bytes: bytes,
        resolution: Optional[Tuple[int, int]] = None,
        timestamp: Optional[float] = None,
        force_keep_static: bool = False,
    ) -> Tuple[bool, float]:
        """
        Records a sampled frame into the temporal ring buffer.
        Returns (kept, motion_score).
        """
        t = timestamp if timestamp is not None else time.time()
        res = resolution or ADAPTIVE_RESOLUTIONS.get(get_hardware_governor().get_profile(), (640, 360))
        digest = EventDrivenVisionPipeline.frame_digest(frame_bytes)
        with self._lock:
            self._total_sampled += 1
            prev_bytes = self._buffer[-1].frame_bytes if self._buffer else None
            score = self.compute_motion_score(prev_bytes, frame_bytes)
            if not force_keep_static and self._buffer and score < self._motion_threshold:
                return (False, score)
            if score >= self._motion_threshold:
                self._motion_events += 1
            self._buffer.append(
                StreamFrame(
                    frame_bytes=frame_bytes,
                    timestamp=t,
                    digest=digest,
                    motion_score=score,
                    resolution=res,
                )
            )
            return (True, score)

    def get_temporal_window(self, max_frames: int = 4) -> list[StreamFrame]:
        with self._lock:
            if not self._buffer:
                return []
            frames = list(self._buffer)
            return frames[-max(1, int(max_frames)):]

    def capture_live_window(
        self,
        duration_sec: float = 2.0,
        sample_interval_sec: Optional[float] = None,
        grab_fn: Optional[Any] = None,
        stop_check: Optional[Any] = None,
    ) -> list[StreamFrame]:
        """
        Samples a continuous mini-stream of frames over `duration_sec` so J.A.R.V.I.S.
        observes motion/changes over time instead of a single frozen screenshot.
        """
        import io
        interval = sample_interval_sec or self.recommended_interval_sec()
        interval = max(0.15, float(interval))
        target_res = ADAPTIVE_RESOLUTIONS.get(get_hardware_governor().get_profile(), (640, 360))
        if grab_fn is None:
            from PIL import ImageGrab
            grab_fn = ImageGrab.grab

        deadline = time.monotonic() + max(0.2, float(duration_sec))
        while True:
            if stop_check is not None and stop_check():
                break
            img = grab_fn()
            if img is not None:
                resized = img.resize(target_res)
                buf = io.BytesIO()
                resized.save(buf, format="JPEG", quality=75)
                self.push_frame(buf.getvalue(), resolution=target_res, force_keep_static=(len(self._buffer) == 0))
            if time.monotonic() >= deadline:
                break
            time.sleep(min(interval, max(0.0, deadline - time.monotonic())))
        return self.get_temporal_window(max_frames=4)

    @staticmethod
    def build_multiframe_prompt(goal_or_question: str, window: list[StreamFrame]) -> str:
        if not window:
            return goal_or_question
        t0 = window[0].timestamp
        timeline = ", ".join(
            f"Frame {idx + 1} (t+{max(0.0, f.timestamp - t0):.2f}s, motion={f.motion_score:.2f})"
            for idx, f in enumerate(window)
        )
        return (
            f"You are J.A.R.V.I.S. analyzing a CONTINUOUS SCREEN/VIDEO STREAM ({len(window)} chronological frames: {timeline}).\n"
            f"Observe what is changing, moving, loading, or happening across time from Frame 1 to Frame {len(window)} — "
            f"do NOT treat this as a single isolated screenshot.\n"
            f"User goal / question: {goal_or_question}"
        )

    @staticmethod
    def build_filmstrip_image(window: list[StreamFrame]):
        """Stitches chronological frames into a labeled horizontal contact sheet."""
        import io
        from PIL import Image, ImageDraw

        if not window:
            return None
        imgs = [Image.open(io.BytesIO(f.frame_bytes)).convert("RGB") for f in window]
        w, h = imgs[0].size
        strip = Image.new("RGB", (w * len(imgs), h), (15, 20, 28))
        draw = ImageDraw.Draw(strip)
        t0 = window[0].timestamp
        for i, (im, sf) in enumerate(zip(imgs, window)):
            if im.size != (w, h):
                im = im.resize((w, h))
            strip.paste(im, (i * w, 0))
            label = f"F{i + 1} t+{max(0.0, sf.timestamp - t0):.1f}s"
            draw.rectangle([i * w + 4, 4, i * w + 140, 24], fill=(0, 0, 0))
            draw.text((i * w + 8, 7), label, fill=(0, 229, 255))
        return strip

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "buffered_frames": len(self._buffer),
                "buffer_capacity": self._buffer.maxlen,
                "total_sampled": self._total_sampled,
                "motion_events": self._motion_events,
                "recommended_interval_sec": self.recommended_interval_sec(),
            }
