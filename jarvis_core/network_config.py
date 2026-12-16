"""
jarvis_core/network_config.py
─────────────────────────────────────────────────────────────────────────────
Environment-based Client-Server Configuration & Schema Validator (Phase E — Sections 14 & 22).

Supports 3 deployment modes without hardcoding `localhost`:
  - STANDALONE   (current Lenovo desktop mode)
  - LOCAL_SERVER (dedicated LAN/9U server mode exposing API/WebSocket)
  - REMOTE_CLIENT (thin client on Lenovo/Gaming PC/Mobile pointing to Server URL)
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse


class DeploymentMode(str, Enum):
    STANDALONE = "standalone"
    LOCAL_SERVER = "local_server"
    REMOTE_CLIENT = "remote_client"


def _is_valid_http_url(url: str) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https", "ws", "wss") and bool(parsed.netloc)


@dataclass(frozen=True)
class JarvisRuntimeConfig:
    deployment_mode: DeploymentMode
    server_host: str
    server_port: int
    server_base_url: str
    ollama_base_url: str
    remote_ai_server_url: str
    home_assistant_url: str
    require_api_token: bool
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls, env: Optional[Dict[str, str]] = None) -> "JarvisRuntimeConfig":
        src = env if env is not None else os.environ
        raw_mode = src.get("JARVIS_DEPLOYMENT_MODE", "standalone").strip().lower()
        mode = DeploymentMode(raw_mode) if raw_mode in ("standalone", "local_server", "remote_client") else DeploymentMode.STANDALONE

        host = src.get("JARVIS_SERVER_HOST", "127.0.0.1").strip() or "127.0.0.1"
        port = int(src.get("JARVIS_SERVER_PORT", "5050").strip() or "5050")
        base_url = src.get("JARVIS_SERVER_URL", f"http://{host}:{port}").strip().rstrip("/")
        ollama_url = src.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        remote_ai_url = src.get("REMOTE_AI_SERVER_URL", "").strip().rstrip("/")
        ha_url = (src.get("HOME_ASSISTANT_URL") or src.get("HA_URL") or "").strip().rstrip("/")

        require_token = (
            mode in (DeploymentMode.LOCAL_SERVER, DeploymentMode.REMOTE_CLIENT)
            or src.get("JARVIS_REQUIRE_LOCAL_AUTH", "false").strip().lower() in ("true", "1", "yes")
        )
        raw_cors = src.get("JARVIS_CORS_ORIGINS", f"http://{host}:{port}")
        cors = tuple(o.strip() for o in raw_cors.split(",") if o.strip())

        return cls(
            deployment_mode=mode,
            server_host=host,
            server_port=port,
            server_base_url=base_url,
            ollama_base_url=ollama_url,
            remote_ai_server_url=remote_ai_url,
            home_assistant_url=ha_url,
            require_api_token=require_token,
            cors_origins=cors,
        )

    def validate(self) -> List[str]:
        """Validate schema invariants; returns list of validation error strings (empty = valid)."""
        errors: List[str] = []
        if not (1 <= self.server_port <= 65535):
            errors.append(f"Invalid server_port: {self.server_port}")
        if not _is_valid_http_url(self.server_base_url):
            errors.append(f"Invalid server_base_url: {self.server_base_url}")
        if self.ollama_base_url and not _is_valid_http_url(self.ollama_base_url):
            errors.append(f"Invalid ollama_base_url: {self.ollama_base_url}")
        if self.remote_ai_server_url and not _is_valid_http_url(self.remote_ai_server_url):
            errors.append(f"Invalid remote_ai_server_url: {self.remote_ai_server_url}")
        if self.home_assistant_url and not _is_valid_http_url(self.home_assistant_url):
            errors.append(f"Invalid home_assistant_url: {self.home_assistant_url}")
        if self.deployment_mode == DeploymentMode.REMOTE_CLIENT and self.server_host in ("0.0.0.0", ""):
            errors.append("REMOTE_CLIENT requires a concrete JARVIS_SERVER_URL pointing to the server.")
        if self.deployment_mode == DeploymentMode.LOCAL_SERVER and not self.require_api_token:
            errors.append("LOCAL_SERVER mode must enforce API token authentication.")
        return errors

    def endpoint(self, path: str) -> str:
        clean = path if path.startswith("/") else f"/{path}"
        return f"{self.server_base_url}{clean}"

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["deployment_mode"] = self.deployment_mode.value
        return d
