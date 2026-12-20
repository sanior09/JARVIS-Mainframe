"""
jarvis_core/perception/realtime_control.py
─────────────────────────────────────────────────────────────────────────────
Real-Time Computer Control Safety & Interruption Primitives:
1. InterruptibleActionGuard — Barge-in & mid-flight goal redirection/abort.
2. MouseTakeoverGuard — Detects genuine human mouse/keyboard movement (Win32 API
   or injectable probe) outside AI-initiated moves and yields control immediately.
3. DangerousActionGate — Confirmation gate before destructive actions
   (permanent file deletion, sending messages/emails, destructive OS commands).
"""

from __future__ import annotations

import re
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from jarvis_core.event_bus import get_event_bus


# ─────────────────────────────────────────────────────────────────────────────
# 1. Barge-in & Interruptible Action Loop
# ─────────────────────────────────────────────────────────────────────────────

class InterruptibleActionGuard:
    """
    Coordinates mid-flight interruption and redirection for long-running
    computer control loops. Subscribes to EventBus 'voice.barge_in' and
    'computer.interrupt' events so a new voice command can stop or redirect
    control_computer_agent immediately.
    """

    def __init__(self, subscribe_bus: bool = True) -> None:
        self._lock = threading.RLock()
        self._abort_event = threading.Event()
        self._abort_reason: str = ""
        self._redirect_goal: Optional[str] = None
        self._active: bool = False
        self._current_goal: str = ""
        self._unsub_fns: List[Callable[[], None]] = []

        if subscribe_bus:
            bus = get_event_bus()
            bus.subscribe("voice.barge_in", self._on_barge_in_event)
            bus.subscribe("computer.interrupt", self._on_interrupt_event)

    def _on_barge_in_event(self, evt: Any) -> None:
        payload = getattr(evt, "payload", evt) if evt is not None else {}
        if not isinstance(payload, dict):
            payload = {}
        new_goal = payload.get("redirect_goal")
        reason = payload.get("reason", "voice_barge_in")
        self.request_interrupt(reason=reason, redirect_goal=new_goal)

    def _on_interrupt_event(self, evt: Any) -> None:
        payload = getattr(evt, "payload", evt) if evt is not None else {}
        if not isinstance(payload, dict):
            payload = {}
        self.request_interrupt(
            reason=str(payload.get("reason", "external_interrupt")),
            redirect_goal=payload.get("redirect_goal"),
        )

    def begin_session(self, goal: str) -> None:
        with self._lock:
            self._abort_event.clear()
            self._abort_reason = ""
            self._redirect_goal = None
            self._active = True
            self._current_goal = goal

    def end_session(self) -> None:
        with self._lock:
            self._active = False

    def request_interrupt(
        self,
        reason: str = "user_barge_in",
        redirect_goal: Optional[str] = None,
    ) -> None:
        with self._lock:
            if not self._active:
                return
            self._abort_reason = reason
            if redirect_goal:
                self._redirect_goal = str(redirect_goal).strip()
            self._abort_event.set()
        get_event_bus().publish(
            "computer.interrupted",
            {"reason": reason, "redirect_goal": redirect_goal},
            source="realtime_control",
        )

    def should_abort(self) -> bool:
        return self._abort_event.is_set()

    @property
    def abort_reason(self) -> str:
        with self._lock:
            return self._abort_reason

    @property
    def redirect_goal(self) -> Optional[str]:
        with self._lock:
            return self._redirect_goal

    def interruptible_sleep(
        self,
        seconds: float,
        poll_interval: float = 0.05,
        extra_check: Optional[Callable[[], bool]] = None,
    ) -> bool:
        """
        Sleeps up to `seconds`, waking early if aborted or `extra_check()` turns True.
        Returns True if interrupted early, False if full sleep completed.
        """
        deadline = time.monotonic() + max(0.0, float(seconds))
        while time.monotonic() < deadline:
            if self._abort_event.is_set():
                return True
            if extra_check is not None and extra_check():
                return True
            remaining = deadline - time.monotonic()
            time.sleep(min(poll_interval, max(0.0, remaining)))
        return self._abort_event.is_set() or (extra_check() if extra_check else False)

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "active": self._active,
                "current_goal": self._current_goal,
                "aborted": self._abort_event.is_set(),
                "abort_reason": self._abort_reason,
                "redirect_goal": self._redirect_goal,
            }


