"""
jarvis_core/perception/voice_pipeline.py
─────────────────────────────────────────────────────────────────────────────
Voice Processing Pipeline Architecture, Hardware-Aware Whisper Selection,
Latency/WER Telemetry & Mic Recording Control (Phase D — Section 12).

Honesty constraint (Section 12):
- NEVER guarantees 100% Thai STT accuracy or <200ms latency without real benchmarks.
- Exposes explicit microphone active indicator and instant user mute/cancel/barge-in control.
"""

from __future__ import annotations

import importlib.util
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional

from jarvis_core.event_bus import get_event_bus
from jarvis_core.hardware_governor import HardwareProfile, get_hardware_governor


@dataclass
class VoiceMetricsSample:
    stt_latency_ms: float
    time_to_first_token_ms: Optional[float] = None
    time_to_first_audio_ms: Optional[float] = None
    end_to_end_latency_ms: Optional[float] = None
    word_error_rate: Optional[float] = None
    backend: str = "unknown"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_word_error_rate(reference: str, hypothesis: str) -> float:
    """Standard Levenshtein word-level WER (0.0 = exact match, higher = more errors)."""
    ref_words = reference.strip().lower().split()
    hyp_words = hypothesis.strip().lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    m, n = len(ref_words), len(hyp_words)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev = dp[0]
        dp[0] = i
        for j in range(1, n + 1):
            temp = dp[j]
            cost = 0 if ref_words[i - 1] == hyp_words[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = temp
    return round(dp[n] / m, 4)


def select_whisper_profile(profile: Optional[HardwareProfile] = None) -> Dict[str, Any]:
    """Select appropriate Whisper model tier & backend for the detected hardware profile."""
    prof = profile or get_hardware_governor().get_profile()
    has_faster_whisper = importlib.util.find_spec("faster_whisper") is not None
    has_whisper = importlib.util.find_spec("whisper") is not None

    if prof == HardwareProfile.MAINFRAME:
        rec_model = "large-v3"
        compute_type = "float16"
        mode = "local_gpu"
    elif prof == HardwareProfile.BALANCED:
        rec_model = "small"
        compute_type = "int8_float16"
        mode = "hybrid"
    else:  # LOW_RESOURCE (e.g. Lenovo 8GB RAM / MX250 2GB)
        rec_model = "tiny"
        compute_type = "int8"
        mode = "cloud_preferred_local_tiny_fallback"

    return {
        "hardware_profile": prof.value,
        "recommended_whisper_model": rec_model,
        "compute_type": compute_type,
        "execution_mode": mode,
        "faster_whisper_installed": has_faster_whisper,
        "openai_whisper_installed": has_whisper,
        "accuracy_guarantee": None,  # Explicitly unguaranteed without measured WER benchmark
        "latency_guarantee_ms": None,
    }


class VoicePipelineController:
    """
    Controls microphone recording state, bounded audio queue, barge-in cancellation,
    and real voice pipeline latency/WER metrics.
    """

    def __init__(self, max_audio_queue: int = 32, max_metrics_history: int = 100) -> None:
        self._lock = threading.RLock()
        self._mic_active = False
        self._user_muted = False
        self._cancel_event = threading.Event()
        self._audio_queue: Deque[bytes] = deque(maxlen=max(4, int(max_audio_queue)))
        self._metrics: Deque[VoiceMetricsSample] = deque(maxlen=max(10, int(max_metrics_history)))

    @property
    def mic_active(self) -> bool:
        with self._lock:
            return self._mic_active and not self._user_muted

    @property
    def user_muted(self) -> bool:
        with self._lock:
            return self._user_muted

    def start_recording(self) -> bool:
        with self._lock:
            if self._user_muted:
                return False
            self._mic_active = True
            self._cancel_event.clear()
        get_event_bus().publish("voice.mic_state", {"mic_active": True, "muted": False}, source="voice_pipeline")
        return True

    def stop_recording(self) -> None:
        with self._lock:
            self._mic_active = False
        get_event_bus().publish("voice.mic_state", {"mic_active": False, "muted": self._user_muted}, source="voice_pipeline")

    def set_muted(self, muted: bool) -> None:
        with self._lock:
            self._user_muted = bool(muted)
            if self._user_muted:
                self._mic_active = False
        get_event_bus().publish(
            "voice.mic_state",
            {"mic_active": self.mic_active, "muted": self._user_muted},
            source="voice_pipeline",
        )

    def trigger_barge_in(
        self,
        redirect_goal: Optional[str] = None,
        reason: str = "voice_barge_in",
    ) -> int:
        """Immediately cancel in-flight TTS/generation and flush queued audio chunks."""
        with self._lock:
            self._cancel_event.set()
            dropped = len(self._audio_queue)
            self._audio_queue.clear()
        get_event_bus().publish(
            "voice.barge_in",
            {
                "dropped_chunks": dropped,
                "redirect_goal": redirect_goal,
                "reason": reason,
            },
            source="voice_pipeline",
        )
        return dropped

    def enqueue_audio_chunk(self, chunk: bytes) -> bool:
        with self._lock:
            if self._cancel_event.is_set() or not chunk:
                return False
            self._audio_queue.append(chunk)
            return True

    def pop_audio_chunk(self) -> Optional[bytes]:
        with self._lock:
            return self._audio_queue.popleft() if self._audio_queue else None

    def record_metrics(self, sample: VoiceMetricsSample) -> None:
        with self._lock:
            self._metrics.append(sample)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            recent = [m.to_dict() for m in list(self._metrics)[-5:]]
            avg_stt = (
                round(sum(m.stt_latency_ms for m in self._metrics) / len(self._metrics), 2)
                if self._metrics
                else None
            )
            return {
                "mic_active": self.mic_active,
                "user_muted": self._user_muted,
                "audio_queue_depth": len(self._audio_queue),
                "audio_queue_capacity": self._audio_queue.maxlen,
                "avg_stt_latency_ms": avg_stt,
                "recent_metrics": recent,
                "whisper_profile": select_whisper_profile(),
            }
