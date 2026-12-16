"""
jarvis_core -- JARVIS modular architecture package (Phase B: PEP 562 lazy exports).

Using lazy `__getattr__` eliminates circular import Cycle #4
(`jarvis.py -> jarvis_core/__init__.py -> boot.py -> ... -> tool_dispatcher.py -> jarvis.py`)
and avoids eagerly importing heavy subsystems on LOW_RESOURCE hosts while preserving
100% backward compatibility for `from jarvis_core import <symbol>`.
"""

from __future__ import annotations

import importlib
from typing import Any, Dict, Tuple

_LAZY_EXPORTS: Dict[str, Tuple[str, str]] = {
    # Database & State
    "JARVIS_DB_PATH": ("jarvis_core.database", "JARVIS_DB_PATH"),
    "ThreadSafeDB": ("jarvis_core.database", "ThreadSafeDB"),
    "update_core_telemetry": ("jarvis_core.state", "update_core_telemetry"),
    "get_telemetry_snapshot": ("jarvis_core.state", "get_telemetry_snapshot"),
    # Tools & Dispatch
    "TOOLS_DEFINITION": ("jarvis_core.tool_registry", "TOOLS_DEFINITION"),
    "execute_tool_call": ("jarvis_core.tool_dispatcher", "execute_tool_call"),
    "execute_tool_call_async": ("jarvis_core.tool_dispatcher", "execute_tool_call_async"),
    "execute_tool_calls_batch": ("jarvis_core.tool_dispatcher", "execute_tool_calls_batch"),
    "format_tool_response": ("jarvis_core.tool_dispatcher", "format_tool_response"),
    "guardrail_validation": ("jarvis_core.tool_dispatcher", "guardrail_validation"),
    "GUI_ACTION_LOCK": ("jarvis_core.tool_dispatcher", "GUI_ACTION_LOCK"),
    "TOOL_EXECUTOR": ("jarvis_core.tool_dispatcher", "TOOL_EXECUTOR"),
    # AI Router & Unified Providers (Phase B)
    "call_groq_model": ("jarvis_core.ai_router", "call_groq_model"),
    "call_gemini_fallback": ("jarvis_core.ai_router", "call_gemini_fallback"),
    "call_nachapol_core": ("jarvis_core.ai_router", "call_nachapol_core"),
    "route_with_unified_providers": ("jarvis_core.ai_router", "route_with_unified_providers"),
    "get_provider_capabilities": ("jarvis_core.ai_router", "get_provider_capabilities"),
    "get_router_health_status": ("jarvis_core.ai_router", "get_router_health_status"),
    "get_router_engine": ("jarvis_core.providers", "get_router_engine"),
    "ModelGateway": ("jarvis_core.model_gateway", "ModelGateway"),
    "model_gateway": ("jarvis_core.model_gateway", "model_gateway"),
    "dispatch_llm_request": ("jarvis_core.model_gateway", "dispatch_llm_request"),
    # Dynamic Hardware Governor, Event Bus & Phase C Neural Intelligence
    "DynamicHardwareGovernor": ("jarvis_core.hardware_governor", "DynamicHardwareGovernor"),
    "HardwareProfile": ("jarvis_core.hardware_governor", "HardwareProfile"),
    "PressureState": ("jarvis_core.hardware_governor", "PressureState"),
    "get_hardware_governor": ("jarvis_core.hardware_governor", "get_hardware_governor"),
    "EventBus": ("jarvis_core.event_bus", "EventBus"),
    "ServiceRegistry": ("jarvis_core.event_bus", "ServiceRegistry"),
    "get_event_bus": ("jarvis_core.event_bus", "get_event_bus"),
    "get_service_registry": ("jarvis_core.event_bus", "get_service_registry"),
    "NativeModelRegistry": ("jarvis_core.model_registry", "NativeModelRegistry"),
    "get_model_registry": ("jarvis_core.model_registry", "get_model_registry"),
    "TrainingResourceEstimator": ("jarvis_core.training_pipeline", "TrainingResourceEstimator"),
    "FineTuningEvaluator": ("jarvis_core.training_pipeline", "FineTuningEvaluator"),
    # Error Handlers, OS, Server, Research, Automation, Web, Boot
    "safe_import": ("jarvis_core.error_handlers", "safe_import"),
    "safe_db_call": ("jarvis_core.error_handlers", "safe_db_call"),
    "log_and_default": ("jarvis_core.error_handlers", "log_and_default"),
    "list_active_processes": ("jarvis_core.os_service", "list_active_processes"),
    "kill_process_by_identifier": ("jarvis_core.os_service", "kill_process_by_identifier"),
    "run_system_maintenance": ("jarvis_core.os_service", "run_system_maintenance"),
    "execute_safe_powershell": ("jarvis_core.os_service", "execute_safe_powershell"),
    "get_full_server_telemetry": ("jarvis_core.server_monitor", "get_full_server_telemetry"),
    "check_listening_ports": ("jarvis_core.server_monitor", "check_listening_ports"),
    "check_database_and_cache": ("jarvis_core.server_monitor", "check_database_and_cache"),
    "supervise_watchdog_services": ("jarvis_core.server_monitor", "supervise_watchdog_services"),
    "autonomous_deep_research": ("jarvis_core.research_service", "autonomous_deep_research"),
    "synthesize_technical_report": ("jarvis_core.research_service", "synthesize_technical_report"),
    "fetch_and_clean_url": ("jarvis_core.research_service", "fetch_and_clean_url"),
    "WindowsAutomationAgent": ("jarvis_core.automation_agent", "WindowsAutomationAgent"),
    "get_computer_agent": ("jarvis_core.automation_agent", "get_computer_agent"),
    "create_app": ("jarvis_core.web_app", "create_app"),
    "perform_system_boot_sequence": ("jarvis_core.boot", "perform_system_boot_sequence"),
    "start_background_daemons": ("jarvis_core.boot", "start_background_daemons"),
    "execute_boot_automation": ("jarvis_core.boot", "execute_boot_automation"),
}

__all__ = list(_LAZY_EXPORTS.keys())


def __getattr__(name: str) -> Any:
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module 'jarvis_core' has no attribute {name!r}")
    mod_name, attr_name = target
    mod = importlib.import_module(mod_name)
    value = getattr(mod, attr_name)
    globals()[name] = value
    return value
