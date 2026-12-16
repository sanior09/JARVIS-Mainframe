"""
jarvis_core/integrations/smart_home_client.py
─────────────────────────────────────────────────────────────────────────────
Fault-Domain Isolated Home Assistant / Raspberry Pi 5 Client (Phase F — Section 16).

Safety & Isolation Invariants (Section 16):
- Home Assistant OS on Raspberry Pi 5 runs in an isolated fault domain so basic
  home automation continues working even when J.A.R.V.I.S. Mainframe is offline.
- Starts with read-only monitoring + low-risk device actions (`light`, `fan`, `media_player`, `scene`).
- STRICTLY PROHIBITS autonomous LLM control of physical-safety domains
  (`lock`, `alarm_control_panel`, `cover`, `garage`, `valve`, `siren`, `security`)
  without explicit `human_confirmed=True`.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import requests

logger = logging.getLogger("JARVIS.SmartHome")

LOW_RISK_DOMAINS: Set[str] = {"light", "fan", "media_player", "scene", "climate", "switch"}
PHYSICAL_SAFETY_DOMAINS: Set[str] = {
    "lock",
    "alarm_control_panel",
    "cover",
    "garage",
    "valve",
    "siren",
    "security",
    "water_heater",
}


class SmartHomeFaultDomainClient:
    """
    Fault-isolated Home Assistant REST/WebSocket client with physical-safety gating.
    """

    FAULT_DOMAIN_ISOLATED = True

    def __init__(
        self,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        read_only_mode: bool = False,
        timeout_sec: float = 4.0,
        http_get: Optional[Callable[..., Any]] = None,
        http_post: Optional[Callable[..., Any]] = None,
    ) -> None:
        raw_url = base_url if base_url is not None else (os.getenv("HOME_ASSISTANT_URL") or os.getenv("HA_URL") or "")
        raw_tok = token if token is not None else (os.getenv("HOME_ASSISTANT_TOKEN") or os.getenv("HA_TOKEN") or "")
        self.base_url = raw_url.strip().rstrip("/")
        self._token = raw_tok.strip()
        self.read_only_mode = bool(read_only_mode)
        self.timeout_sec = max(1.0, float(timeout_sec))
        self._http_get = http_get or requests.get
        self._http_post = http_post or requests.post
        self._last_connected_ok: Optional[bool] = None
        self._last_check_ts: float = 0.0

    @property
    def websocket_url(self) -> Optional[str]:
        if not self.base_url:
            return None
        if self.base_url.startswith("https://"):
            return "wss://" + self.base_url[8:] + "/api/websocket"
        if self.base_url.startswith("http://"):
            return "ws://" + self.base_url[7:] + "/api/websocket"
        return None

    def is_configured(self) -> bool:
        return bool(self.base_url and self._token)

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    def check_connection(self) -> Dict[str, Any]:
        """Monitor HA availability cleanly without throwing into Mainframe callers."""
        self._last_check_ts = time.time()
        if not self.is_configured():
            self._last_connected_ok = False
            return {"ok": False, "configured": False, "detail": "HOME_ASSISTANT_URL or TOKEN not configured"}
        try:
            resp = self._http_get(f"{self.base_url}/api/", headers=self._headers(), timeout=self.timeout_sec)
            ok = getattr(resp, "status_code", 0) == 200
            self._last_connected_ok = ok
            return {"ok": ok, "configured": True, "status_code": getattr(resp, "status_code", 0)}
        except Exception as exc:
            self._last_connected_ok = False
            return {"ok": False, "configured": True, "detail": str(exc)}

    def discover_devices(self, domain_filter: Optional[str] = None) -> Dict[str, Any]:
        """Read-only device discovery from Home Assistant `/api/states`."""
        if not self.is_configured():
            return {"ok": False, "devices": [], "error": "not_configured"}
        try:
            resp = self._http_get(f"{self.base_url}/api/states", headers=self._headers(), timeout=self.timeout_sec)
            if getattr(resp, "status_code", 0) != 200:
                return {"ok": False, "devices": [], "error": f"HTTP {getattr(resp, 'status_code', 0)}"}
            states = resp.json()
            devices: List[Dict[str, Any]] = []
            for st in states:
                eid = str(st.get("entity_id", ""))
                dom = eid.split(".", 1)[0] if "." in eid else ""
                if domain_filter and dom != domain_filter:
                    continue
                devices.append(
                    {
                        "entity_id": eid,
                        "domain": dom,
                        "state": st.get("state"),
                        "friendly_name": (st.get("attributes") or {}).get("friendly_name", eid),
                        "physical_safety_restricted": dom in PHYSICAL_SAFETY_DOMAINS,
                    }
                )
            return {"ok": True, "count": len(devices), "devices": devices}
        except Exception as exc:
            return {"ok": False, "devices": [], "error": str(exc)}

    def read_sensor(self, entity_id: str) -> Dict[str, Any]:
        """Read a single Home Assistant entity/sensor state."""
        if not self.is_configured():
            return {"ok": False, "error": "not_configured"}
        try:
            resp = self._http_get(f"{self.base_url}/api/states/{entity_id}", headers=self._headers(), timeout=self.timeout_sec)
            if getattr(resp, "status_code", 0) != 200:
                return {"ok": False, "error": f"HTTP {getattr(resp, 'status_code', 0)}"}
            data = resp.json()
            return {"ok": True, "entity_id": entity_id, "state": data.get("state"), "attributes": data.get("attributes", {})}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def validate_service_call(
        self,
        domain: str,
        service: str,
        *,
        initiated_by_llm: bool = True,
        human_confirmed: bool = False,
    ) -> Tuple[bool, str]:
        """
        Physical Safety Gate:
        - Blocks all mutations in `read_only_mode`.
        - Strictly blocks autonomous LLM control of `PHYSICAL_SAFETY_DOMAINS` without human confirmation.
        """
        dom = domain.strip().lower()
        if self.read_only_mode:
            return (False, "blocked_read_only_mode")
        if dom in PHYSICAL_SAFETY_DOMAINS:
            if initiated_by_llm and not human_confirmed:
                return (False, f"blocked_physical_safety_domain:{dom} (requires explicit human confirmation)")
        if dom not in LOW_RISK_DOMAINS and not human_confirmed:
            return (False, f"blocked_unapproved_domain:{dom} (requires human confirmation)")
        return (True, "allowed")

    def call_service(
        self,
        domain: str,
        service: str,
        entity_id: str,
        extra_data: Optional[Dict[str, Any]] = None,
        *,
        initiated_by_llm: bool = True,
        human_confirmed: bool = False,
    ) -> Dict[str, Any]:
        allowed, reason = self.validate_service_call(
            domain, service, initiated_by_llm=initiated_by_llm, human_confirmed=human_confirmed
        )
        if not allowed:
            logger.warning(f"[SmartHome] Blocked {domain}.{service} on {entity_id}: {reason}")
            return {"ok": False, "blocked": True, "reason": reason}
        if not self.is_configured():
            return {"ok": False, "error": "not_configured"}
        payload = {"entity_id": entity_id}
        if extra_data:
            payload.update(extra_data)
        try:
            resp = self._http_post(
                f"{self.base_url}/api/services/{domain}/{service}",
                headers=self._headers(),
                json=payload,
                timeout=self.timeout_sec,
            )
            ok = 200 <= getattr(resp, "status_code", 0) < 300
            return {"ok": ok, "status_code": getattr(resp, "status_code", 0)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
