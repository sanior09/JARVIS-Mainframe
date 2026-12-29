"""
jarvis_core/health_diagnostics.py
─────────────────────────────────────────────────────
Lightweight system health payload builder for /api/health and diagnostics CLI.
Lazily imports psutil so startup memory remains low.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, Optional


def build_health_payload(
    base_dir: str,
    active_model_fn: Optional[Callable[[], str]] = None,
) -> Dict[str, Any]:
    """Build JSON-safe health, RAM, DB, watcher, and provider failover diagnostics."""
    from jarvis_core import reliability as _reliability

    if active_model_fn is None:
        from jarvis_core.ai_router import get_active_model

        active_model_fn = get_active_model

    ram_info: Dict[str, float] = {}
    try:
        import psutil

        vm = psutil.virtual_memory()
        proc = psutil.Process(os.getpid())
        ram_info = {
            "system_percent": round(vm.percent, 1),
            "system_used_mb": round(vm.used / (1024 * 1024), 1),
            "system_total_mb": round(vm.total / (1024 * 1024), 1),
            "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
        }
    except Exception:
        pass

    db_checks: Dict[str, Dict[str, Any]] = {}
    for label, rel in (
        ("jarvis_db", os.path.join("data", "jarvis.db")),
        ("knowledge_graph_db", os.path.join("data", "jarvis_knowledge_graph.db")),
        ("checkpoints_db", os.path.join("data", "jarvis_checkpoints.sqlite")),
        ("vector_db", os.path.join("jarvis_vector_db", "chroma.sqlite3")),
    ):
        full = os.path.join(base_dir, rel)
        db_checks[label] = {
            "exists": os.path.exists(full),
            "size_kb": round(os.path.getsize(full) / 1024.0, 1) if os.path.exists(full) else 0.0,
        }

    watcher_alive = False
    try:
        import jarvis_auto_ingest as _ai

        wt = getattr(_ai, "_WATCHER_THREAD", None)
        watcher_alive = bool(wt is not None and wt.is_alive())
    except Exception:
        pass

    return {
        "status": _reliability.get_overall_status(),
        "uptime_sec": _reliability.get_uptime_sec(),
        "active_model": active_model_fn(),
        "ram": ram_info,
        "databases": db_checks,
        "auto_ingest_alive": watcher_alive,
        "providers": _reliability.get_health_snapshot(),
        "recent_fallbacks": _reliability.get_recent_events(limit=10),
    }
