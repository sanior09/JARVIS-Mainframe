"""jarvis_core/channels — Channel-specific policies and adapters (Phase B)."""

from jarvis_core.channels.line_image_policy import (
    IMAGE_CACHE_TTL,
    IMAGE_FOLLOWUP_EXPLICIT_KEYWORDS,
    IMAGE_REFERENCE_HINTS,
    NON_IMAGE_QUERY_KEYWORDS,
    STRICT_NON_IMAGE_KEYWORDS,
    LineImageCache,
    should_use_image_cache,
    text_refers_to_missing_image,
)

__all__ = [
    "IMAGE_CACHE_TTL",
    "IMAGE_FOLLOWUP_EXPLICIT_KEYWORDS",
    "IMAGE_REFERENCE_HINTS",
    "NON_IMAGE_QUERY_KEYWORDS",
    "STRICT_NON_IMAGE_KEYWORDS",
    "LineImageCache",
    "should_use_image_cache",
    "text_refers_to_missing_image",
]
