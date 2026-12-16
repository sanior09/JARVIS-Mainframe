"""
jarvis_core/distributed/node_protocol.py
─────────────────────────────────────────────────────────────────────────────
Master-Satellite Node Protocol with Per-Device Credentials, Rotation,
Revocation, Heartbeat, Least-Privilege Allowlist & Audit Log (Phase F — Section 15).

Security invariants (Section 15):
- Per-device hashed credentials (never shared hardcoded tokens).
- Least-privilege allowlist by default; NEVER exposes Remote Shell / Arbitrary Code Execution to AI.
- Sensitive/state-impacting actions require explicit `user_confirmed=True`.
- Instant device revocation + secret-redacted audit trail.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

DEFAULT_ALLOWED_REMOTE_ACTIONS: Set[str] = {
    "ping",
    "get_status",
    "adjust_volume",
    "open_allowed_app",
    "media_control",
}

CONFIRMATION_REQUIRED_ACTIONS: Set[str] = {
    "lock_screen",
    "sleep_pc",
    "open_allowed_app",
    "close_allowed_app",
}

FORBIDDEN_REMOTE_ACTIONS: Set[str] = {
    "exec_shell",
    "exec_command",
    "run_shell",
    "arbitrary_code",
    "delete_files",
    "registry_edit",
}


def _hash_token(raw_token: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{raw_token}".encode("utf-8")).hexdigest()


@dataclass
class SatelliteDeviceRecord:
    device_id: str
    device_name: str
    owner_approved: bool
    token_salt: str
    token_hash: str
    allowed_actions: Set[str] = field(default_factory=lambda: set(DEFAULT_ALLOWED_REMOTE_ACTIONS))
    capabilities: List[str] = field(default_factory=list)
    revoked: bool = False
    registered_at: float = field(default_factory=time.time)
    last_heartbeat_ts: float = 0.0
    last_ip: str = ""

    def is_online(self, heartbeat_ttl_sec: float = 60.0, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.time()
        return (not self.revoked) and self.last_heartbeat_ts > 0 and (t - self.last_heartbeat_ts) <= heartbeat_ttl_sec

    def to_public_dict(self, now: Optional[float] = None) -> Dict[str, Any]:
        return {
            "device_id": self.device_id,
            "device_name": self.device_name,
            "owner_approved": self.owner_approved,
            "allowed_actions": sorted(self.allowed_actions),
            "capabilities": list(self.capabilities),
            "revoked": self.revoked,
            "online": self.is_online(now=now),
            "registered_at": self.registered_at,
            "last_heartbeat_ts": self.last_heartbeat_ts,
            "last_ip": self.last_ip,
        }


class DistributedNodeRegistry:
    """Thread-safe Master registry for authorized user Satellite Nodes."""

    def __init__(self, max_audit_entries: int = 500) -> None:
        self._lock = threading.RLock()
        self._devices: Dict[str, SatelliteDeviceRecord] = {}
        self._audit_log: Deque[Dict[str, Any]] = deque(maxlen=max(50, int(max_audit_entries)))

    def _audit(self, event: str, device_id: str, ok: bool, detail: str = "") -> None:
        self._audit_log.append(
            {
                "timestamp": time.time(),
                "event": event,
                "device_id": device_id,
                "ok": ok,
                "detail": detail[:240],
            }
        )

    def register_device(
        self,
        device_id: str,
        device_name: str,
        owner_approved: bool,
        allowed_actions: Optional[Set[str]] = None,
        capabilities: Optional[List[str]] = None,
    ) -> Tuple[SatelliteDeviceRecord, str]:
        """Register an owner-approved device and issue a one-time per-device secret token."""
        if not owner_approved:
            raise PermissionError("Cannot register a satellite device without explicit owner approval.")
        actions = set(allowed_actions) if allowed_actions is not None else set(DEFAULT_ALLOWED_REMOTE_ACTIONS)
        banned = actions & FORBIDDEN_REMOTE_ACTIONS
        if banned:
            raise PermissionError(f"Forbidden remote actions cannot be allowlisted: {sorted(banned)}")

        raw_token = f"jnode_{secrets.token_urlsafe(32)}"
        salt = secrets.token_hex(16)
        rec = SatelliteDeviceRecord(
            device_id=device_id,
            device_name=device_name,
            owner_approved=True,
            token_salt=salt,
            token_hash=_hash_token(raw_token, salt),
            allowed_actions=actions,
            capabilities=list(capabilities or []),
        )
        with self._lock:
            self._devices[device_id] = rec
            self._audit("device_registered", device_id, True, f"name={device_name}")
        return rec, raw_token

    def authenticate(self, device_id: str, raw_token: str) -> bool:
        with self._lock:
            rec = self._devices.get(device_id)
            if rec is None or rec.revoked or not rec.owner_approved or not raw_token:
                self._audit("auth_failed", device_id, False, "unknown_or_revoked")
                return False
            candidate = _hash_token(raw_token, rec.token_salt)
            valid = hmac.compare_digest(candidate, rec.token_hash)
            if not valid:
                self._audit("auth_failed", device_id, False, "bad_token")
            return valid

    def rotate_credential(self, device_id: str) -> str:
        with self._lock:
            rec = self._devices.get(device_id)
            if rec is None or rec.revoked:
                raise KeyError(f"Active device '{device_id}' not found.")
            new_token = f"jnode_{secrets.token_urlsafe(32)}"
            new_salt = secrets.token_hex(16)
            rec.token_salt = new_salt
            rec.token_hash = _hash_token(new_token, new_salt)
            self._audit("credential_rotated", device_id, True)
            return new_token

    def revoke_device(self, device_id: str, reason: str = "owner_revoked") -> bool:
        with self._lock:
            rec = self._devices.get(device_id)
            if rec is None:
                return False
            rec.revoked = True
            self._audit("device_revoked", device_id, True, reason)
            return True

    def record_heartbeat(
        self,
        device_id: str,
        raw_token: str,
        ip: str = "",
        capabilities: Optional[List[str]] = None,
        now: Optional[float] = None,
    ) -> bool:
        if not self.authenticate(device_id, raw_token):
            return False
        t = now if now is not None else time.time()
        with self._lock:
            rec = self._devices[device_id]
            rec.last_heartbeat_ts = t
            if ip:
                rec.last_ip = ip
            if capabilities is not None:
                rec.capabilities = list(capabilities)
        return True

    def authorize_action(
        self,
        device_id: str,
        raw_token: str,
        action: str,
        user_confirmed: bool = False,
    ) -> Tuple[bool, str]:
        """Enforce device auth, banned-shell block, per-device allowlist, and user confirmation."""
        if not self.authenticate(device_id, raw_token):
            return (False, "unauthorized_or_revoked_device")
        act = action.strip().lower()
        if act in FORBIDDEN_REMOTE_ACTIONS:
            with self._lock:
                self._audit("action_blocked_forbidden", device_id, False, act)
            return (False, f"forbidden_action:{act}")
        with self._lock:
            rec = self._devices[device_id]
            if act not in rec.allowed_actions:
                self._audit("action_denied_allowlist", device_id, False, act)
                return (False, f"action_not_allowlisted:{act}")
            if act in CONFIRMATION_REQUIRED_ACTIONS and not user_confirmed:
                self._audit("action_requires_confirmation", device_id, False, act)
                return (False, f"user_confirmation_required:{act}")
            self._audit("action_authorized", device_id, True, act)
            return (True, "authorized")

    def list_devices(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        with self._lock:
            return [d.to_public_dict(now=now) for d in self._devices.values()]

    def get_audit_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._audit_log)[-max(1, limit) :]
