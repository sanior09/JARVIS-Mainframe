"""
jarvis_core/providers/__init__.py
─────────────────────────────────────────────────────────────────────────────
Exports Unified Model Provider primitives and a default configured singleton
`IntelligentRouterEngine` containing all 7 providers from MASTER_DIRECTIVE Section 5.
"""

from __future__ import annotations

import threading
from typing import Optional

from jarvis_core.providers.adapters import (
    CustomLocalProvider,
    GeminiProvider,
    GroqProvider,
    JarvisCoreSLMProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    RemoteAIServerProvider,
)
from jarvis_core.providers.base import (
    BaseModelProvider,
    ProviderCapabilities,
    ProviderCancelledError,
    ProviderHealth,
    ProviderOverloadedError,
    ProviderRateLimitError,
    ProviderRequest,
)
from jarvis_core.providers.router_engine import (
    IntelligentRouterEngine,
    ProviderCircuitState,
)

_DEFAULT_ROUTER: Optional[IntelligentRouterEngine] = None
_ROUTER_LOCK = threading.Lock()


def build_default_router_engine() -> IntelligentRouterEngine:
    engine = IntelligentRouterEngine()
    engine.register_provider(GroqProvider())
    engine.register_provider(GeminiProvider())
    engine.register_provider(OllamaProvider())
    engine.register_provider(JarvisCoreSLMProvider())
    engine.register_provider(OpenAICompatibleProvider())
    engine.register_provider(CustomLocalProvider())
    engine.register_provider(RemoteAIServerProvider())
    return engine


def get_router_engine() -> IntelligentRouterEngine:
    global _DEFAULT_ROUTER
    with _ROUTER_LOCK:
        if _DEFAULT_ROUTER is None:
            _DEFAULT_ROUTER = build_default_router_engine()
        return _DEFAULT_ROUTER


__all__ = [
    "BaseModelProvider",
    "ProviderCapabilities",
    "ProviderCancelledError",
    "ProviderHealth",
    "ProviderOverloadedError",
    "ProviderRateLimitError",
    "ProviderRequest",
    "GroqProvider",
    "GeminiProvider",
    "OllamaProvider",
    "JarvisCoreSLMProvider",
    "OpenAICompatibleProvider",
    "CustomLocalProvider",
    "RemoteAIServerProvider",
    "IntelligentRouterEngine",
    "ProviderCircuitState",
    "build_default_router_engine",
    "get_router_engine",
]
