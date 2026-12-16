"""
jarvis_core/providers/adapters.py
─────────────────────────────────────────────────────────────────────────────
Concrete Unified Model Provider Adapters for all 7 targets in MASTER_DIRECTIVE Section 5:
  1. GroqProvider
  2. GeminiProvider
  3. OllamaProvider
  4. JarvisCoreSLMProvider
  5. OpenAICompatibleProvider
  6. CustomLocalProvider
  7. RemoteAIServerProvider
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional

import requests

from jarvis_core.providers.base import (
    BaseModelProvider,
    ProviderCapabilities,
    ProviderHealth,
    ProviderRateLimitError,
    ProviderRequest,
)

logger = logging.getLogger("JARVIS.Providers")


def _extract_last_user_text(messages: List[Dict[str, Any]]) -> str:
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            content = m.get("content", "")
            if isinstance(content, list):
                return " ".join(x.get("text", "") for x in content if isinstance(x, dict)).strip()
            return str(content).strip()
    return ""


class GroqProvider(BaseModelProvider):
    name = "groq"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=True,
            structured_output=True,
            vision=True,
            context_length=131072,
            cancellation=True,
            health_check=True,
            is_local=False,
            cost_tier=1,
        )

    def is_configured(self) -> bool:
        return bool(os.getenv("GROQ_API_KEY", "").strip())

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        if not self.is_configured():
            return ProviderHealth(provider=self.name, healthy=False, detail="GROQ_API_KEY not configured")
        return ProviderHealth(provider=self.name, healthy=True, latency_ms=0.0, detail="API key configured")

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        from jarvis_core.ai_router import call_groq_model

        res = call_groq_model(
            request.messages,
            tools=request.tools,
            model=request.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
        )
        if isinstance(res, dict) and res.get("error_message"):
            err = str(res["error_message"])
            if "429" in err or "rate limit" in err.lower():
                raise ProviderRateLimitError(err)
            raise RuntimeError(err)
        return res


class GeminiProvider(BaseModelProvider):
    name = "gemini"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=True,
            structured_output=True,
            vision=True,
            context_length=1048576,
            cancellation=True,
            health_check=True,
            is_local=False,
            cost_tier=1,
        )

    def is_configured(self) -> bool:
        return bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip())

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        if not self.is_configured():
            return ProviderHealth(provider=self.name, healthy=False, detail="GEMINI_API_KEY not configured")
        return ProviderHealth(provider=self.name, healthy=True, latency_ms=0.0, detail="API key configured")

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        from jarvis_core.ai_router import call_gemini_fallback

        res = call_gemini_fallback(request.messages, tools=request.tools)
        if isinstance(res, dict) and res.get("error_message"):
            err = str(res["error_message"])
            if "429" in err or "quota" in err.lower():
                raise ProviderRateLimitError(err)
            raise RuntimeError(err)
        return res


class OllamaProvider(BaseModelProvider):
    name = "ollama"

    def __init__(self, base_url: Optional[str] = None, default_model: Optional[str] = None) -> None:
        self._base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")).rstrip("/")
        self._default_model = default_model

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=True,
            structured_output=True,
            vision=False,
            context_length=8192,
            cancellation=True,
            health_check=True,
            is_local=True,
            cost_tier=0,
            estimated_ram_mb=2048.0,
            estimated_vram_mb=0.0,
        )

    def is_configured(self) -> bool:
        return bool(self._base_url)

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        t0 = time.perf_counter()
        try:
            resp = requests.get(f"{self._base_url}/api/tags", timeout=timeout_sec)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code == 200:
                models = [m.get("name", "") for m in resp.json().get("models", []) if isinstance(m, dict)]
                return ProviderHealth(
                    provider=self.name,
                    healthy=True,
                    latency_ms=latency_ms,
                    detail=f"{len(models)} models available",
                    discovered_models=models,
                )
            return ProviderHealth(
                provider=self.name,
                healthy=False,
                latency_ms=latency_ms,
                detail=f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            return ProviderHealth(provider=self.name, healthy=False, detail=str(exc))

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        from jarvis_core.ai_router import call_ollama_fallback

        target = request.model or self._default_model or os.getenv("OLLAMA_MODEL", "qwen-uncensored")
        res = call_ollama_fallback(request.messages, tools=request.tools, model=target)
        if isinstance(res, dict) and res.get("error_message"):
            raise ConnectionError(res["error_message"])
        return res


class JarvisCoreSLMProvider(BaseModelProvider):
    name = "jarviscore"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=False,
            tool_calling=False,
            structured_output=False,
            vision=False,
            context_length=1024,
            cancellation=True,
            health_check=True,
            is_local=True,
            cost_tier=0,
            estimated_ram_mb=512.0,
            estimated_vram_mb=0.0,
        )

    def is_configured(self) -> bool:
        try:
            from modules.jarvis_slm_bridge import get_jarviscore_bridge

            return get_jarviscore_bridge() is not None
        except Exception:
            return False

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        try:
            from modules.jarvis_slm_bridge import get_jarviscore_bridge

            bridge = get_jarviscore_bridge()
            ready = bool(bridge and getattr(bridge, "is_ready", lambda: True)())
            return ProviderHealth(provider=self.name, healthy=ready, detail="ready" if ready else "not ready")
        except Exception as exc:
            return ProviderHealth(provider=self.name, healthy=False, detail=str(exc))

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        from modules.jarvis_slm_bridge import get_jarviscore_bridge

        bridge = get_jarviscore_bridge()
        target_persona = "jarvis"
        if request.model and ":" in request.model and request.model.lower().startswith("jarviscore:"):
            target_persona = request.model.split(":", 1)[1].strip().lower() or "jarvis"
        prompt_text = _extract_last_user_text(request.messages) or "สวัสดี"
        res = bridge.generate_persona_response(persona=target_persona, prompt=prompt_text, max_new_tokens=64)
        if not res.get("ok"):
            raise ConnectionError(res.get("error", "JarvisCore SLM failed"))
        content = str(res.get("content", "")).strip()
        thought = str(res.get("thought", "")).strip()
        if thought:
            content = f"[Thoughts: {thought}]\n{content}" if content else thought
        return {"content": content or "[JarvisCore SLM: Empty output]", "tool_calls": []}


class OpenAICompatibleProvider(BaseModelProvider):
    """Unified adapter for any OpenAI-compatible chat/completions API."""

    name = "openai_compatible"

    def __init__(
        self,
        name: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        default_model: Optional[str] = None,
        is_local: bool = False,
        cost_tier: int = 2,
    ) -> None:
        if name:
            self.name = name
        self._base_url = (base_url if base_url is not None else os.getenv("OPENAI_COMPAT_BASE_URL", "")).rstrip("/")
        self._api_key = api_key if api_key is not None else os.getenv("OPENAI_COMPAT_API_KEY", os.getenv("OPENAI_API_KEY", ""))
        self._default_model = default_model or os.getenv("OPENAI_COMPAT_MODEL", "gpt-4o-mini")
        self._is_local = is_local
        self._cost_tier = cost_tier

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=True,
            structured_output=True,
            vision=True,
            context_length=128000,
            cancellation=True,
            health_check=True,
            is_local=self._is_local,
            cost_tier=self._cost_tier,
        )

    def is_configured(self) -> bool:
        return bool(self._base_url and (self._is_local or self._api_key))

    def health_check(self, timeout_sec: float = 2.0) -> ProviderHealth:
        if not self.is_configured():
            return ProviderHealth(provider=self.name, healthy=False, detail="Endpoint or API key not configured")
        t0 = time.perf_counter()
        try:
            headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
            resp = requests.get(f"{self._base_url}/models", headers=headers, timeout=timeout_sec)
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            if resp.status_code == 200:
                data = resp.json().get("data", [])
                models = [m.get("id", "") for m in data if isinstance(m, dict)]
                return ProviderHealth(
                    provider=self.name,
                    healthy=True,
                    latency_ms=latency_ms,
                    detail=f"{len(models)} models discovered",
                    discovered_models=models[:20],
                )
            return ProviderHealth(provider=self.name, healthy=False, latency_ms=latency_ms, detail=f"HTTP {resp.status_code}")
        except Exception as exc:
            return ProviderHealth(provider=self.name, healthy=False, detail=str(exc))

    def generate(self, request: ProviderRequest) -> Dict[str, Any]:
        request.check_cancelled()
        if not self.is_configured():
            raise RuntimeError(f"Provider '{self.name}' is not configured.")
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: Dict[str, Any] = {
            "model": request.model or self._default_model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.tools:
            payload["tools"] = request.tools
        resp = requests.post(
            f"{self._base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=request.timeout_sec,
        )
        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "15") or "15")
            raise ProviderRateLimitError(f"{self.name} rate limited (HTTP 429)", retry_after_sec=retry_after)
        resp.raise_for_status()
        data = resp.json()
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        return {
            "content": msg.get("content") or "",
            "tool_calls": msg.get("tool_calls") or [],
            "provider": self.name,
        }


class CustomLocalProvider(OpenAICompatibleProvider):
    """Adapter for custom local OpenAI-compatible engines (llama.cpp server, vLLM, LM Studio)."""

    name = "custom_local"

    def __init__(self, base_url: Optional[str] = None, default_model: Optional[str] = None) -> None:
        super().__init__(
            name="custom_local",
            base_url=base_url if base_url is not None else os.getenv("CUSTOM_LOCAL_LLM_URL", ""),
            api_key=os.getenv("CUSTOM_LOCAL_LLM_KEY", ""),
            default_model=default_model or os.getenv("CUSTOM_LOCAL_LLM_MODEL", "local-model"),
            is_local=True,
            cost_tier=0,
        )


class RemoteAIServerProvider(OpenAICompatibleProvider):
    """Adapter for dedicated remote AI server (e.g., Future 9U Mainframe RTX 3090 server)."""

    name = "remote_ai_server"

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None, default_model: Optional[str] = None) -> None:
        super().__init__(
            name="remote_ai_server",
            base_url=base_url if base_url is not None else os.getenv("REMOTE_AI_SERVER_URL", ""),
            api_key=api_key if api_key is not None else os.getenv("REMOTE_AI_SERVER_TOKEN", ""),
            default_model=default_model or os.getenv("REMOTE_AI_SERVER_MODEL", "qwen2.5-14b-instruct"),
            is_local=True,  # Owned private LAN/VPN mainframe server
            cost_tier=0,
        )

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            streaming=True,
            tool_calling=True,
            structured_output=True,
            vision=True,
            context_length=32768,
            cancellation=True,
            health_check=True,
            is_local=True,
            cost_tier=0,
            estimated_ram_mb=0.0,
            estimated_vram_mb=0.0,
        )
