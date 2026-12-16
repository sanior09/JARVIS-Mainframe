"""
jarvis_core/security/http_guard.py
─────────────────────────────────────────────────────────────────────────────
Extracted HTTP Authentication, CORS/CSRF Protection, and Safe File-Path Guard
(Phase B — Section 4: Security Management).
"""

from __future__ import annotations

import logging
import os
from typing import Any, Iterable, Optional, Set, Tuple

logger = logging.getLogger("JARVIS.Security.HttpGuard")

DEFAULT_ALLOWED_CORS_ORIGINS: Tuple[str, ...] = (
    "http://127.0.0.1:5050",
    "http://localhost:5050",
    "http://127.0.0.1:3000",
    "http://localhost:3000",
    "http://127.0.0.1:8081",
    "http://localhost:8081",
    "null",
)

ALLOWED_ALERT_IMAGE_EXTENSIONS: Set[str] = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
PUBLIC_EXEMPT_ENDPOINTS: Set[Optional[str]] = {"index", "favicon", "static", "line_callback", None}


def get_allowed_cors_origins() -> Tuple[str, ...]:
    extra = [o.strip() for o in os.getenv("JARVIS_CORS_ORIGINS", "").split(",") if o.strip()]
    return tuple(dict.fromkeys(list(DEFAULT_ALLOWED_CORS_ORIGINS) + extra))


def evaluate_http_request_auth(
    path: str,
    endpoint: Optional[str],
    headers: Any,
    remote_addr: Optional[str],
    allowed_origins: Optional[Iterable[str]] = None,
) -> Optional[Tuple[int, str]]:
    """
    Evaluate whether an inbound HTTP request is authorized.
    Returns None if allowed, or (status_code, error_message) if rejected.
    """
    norm_path = path or ""
    if (
        endpoint in PUBLIC_EXEMPT_ENDPOINTS
        or norm_path.startswith("/static")
        or norm_path == "/callback"
    ):
        return None

    # Normalize headers case-insensitively (Werkzeug title-cases header names like X-Jarvis-Token)
    headers_ci = {str(k).lower(): v for k, v in dict(headers).items()} if headers else {}

    origins_set = set(allowed_origins) if allowed_origins is not None else set(get_allowed_cors_origins())
    origin = (headers_ci.get("origin") or "").strip()
    if origin and origin not in origins_set:
        logger.warning(f"[SECURITY] Blocked untrusted cross-origin request ({origin}) to {norm_path}")
        return (403, "Forbidden Cross-Origin Request")

    auth_hdr = (headers_ci.get("authorization") or "").strip()
    bearer_tok = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    client_token = (headers_ci.get("x-jarvis-token") or bearer_tok).strip()
    server_token = (os.getenv("JARVIS_API_TOKEN") or "").strip()

    if server_token and client_token and client_token == server_token:
        return None

    is_proxied = bool(
        headers_ci.get("x-forwarded-for")
        or headers_ci.get("x-forwarded-host")
        or headers_ci.get("cf-connecting-ip")
    )
    require_local_auth = os.getenv("JARVIS_REQUIRE_LOCAL_AUTH", "false").lower() in ("true", "1", "yes")
    remote_ip = remote_addr or ""

    if not is_proxied and not require_local_auth:
        if remote_ip in ("127.0.0.1", "::1", "localhost") or remote_ip.startswith("192.168."):
            return None

    logger.warning(f"[SECURITY] Unauthorized access attempt to {norm_path} from {remote_ip} (proxied={is_proxied})")
    return (401, "Unauthorized Access")


def is_safe_alert_image_path(image_path: str, allowed_roots: Iterable[str]) -> bool:
    """Verify image_path is an existing allowed image file inside permitted directories."""
    if not image_path or not isinstance(image_path, str):
        return False
    try:
        real_target = os.path.realpath(image_path)
        ext = os.path.splitext(real_target)[1].lower()
        if ext not in ALLOWED_ALERT_IMAGE_EXTENSIONS:
            return False
        if not os.path.isfile(real_target):
            return False
        for root in allowed_roots:
            if not root:
                continue
            real_root = os.path.realpath(root)
            if os.path.commonpath([real_target, real_root]) == real_root:
                return True
        return False
    except (OSError, ValueError):
        return False
