"""
jarvis_core/cognitive/brain_throttle.py
─────────────────────────────────────────────────────
Adaptive Brain Throttle for J.A.R.V.I.S.
Manages Complexity Classification and delegates Hardware Governance to
`jarvis_core.hardware_governor.DynamicHardwareGovernor` (Phase B) while
maintaining 100% backward compatibility with existing callers.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from jarvis_core.hardware_governor import (
    DynamicHardwareGovernor,
    HardwareProfile,
    PressureState,
    get_hardware_governor,
)

logger = logging.getLogger("JARVIS.BrainThrottle")


class ComplexityClassifier:
    @staticmethod
    def classify(query: str) -> int:
        """
        Classify the complexity of the query into Tiers.
        Tier 1: Fast/Reflex (Simple commands, greetings)
        Tier 2: Standard (Conversational, basic questions)
        Tier 3: Complex (Architecture, Deep Engineering, ToT needed)
        """
        tier_1_keywords = [
            "สวัสดี", "hello", "hi", "เปิดไฟ", "ปิดไฟ", "เปิดระบบ", "ปิดระบบ",
            "เวลา", "time", "ขอบคุณ", "สบายดีไหม",
        ]
        tier_3_keywords = [
            "architecture", "สถาปัตยกรรม", "refactor", "optimize", "design system",
            "โครงสร้างระบบ", "วิศวกรรมระบบ", "ออกแบบระบบ", "เขียนโปรแกรมใหม่", "deep engineering",
        ]

        query_lower = query.lower().strip()

        # Fast-track simple queries or status checks (do NOT trigger heavy Tier 3 council)
        status_inquiries = [
            "เป็นไง", "เป็นอะไร", "สถานะ", "status", "สลับโมเดล",
            "เช็คระบบ", "ตรวจระบบ", "ทำอะไรอยู่", "ช่วยอะไรได้บ้าง",
        ]
        if any(kw in query_lower for kw in status_inquiries) and len(query_lower) < 80:
            return 1

        if any(kw in query_lower for kw in tier_1_keywords) and len(query_lower) < 60:
            return 1

        if any(kw in query_lower for kw in tier_3_keywords) or len(query_lower) > 350:
            return 3

        return 2


class HardwareGovernor:
    """
    Backward-compatible facade over `DynamicHardwareGovernor`.
    Preserves `ram_limit_mb` optional ceiling alongside dynamic profile/hysteresis checks.
    """

    def __init__(
        self,
        ram_limit_mb: Optional[int] = None,
        governor: Optional[DynamicHardwareGovernor] = None,
    ) -> None:
        self.ram_limit_mb = ram_limit_mb
        self._governor = governor or get_hardware_governor()

    @property
    def dynamic(self) -> DynamicHardwareGovernor:
        return self._governor

    def check_system_health(self) -> Dict[str, Any]:
        """Check CPU, RAM, GPU/VRAM, and dynamic hardware profile health."""
        try:
            report = self._governor.get_health_report(include_network=False)
            is_critical = bool(report.get("is_critical", False))
            if self.ram_limit_mb is not None and report.get("ram_used_mb", 0.0) > self.ram_limit_mb:
                is_critical = True
            report["is_critical"] = is_critical
            return report
        except Exception as e:
            logger.error(f"[BrainThrottle] Hardware Check Failed: {e}")
            return {"is_critical": False, "error": str(e)}

    def should_offload_to_cloud(self) -> bool:
        """Determine if the local system is too stressed and should bypass local SLM."""
        health = self.check_system_health()
        if health.get("is_critical", False) or self._governor.should_offload_to_cloud():
            logger.warning(
                "⚡ [BrainThrottle] SYSTEM STRESSED "
                f"(Profile={health.get('profile')}, State={health.get('pressure_state')}, "
                f"RAM={health.get('ram_percent')}%, CPU={health.get('cpu_percent')}%). Offloading to Cloud."
            )
            return True
        return False


__all__ = [
    "ComplexityClassifier",
    "HardwareGovernor",
    "DynamicHardwareGovernor",
    "HardwareProfile",
    "PressureState",
    "get_hardware_governor",
]
