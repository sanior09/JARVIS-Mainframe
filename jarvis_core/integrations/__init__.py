"""jarvis_core/integrations — Fault-Domain Isolated Smart Home & External Integrations (Phase F)."""

from jarvis_core.integrations.smart_home_client import (
    LOW_RISK_DOMAINS,
    PHYSICAL_SAFETY_DOMAINS,
    SmartHomeFaultDomainClient,
)

__all__ = ["LOW_RISK_DOMAINS", "PHYSICAL_SAFETY_DOMAINS", "SmartHomeFaultDomainClient"]
