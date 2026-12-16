"""
jarvis_core/providers/base.py
─────────────────────────────────────────────────────────────────────────────
Unified Model Provider Interface & Capability Discovery primitives (Phase B — Section 5).
"""

from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Iterator, List, Optional


class ProviderCancelledError(RuntimeError):
    """Raised when a provider request is cancelled via cancel_event."""


class ProviderOverloadedError(RuntimeError):
    """Raised when the router's bounded concurrency queue is full."""


class ProviderRateLimitError(RuntimeError):
    """Raised when a provider reports HTTP 429 / quota exhaustion."""

    def __init__(self, message: str, retry_after_sec: float = 15.0) -> None:
        super().__init__(message)
        self.retry_after_sec = max(1.0, float(retry_after_sec))


@dataclass(frozen=True)
class ProviderCapabilities:
    text_generation: bool = True
    streaming: bool = False
    tool_calling: bool = False
    structured_output: bool = False
    vision: bool = False
    context_length: int = 8192
    cancellation: bool = True
    health_check: bool = True
    is_local: bool = False
    cost_tier: int = 1  # 0=free local, 1=low cloud, 2=medium, 3=high
    estimated_ram_mb: float = 0.0
    estimated_vram_mb: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderHealth:
    provider: str
    healthy: bool
    latency_ms: Optional[float] = None
    checked_at: float = field(default_factory=time.time)
    detail: str = ""
    discovered_models: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ProviderRequest:
    messages: List[Dict[str, Any]]
    tools: Optional[List[Any]] = None
    model: Optional[str] = None
    temperature: float = 0.6
    max_tokens: int = 1024
    timeout_sec: float = 30.0
    require_vision: bool = False
    require_tools: bool = False
    require_structured: bool = False
    privacy_local_only: bool = False
    complexity_tier: int = 2
    cost_budget_tier: int = 3
    preferred_provider: Optional[str] = None
    cancel_event: Optional[threading.Event] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def check_cancelled(self) -> None:
        if self.cancel_event is not None and self.cancel_event.is_set():
            raise ProviderCancelledError("Provider request cancelled by caller.")


class BaseModelProvider(ABC):
    """Unified interface for all Cloud, Local, Custom, and Remote AI providers."""

    name: str = "base"

    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Declare real capabilities supported by this provider."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required credentials/endpoints exist for this provider."""

    @abstractmethod
    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        """Perform lightweight real availability check."""

    @abstractmethod
    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        """Execute a synchronous completion request and return unified response dict."""

    def stream(self, request: ProviderRequest) -> Iterator[str]:
        """Optional token streaming generator (default falls back to single chunk)."""
        request.check_cancelled()
        result = self.generate(request)
        content = result.get("content") if isinstance(result, dict) else ""
        if content:
            yield str(content)
