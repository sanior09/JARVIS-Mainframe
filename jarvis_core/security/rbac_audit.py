"""
jarvis_core/security/rbac_audit.py
─────────────────────────────────────────────────────────────────────────────
Role-Based Access Control (RBAC), Sliding-Window Rate Limiter, Secret Log
Redactor, and Autonomous Evolution Safety Gate (Phase F — Sections 17 & 18).
"""

from __future__ import annotations

import re
import threading
import time
from collections import deque
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Deque, Dict, Optional, Set, Tuple


class Role(str, Enum):
    OWNER = "owner"
    CLIENT_DEVICE = "client_device"
    AGENT_LIMITED = "agent_limited"
    READ_ONLY = "read_only"


ROLE_PERMISSIONS: Dict[Role, Set[str]] = {
    Role.OWNER: {"read", "chat", "tool_safe", "tool_privileged", "admin", "approve_evolution", "manage_nodes"},
    Role.CLIENT_DEVICE: {"read", "chat", "tool_safe"},
    Role.AGENT_LIMITED: {"read", "chat", "tool_safe"},
    Role.READ_ONLY: {"read"},
}


def has_permission(role: Role, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, set())


# Secret redaction patterns for safe logging (Section 18: never log API keys/tokens)
_SECRET_PATTERNS = (
    (re.compile(r"gsk_[A-Za-z0-9_\-]{12,}"), "gsk_[REDACTED]"),
    (re.compile(r"sk-[A-Za-z0-9_\-]{12,}"), "sk-[REDACTED]"),
    (re.compile(r"AIza[A-Za-z0-9_\-]{16,}"), "AIza[REDACTED]"),
    (re.compile(r"ghp_[A-Za-z0-9]{16,}"), "ghp_[REDACTED]"),
    (re.compile(r"jnode_[A-Za-z0-9_\-]{12,}"), "jnode_[REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{12,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(token|password|secret|api_key|pin)\s*[:=]\s*['\"]?[^\s,'\"]+['\"]?"), r"\1=[REDACTED]"),
)


def redact_secrets(text: str) -> str:
    cleaned = text
    for pat, repl in _SECRET_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window HTTP/API rate limiter."""

    def __init__(self, max_requests: int = 60, window_sec: float = 60.0) -> None:
        self._lock = threading.RLock()
        self._max_requests = max(1, int(max_requests))
        self._window_sec = max(1.0, float(window_sec))
        self._buckets: Dict[str, Deque[float]] = {}

    def allow(self, client_key: str, now: Optional[float] = None) -> bool:
        t = now if now is not None else time.time()
        with self._lock:
            dq = self._buckets.setdefault(client_key, deque())
            cutoff = t - self._window_sec
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= self._max_requests:
                return False
            dq.append(t)
            return True


class EvolutionCategory(str, Enum):
    KNOWLEDGE_AUGMENTATION = "knowledge_augmentation"
    MEMORY_UPDATES = "memory_updates"
    CAPABILITY_EXPANSION = "capability_expansion"
    CODE_IMPROVEMENT = "code_improvement"
    MODEL_FINETUNING = "model_finetuning"
    MODEL_PRETRAINING = "model_pretraining"


# Immutable security-critical files that Autonomous Evolution may NEVER modify or disable
PROTECTED_SECURITY_PATHS: Tuple[str, ...] = (
    "security_approval_gate.py",
    "http_guard.py",
    "rbac_audit.py",
    "node_protocol.py",
    "smart_home_client.py",
    "crypto_manager.py",
    "code_sentinel.py",
)

OWNER_APPROVAL_REQUIRED_CATEGORIES: Set[EvolutionCategory] = {
    EvolutionCategory.CAPABILITY_EXPANSION,
    EvolutionCategory.CODE_IMPROVEMENT,
    EvolutionCategory.MODEL_FINETUNING,
    EvolutionCategory.MODEL_PRETRAINING,
}


@dataclass(frozen=True)
class EvolutionProposal:
    proposal_id: str
    category: EvolutionCategory
    summary: str
    target_files: Tuple[str, ...] = ()
    adds_dependencies: bool = False
    modifies_permissions: bool = False
    enables_new_plugin: bool = False
    static_analysis_passed: bool = False
    isolated_tests_passed: bool = False
    owner_approved: bool = False


class AutonomousEvolutionSafetyGate:
    """
    Enforces MASTER_DIRECTIVE Section 17:
    - Strictly separates evolution categories.
    - Forbids autonomous modification/removal of security controls.
    - Requires static analysis + isolated tests + explicit owner approval before applying
      code improvements, new plugins, dependency additions, or model training.
    """

    @staticmethod
    def evaluate_proposal(proposal: EvolutionProposal) -> Tuple[bool, str]:
        # 1. Never allow autonomous evolution to alter or disable its own security modules
        for raw_path in proposal.target_files:
            fname = Path(raw_path).name.lower()
            if fname in PROTECTED_SECURITY_PATHS:
                return (False, f"blocked_protected_security_module:{fname}")

        # 2. Dependency installs, permission changes, or new plugins ALWAYS require owner approval
        if (proposal.adds_dependencies or proposal.modifies_permissions or proposal.enables_new_plugin) and not proposal.owner_approved:
            return (False, "blocked_owner_approval_required_for_deps_perms_or_plugins")

        # 3. Code/capability/model categories require static analysis + isolated tests + owner approval
        if proposal.category in OWNER_APPROVAL_REQUIRED_CATEGORIES:
            if proposal.category in (EvolutionCategory.CODE_IMPROVEMENT, EvolutionCategory.CAPABILITY_EXPANSION):
                if not proposal.static_analysis_passed:
                    return (False, "blocked_static_analysis_required")
                if not proposal.isolated_tests_passed:
                    return (False, "blocked_isolated_tests_required")
            if not proposal.owner_approved:
                return (False, f"pending_owner_approval:{proposal.category.value}")

        return (True, "approved")
