"""jarvis_core/perception — Voice & Event-Driven Vision Pipelines (Phase D)."""

from jarvis_core.perception.vision_pipeline import EventDrivenVisionPipeline, VisionRequest
from jarvis_core.perception.voice_pipeline import (
    VoiceMetricsSample,
    VoicePipelineController,
    compute_word_error_rate,
    select_whisper_profile,
)

__all__ = [
    "EventDrivenVisionPipeline",
    "VisionRequest",
    "VoiceMetricsSample",
    "VoicePipelineController",
    "compute_word_error_rate",
    "select_whisper_profile",
]