# ─────────────────────────────────────────────────────────────────────────────
# 2. Mouse & Keyboard Takeover Guard
# ─────────────────────────────────────────────────────────────────────────────

def _win32_cursor_pos() -> Optional[Tuple[int, int]]:
    """Reads physical cursor coordinates via Win32 GetCursorPos (zero extra deps)."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = POINT()
        if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
            return (int(pt.x), int(pt.y))
    except Exception:
        pass
    return None


def _win32_esc_pressed() -> bool:
    """Checks if ESC (VK_ESCAPE = 0x1B) is currently pressed."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000)
    except Exception:
        return False


class MouseTakeoverGuard:
    """
    Detects genuine human mouse movement or ESC key press while the AI agent
    is controlling the screen. Distinguishes AI-initiated cursor moves from
    unexpected human cursor movement outside AI move windows.
    """

    def __init__(
        self,
        jitter_threshold_px: int = 18,
        cursor_provider: Optional[Callable[[], Optional[Tuple[int, int]]]] = None,
        esc_provider: Optional[Callable[[], bool]] = None,
    ) -> None:
        self._lock = threading.RLock()
        self._threshold = max(4, int(jitter_threshold_px))
        self._cursor_provider = cursor_provider or _win32_cursor_pos
        self._esc_provider = esc_provider or _win32_esc_pressed
        self._ai_moving = False
        self._last_expected_pos: Optional[Tuple[int, int]] = None
        self._takeover_detected = False
        self._takeover_reason = ""
        self._takeover_delta_px = 0

    def arm(self) -> None:
        """Initializes baseline cursor position before an automation run."""
        with self._lock:
            self._takeover_detected = False
            self._takeover_reason = ""
            self._takeover_delta_px = 0
            self._ai_moving = False
            self._last_expected_pos = self._cursor_provider()

    def begin_ai_move(self) -> None:
        with self._lock:
            self._ai_moving = True

    def end_ai_move(self, expected_pos: Optional[Tuple[int, int]] = None) -> None:
        with self._lock:
            self._ai_moving = False
            self._last_expected_pos = expected_pos if expected_pos is not None else self._cursor_provider()

    def check_takeover(self) -> bool:
        """
        Returns True if human takeover is detected (mouse moved unexpectedly
        outside an AI move, or ESC pressed).
        """
        with self._lock:
            if self._takeover_detected:
                return True

            if self._esc_provider():
                self._takeover_detected = True
                self._takeover_reason = "human_esc_key"
                self._publish_takeover()
                return True

            if self._ai_moving:
                return False

            current = self._cursor_provider()
            if current is None:
                return False

            if self._last_expected_pos is None:
                self._last_expected_pos = current
                return False

            dx = abs(current[0] - self._last_expected_pos[0])
            dy = abs(current[1] - self._last_expected_pos[1])
            dist = max(dx, dy)
            if dist >= self._threshold:
                self._takeover_detected = True
                self._takeover_delta_px = dist
                self._takeover_reason = f"human_mouse_moved_{dist}px"
                self._publish_takeover()
                return True

            return False

    def _publish_takeover(self) -> None:
        get_event_bus().publish(
            "computer.human_takeover",
            {
                "reason": self._takeover_reason,
                "delta_px": self._takeover_delta_px,
            },
            source="mouse_takeover_guard",
        )

    @property
    def takeover_detected(self) -> bool:
        with self._lock:
            return self._takeover_detected

    @property
    def takeover_reason(self) -> str:
        with self._lock:
            return self._takeover_reason


# ─────────────────────────────────────────────────────────────────────────────
# 3. Confirmation Gate for Dangerous Actions
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class ConfirmationAssessment:
    requires_confirmation: bool
    risk_category: str  # "safe" | "permanent_delete" | "external_message" | "destructive_system"
    matched_rule: str = ""
    prompt_th: str = ""


