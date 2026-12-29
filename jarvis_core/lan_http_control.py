"""
jarvis_core/lan_http_control.py
─────────────────────────────────────────────────────
Safe Outbound LAN HTTP Controller (ROSE-style direct device control).
Allows J.A.R.V.I.S. to push JSON/text commands to local hardware on the home LAN
(e.g. Busy Bar at 192.168.1.153, WLED, ESP32 HTTP servers, Home Assistant).

Security Guardrails (SSRF-hardened):
  - ONLY allows http:// or https:// targeting private RFC1918 IPv4 addresses
    (10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16).
  - Blocks public internet URLs, cloud metadata (169.254.169.254), loopback
    (127.0.0.1 / ::1), link-local, file://, and arbitrary hostnames.
  - Enforces bounded timeout (<= 10s) and response cap (<= 32 KB).
"""

from __future__ import annotations

import ipaddress
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("JARVIS.LANHttpControl")

ALLOWED_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE"})
MAX_TIMEOUT_SEC = 10.0
MAX_RESPONSE_BYTES = 32 * 1024

_RFC1918_NETWORKS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def validate_lan_url(url: str) -> Tuple[bool, str]:
    """Ensure URL strictly targets an RFC1918 private LAN IPv4 address."""
    raw = (url or "").strip()
    if not raw:
        return False, "Missing target URL"
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False, f"Blocked scheme '{parsed.scheme}': only http/https allowed"
    host = (parsed.hostname or "").strip()
    if not host:
        return False, "Missing host in URL"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False, f"Host '{host}' must be a literal private LAN IPv4 (e.g. 192.168.1.153)"
    if ip.version != 4:
        return False, "Only private LAN IPv4 addresses are allowed"
    if not any(ip in net for net in _RFC1918_NETWORKS):
        return False, f"Blocked non-LAN IP '{host}' (only 192.168.x.x / 10.x.x.x / 172.16-31.x.x allowed)"
    return True, raw


def send_lan_http_request(
    url: str,
    method: str = "POST",
    payload: Any = None,
    headers: Optional[Dict[str, str]] = None,
    token: Optional[str] = None,
    timeout_sec: float = 5.0,
) -> Dict[str, Any]:
    """Execute a validated local-LAN HTTP request and record telemetry."""
    from jarvis_core import reliability as _reliability
    from jarvis_core.research_wall import log_hud_activity

    ok, detail = validate_lan_url(url)
    if not ok:
        raise ValueError(detail)

    m = (method or "POST").strip().upper()
    if m not in ALLOWED_METHODS:
        raise ValueError(f"Unsupported HTTP method '{m}'")

    req_headers: Dict[str, str] = {"User-Agent": "JARVIS-LAN-Controller/1.0"}
    if headers:
        for k, v in headers.items():
            if isinstance(k, str) and isinstance(v, str):
                req_headers[k.strip()] = v.strip()
    if token:
        req_headers.setdefault("Authorization", f"Bearer {token.strip()}")

    body_bytes: Optional[bytes] = None
    if payload is not None and m != "GET":
        if isinstance(payload, (dict, list)):
            body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(payload, bytes):
            body_bytes = payload
        else:
            body_bytes = str(payload).encode("utf-8")
            req_headers.setdefault("Content-Type", "text/plain; charset=utf-8")

    bounded_timeout = max(0.5, min(MAX_TIMEOUT_SEC, float(timeout_sec)))
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(detail, data=body_bytes, headers=req_headers, method=m)
        with urllib.request.urlopen(req, timeout=bounded_timeout) as resp:  # nosec B310
            status_code = int(getattr(resp, "status", 200))
            raw_resp = resp.read(MAX_RESPONSE_BYTES).decode("utf-8", errors="replace")
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        _reliability.record_provider_ok("lan_http_control", latency_ms=lat_ms)
        log_hud_activity("LAN-HTTP", f"{m} {detail} -> HTTP {status_code} ({lat_ms}ms)")
        return {
            "status": "ok",
            "http_status": status_code,
            "method": m,
            "url": detail,
            "latency_ms": lat_ms,
            "response_body": raw_resp[:1000],
        }
    except urllib.error.HTTPError as he:
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        err_body = ""
        try:
            err_body = he.read(2048).decode("utf-8", errors="replace")
        except Exception:
            pass
        _reliability.record_provider_failure("lan_http_control", f"HTTP {he.code}", latency_ms=lat_ms)
        log_hud_activity("LAN-HTTP", f"{m} {detail} -> HTTP {he.code}")
        return {
            "status": "error",
            "http_status": int(he.code),
            "method": m,
            "url": detail,
            "latency_ms": lat_ms,
            "error": f"HTTP {he.code}: {he.reason}",
            "response_body": err_body[:500],
        }
    except Exception as exc:
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        _reliability.record_provider_failure("lan_http_control", exc, latency_ms=lat_ms)
        log_hud_activity("LAN-HTTP", f"{m} {detail} -> FAILED ({exc})")
        return {
            "status": "error",
            "http_status": 0,
            "method": m,
            "url": detail,
            "latency_ms": lat_ms,
            "error": str(exc),
            "response_body": "",
        }