class DangerousActionGate:
    """
    Blocks high-risk computer-control actions (permanent deletion, sending
    messages/emails, destructive OS/system commands) until explicitly confirmed.
    """

    _DELETE_PATTERNS = [
        r"\brm\s+-rf\b",
        r"\bdel\s+/[fq]\b",
        r"\bremove-item\b",
        r"\bshift\+delete\b",
        r"ลบไฟล์ถาวร",
        r"ลบถาวร",
        r"ล้างถังขยะ",
        r"empty\s+recycle\s+bin",
        r"format\s+[a-z]:",
    ]

    _MESSAGE_PATTERNS = [
        r"ส่งข้อความ",
        r"ส่งอีเมล",
        r"ส่งเมล",
        r"ส่งแชท",
        r"\bsend_email\b",
        r"\bsend\s+email\b",
        r"\bsend\s+message\b",
        r"โพสต์ลง",
        r"ลงสตอรี่",
    ]

    _SYSTEM_PATTERNS = [
        r"\bshutdown\b",
        r"\brestart-computer\b",
        r"\btaskkill\s+/f\b",
        r"\breg\s+delete\b",
        r"ปิดเครื่อง",
        r"รีสตาร์ทเครื่อง",
        r"ฟอร์แมต",
    ]

    _CONFIRM_WORDS = ("ยืนยัน", "confirm", "approved", "อนุญาตดำเนินการ")

    @classmethod
    def assess(
        cls,
        goal: str,
        confirmed: bool = False,
    ) -> ConfirmationAssessment:
        text = (goal or "").strip()
        lower = text.lower()

        # Check explicit confirmation flag or inline confirmation phrase
        is_confirmed = bool(confirmed) or any(w in lower for w in cls._CONFIRM_WORDS)

        for pat in cls._DELETE_PATTERNS:
            if re.search(pat, lower):
                if is_confirmed:
                    return ConfirmationAssessment(False, "permanent_delete", pat)
                return ConfirmationAssessment(
                    True,
                    "permanent_delete",
                    pat,
                    f"⚠️ คำสั่งนี้เกี่ยวข้องกับการ **ลบข้อมูลถาวร** ({text[:80]}) ระบบขอหยุดรอการยืนยันจากเจ้านายก่อนดำเนินการครับ (พิมพ์หรือพูดว่า 'ยืนยัน' เพื่อทำต่อ)",
                )

        for pat in cls._SYSTEM_PATTERNS:
            if re.search(pat, lower):
                if is_confirmed:
                    return ConfirmationAssessment(False, "destructive_system", pat)
                return ConfirmationAssessment(
                    True,
                    "destructive_system",
                    pat,
                    f"⚠️ คำสั่งนี้เกี่ยวข้องกับการ **สั่งงานระบบปฏิบัติการที่มีความเสี่ยง** ({text[:80]}) ระบบขอหยุดรอการยืนยันจากเจ้านายก่อนครับ (พิมพ์หรือพูดว่า 'ยืนยัน' เพื่อทำต่อ)",
                )

        for pat in cls._MESSAGE_PATTERNS:
            if re.search(pat, lower):
                if is_confirmed:
                    return ConfirmationAssessment(False, "external_message", pat)
                return ConfirmationAssessment(
                    True,
                    "external_message",
                    pat,
                    f"⚠️ คำสั่งนี้เกี่ยวข้องกับการ **ส่งข้อความ/อีเมลหรือเผยแพร่เนื้อหา** ({text[:80]}) ระบบขอให้เจ้านายตรวจสอบและยืนยันก่อนส่งครับ (พิมพ์หรือพูดว่า 'ยืนยัน' เพื่อทำต่อ)",
                )

        return ConfirmationAssessment(False, "safe")


# Shared singleton for live runtime coordination
_DEFAULT_ACTION_GUARD: Optional[InterruptibleActionGuard] = None


def get_action_guard() -> InterruptibleActionGuard:
    global _DEFAULT_ACTION_GUARD
    if _DEFAULT_ACTION_GUARD is None:
        _DEFAULT_ACTION_GUARD = InterruptibleActionGuard(subscribe_bus=True)
    return _DEFAULT_ACTION_GUARD
