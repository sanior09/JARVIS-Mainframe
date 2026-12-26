"""
jarvis_core/web_v2_blueprint.py
─────────────────────────────────────────────────────────────────────────────
Live Flask Blueprint wiring all Phase B–F core subsystems into `jarvis.py`
and the `web/` Mainframe Dashboard with ServiceRegistry DI and zero fake telemetry.

Endpoints (all protected by `jarvis.py`'s `auth_middleware`):
  - GET  /api/v2/subsystems/overview   Unified live observability snapshot
  - GET  /api/v2/memory/stats          5-Tier Memory stats & finite capacity limits
  - POST /api/v2/memory/search         Hybrid RAG search + Prompt Injection guard
  - POST /api/v2/memory/add            Store memory record (enforces user_approved for persistent)
  - DELETE /api/v2/memory/<record_id>  User memory deletion
  - GET  /api/v2/voice/status          Voice pipeline metrics & Whisper hardware profile
  - POST /api/v2/voice/control         Mic mute/unmute & barge-in cancellation
  - GET  /api/v2/vision/status         Event-driven vision consent & queue status
  - POST /api/v2/vision/control        Grant consent / instant emergency stop
  - GET  /api/v2/gpu/status            GPU Resource Scheduler VRAM & lifecycle state
  - GET  /api/v2/nodes                 Authorized Satellite Nodes & audit trail
  - GET  /api/v2/smarthome/status      Fault-Domain Isolated Home Assistant status
  - GET  /api/v2/security/status       RBAC, Rate Limiter & Evolution Safety Gate status
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Blueprint, jsonify, request

from jarvis_core.distributed import DistributedNodeRegistry
from jarvis_core.event_bus import get_event_bus, get_service_registry
from jarvis_core.gpu_scheduler import GPUResourceScheduler
from jarvis_core.hardware_governor import get_hardware_governor
from jarvis_core.integrations import PHYSICAL_SAFETY_DOMAINS, SmartHomeFaultDomainClient
from jarvis_core.memory.tiered_memory import (
    MemoryTier,
    PostgresBackendContract,
    TieredMemoryManager,
    format_untrusted_knowledge_block,
)
from jarvis_core.model_registry import get_model_registry
from jarvis_core.network_config import JarvisRuntimeConfig
from jarvis_core.perception import EventDrivenVisionPipeline, VoicePipelineController
from jarvis_core.providers import get_router_engine
from jarvis_core.security.rbac_audit import (
    PROTECTED_SECURITY_PATHS,
    ROLE_PERMISSIONS,
    SlidingWindowRateLimiter,
)

logger = logging.getLogger("JARVIS.WebV2")

subsystems_v2_bp = Blueprint("jarvis_subsystems_v2", __name__, url_prefix="/api/v2")

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _ensure_subsystems_registered() -> Dict[str, Any]:
    """Lazily initialize and register all Phase D–F runtime singletons in ServiceRegistry."""
    reg = get_service_registry()
    gov = get_hardware_governor()

    if not reg.has("tiered_memory"):
        db_path = _REPO_ROOT / "data" / "jarvis_tiered_memory.db"
        reg.register("tiered_memory", TieredMemoryManager(db_path))

    if not reg.has("voice_pipeline"):
        reg.register("voice_pipeline", VoicePipelineController())

    if not reg.has("vision_pipeline"):
        reg.register("vision_pipeline", EventDrivenVisionPipeline())

    if not reg.has("gpu_scheduler"):
        snap = gov.sample_hardware(include_network=False)
        vram_mb = float(snap.vram_total_mb or 0.0)
        reserve_mb = 384.0 if vram_mb <= 4096.0 else 1536.0
        reg.register("gpu_scheduler", GPUResourceScheduler(total_vram_mb=vram_mb, vram_safety_reserve_mb=reserve_mb))

    if not reg.has("node_registry"):
        reg.register("node_registry", DistributedNodeRegistry())

    if not reg.has("smart_home_client"):
        reg.register("smart_home_client", SmartHomeFaultDomainClient(read_only_mode=False))

    if not reg.has("runtime_config"):
        reg.register("runtime_config", JarvisRuntimeConfig.from_env())

    if not reg.has("rate_limiter"):
        reg.register("rate_limiter", SlidingWindowRateLimiter(max_requests=120, window_sec=60.0))

    return {
        "tiered_memory": reg.get("tiered_memory"),
        "voice_pipeline": reg.get("voice_pipeline"),
        "vision_pipeline": reg.get("vision_pipeline"),
        "gpu_scheduler": reg.get("gpu_scheduler"),
        "node_registry": reg.get("node_registry"),
        "smart_home_client": reg.get("smart_home_client"),
        "runtime_config": reg.get("runtime_config"),
        "rate_limiter": reg.get("rate_limiter"),
    }


@subsystems_v2_bp.route("/subsystems/overview", methods=["GET"])
def subsystems_overview():
    """Unified live observability payload for the J.A.R.V.I.S. Web Dashboard."""
    svcs = _ensure_subsystems_registered()
    gov = get_hardware_governor()
    router = get_router_engine()
    model_reg = get_model_registry()
    bus = get_event_bus()

    hw_report = gov.get_health_report(include_network=False)
    ha_client: SmartHomeFaultDomainClient = svcs["smart_home_client"]
    node_reg: DistributedNodeRegistry = svcs["node_registry"]
    cfg: JarvisRuntimeConfig = svcs["runtime_config"]

    return jsonify(
        {
            "ok": True,
            "deployment_mode": cfg.deployment_mode.value,
            "config_valid": len(cfg.validate()) == 0,
            "hardware": hw_report,
            "router": router.get_provider_status(),
            "memory": svcs["tiered_memory"].stats(),
            "voice": svcs["voice_pipeline"].get_status(),
            "vision": svcs["vision_pipeline"].get_status(),
            "gpu_scheduler": svcs["gpu_scheduler"].status(),
            "nodes": {
                "count": len(node_reg.list_devices()),
                "devices": node_reg.list_devices(),
            },
            "smart_home": {
                "configured": ha_client.is_configured(),
                "fault_domain_isolated": ha_client.FAULT_DOMAIN_ISOLATED,
                "read_only_mode": ha_client.read_only_mode,
                "physical_safety_domains": sorted(PHYSICAL_SAFETY_DOMAINS),
            },
            "model_registry": {
                "registered_models": len(model_reg.list_entries()),
                "models": [m.model_id for m in model_reg.list_entries()],
            },
            "security": {
                "rbac_roles": sorted(r.value for r in ROLE_PERMISSIONS.keys()),
                "protected_security_modules": len(PROTECTED_SECURITY_PATHS),
            },
            "event_bus": bus.stats(),
        }
    )


@subsystems_v2_bp.route("/memory/stats", methods=["GET"])
def memory_stats():
    svcs = _ensure_subsystems_registered()
    from jarvis_core.server_monitor import check_database_and_cache
    store_report = check_database_and_cache(deep_check=False)
    return jsonify(
        {
            "ok": True,
            "stats": svcs["tiered_memory"].stats(),
            "stores": store_report.get("stores", {}),
            "postgres_contract": PostgresBackendContract().status(),
        }
    )


@subsystems_v2_bp.route("/memory/search", methods=["POST"])
def memory_search():
    svcs = _ensure_subsystems_registered()
    body = request.get_json(silent=True) or {}
    query = str(body.get("query", "")).strip()
    if not query:
        return jsonify({"ok": False, "error": "query is required"}), 400
    top_k = min(20, max(1, int(body.get("top_k", 5))))
    tier_raw = body.get("tier")
    tiers = None
    if tier_raw:
        try:
            tiers = [MemoryTier(str(tier_raw).lower())]
        except ValueError:
            return jsonify({"ok": False, "error": f"invalid tier: {tier_raw}"}), 400

    hits = svcs["tiered_memory"].search_hybrid(query=query, tiers=tiers, top_k=top_k)
    records = [r for _, r in hits]
    return jsonify(
        {
            "ok": True,
            "count": len(hits),
            "results": [{"score": score, "record": rec.to_dict()} for score, rec in hits],
            "safe_rag_context": format_untrusted_knowledge_block(records),
        }
    )


@subsystems_v2_bp.route("/memory/add", methods=["POST"])
def memory_add():
    svcs = _ensure_subsystems_registered()
    body = request.get_json(silent=True) or {}
    content = str(body.get("content", "")).strip()
    if not content:
        return jsonify({"ok": False, "error": "content is required"}), 400
    try:
        tier = MemoryTier(str(body.get("tier", "episodic")).lower())
    except ValueError:
        return jsonify({"ok": False, "error": "invalid memory tier"}), 400
    source = str(body.get("source", "api_v2")).strip() or "api_v2"
    user_approved = bool(body.get("user_approved", False))
    ttl_sec = body.get("ttl_sec")
    try:
        rec = svcs["tiered_memory"].add_memory(
            content=content,
            tier=tier,
            source=source,
            metadata=body.get("metadata") if isinstance(body.get("metadata"), dict) else None,
            ttl_sec=float(ttl_sec) if ttl_sec is not None else None,
            user_approved=user_approved,
        )
        return jsonify({"ok": True, "record": rec.to_dict()}), 201
    except PermissionError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 403


@subsystems_v2_bp.route("/memory/<record_id>", methods=["DELETE"])
def memory_delete(record_id: str):
    svcs = _ensure_subsystems_registered()
    deleted = svcs["tiered_memory"].delete_memory(record_id)
    return jsonify({"ok": deleted, "record_id": record_id}), (200 if deleted else 404)


@subsystems_v2_bp.route("/voice/status", methods=["GET"])
def voice_status():
    svcs = _ensure_subsystems_registered()
    return jsonify({"ok": True, "voice": svcs["voice_pipeline"].get_status()})


@subsystems_v2_bp.route("/voice/control", methods=["POST"])
def voice_control():
    svcs = _ensure_subsystems_registered()
    vc: VoicePipelineController = svcs["voice_pipeline"]
    action = str((request.get_json(silent=True) or {}).get("action", "")).strip().lower()
    if action == "mute":
        vc.set_muted(True)
    elif action == "unmute":
        vc.set_muted(False)
    elif action == "barge_in":
        dropped = vc.trigger_barge_in()
        return jsonify({"ok": True, "action": action, "dropped_chunks": dropped, "voice": vc.get_status()})
    else:
        return jsonify({"ok": False, "error": "action must be mute, unmute, or barge_in"}), 400
    return jsonify({"ok": True, "action": action, "voice": vc.get_status()})


@subsystems_v2_bp.route("/vision/status", methods=["GET"])
def vision_status():
    svcs = _ensure_subsystems_registered()
    return jsonify({"ok": True, "vision": svcs["vision_pipeline"].get_status()})


@subsystems_v2_bp.route("/vision/control", methods=["POST"])
def vision_control():
    svcs = _ensure_subsystems_registered()
    vp: EventDrivenVisionPipeline = svcs["vision_pipeline"]
    action = str((request.get_json(silent=True) or {}).get("action", "")).strip().lower()
    if action == "grant_consent":
        vp.grant_consent()
    elif action == "emergency_stop":
        dropped = vp.revoke_consent_and_stop()
        return jsonify({"ok": True, "action": action, "dropped_requests": dropped, "vision": vp.get_status()})
    else:
        return jsonify({"ok": False, "error": "action must be grant_consent or emergency_stop"}), 400
    return jsonify({"ok": True, "action": action, "vision": vp.get_status()})


@subsystems_v2_bp.route("/gpu/status", methods=["GET"])
def gpu_status():
    svcs = _ensure_subsystems_registered()
    return jsonify({"ok": True, "gpu_scheduler": svcs["gpu_scheduler"].status()})


@subsystems_v2_bp.route("/nodes", methods=["GET"])
def nodes_status():
    svcs = _ensure_subsystems_registered()
    reg: DistributedNodeRegistry = svcs["node_registry"]
    return jsonify({"ok": True, "devices": reg.list_devices(), "audit_log": reg.get_audit_log(limit=25)})


@subsystems_v2_bp.route("/smarthome/status", methods=["GET"])
def smarthome_status():
    svcs = _ensure_subsystems_registered()
    ha: SmartHomeFaultDomainClient = svcs["smart_home_client"]
    return jsonify(
        {
            "ok": True,
            "configured": ha.is_configured(),
            "fault_domain_isolated": ha.FAULT_DOMAIN_ISOLATED,
            "read_only_mode": ha.read_only_mode,
            "websocket_url": ha.websocket_url,
            "physical_safety_domains": sorted(PHYSICAL_SAFETY_DOMAINS),
        }
    )


@subsystems_v2_bp.route("/security/status", methods=["GET"])
def security_status():
    _ensure_subsystems_registered()
    return jsonify(
        {
            "ok": True,
            "rbac_roles": {role.value: sorted(perms) for role, perms in ROLE_PERMISSIONS.items()},
            "protected_security_modules": list(PROTECTED_SECURITY_PATHS),
        }
    )


@subsystems_v2_bp.route("/market_scan/wide", methods=["POST"])
def market_scan_wide():
    """Wide-angle multi-item scan returning circle boxes, per-item prices + CHECK THIS ONE pick."""
    from jarvis_core.perception.market_scanner import scan_wide_tray

    body = request.get_json(silent=True) or {}
    img = body.get("image") or (body.get("images")[0] if isinstance(body.get("images"), list) and body.get("images") else "")
    if not img:
        return jsonify({"ok": False, "error": "image is required"}), 400
    currency = str(body.get("currency", "THB")).strip().upper()
    result = scan_wide_tray(image_b64=str(img), currency=currency)
    return jsonify(result), (200 if result.get("ok") else 503)


@subsystems_v2_bp.route("/market_scan/analyze", methods=["POST"])
def market_scan_analyze():
    """Universal multi-angle AR Market Scanner (Webcam & Mobile ready)."""
    from jarvis_core.perception.market_scanner import scan_item

    body = request.get_json(silent=True) or {}
    images = body.get("images") or ([] if not body.get("image") else [body.get("image")])
    if not isinstance(images, list) or not images:
        return jsonify({"ok": False, "error": "images (list of base64 data URLs) is required"}), 400

    asking_raw = body.get("asking_price")
    asking_price = None
    if asking_raw is not None and str(asking_raw).strip() != "":
        try:
            asking_price = float(str(asking_raw).replace(",", "").strip())
        except ValueError:
            return jsonify({"ok": False, "error": "asking_price must be numeric"}), 400

    currency = str(body.get("currency", "THB")).strip().upper()
    user_hint = str(body.get("hint", "")).strip()
    angle_labels = body.get("angle_labels") if isinstance(body.get("angle_labels"), list) else None

    result = scan_item(
        images_b64=images,
        asking_price=asking_price,
        currency=currency,
        user_hint=user_hint,
        angle_labels=angle_labels,
    )
    return jsonify(result), (200 if result.get("ok") else 503)


@subsystems_v2_bp.route("/market_scan/recalculate", methods=["POST"])
def market_scan_recalculate():
    """Instant local recalculation when user edits ASKING price (zero API tokens)."""
    from jarvis_core.perception.market_scanner import evaluate_deal

    body = request.get_json(silent=True) or {}
    try:
        asking = float(body["asking_price"]) if body.get("asking_price") not in (None, "") else None
        lo = float(body["resale_low"]) if body.get("resale_low") not in (None, "") else None
        hi = float(body["resale_high"]) if body.get("resale_high") not in (None, "") else None
        orig = int(body["original_score"]) if body.get("original_score") not in (None, "") else None
        cond = int(body["condition_score"]) if body.get("condition_score") not in (None, "") else None
    except (ValueError, TypeError) as e:
        return jsonify({"ok": False, "error": f"Invalid numeric field: {e}"}), 400

    currency = str(body.get("currency", "THB")).strip().upper()
    deal = evaluate_deal(asking, lo, hi, orig, cond, currency=currency)
    return jsonify({"ok": True, "deal": deal})


@subsystems_v2_bp.route("/vision/fast_qa", methods=["POST"])
def vision_fast_qa():
    from jarvis_core.perception.fast_screen_qa import run_fast_screen_qa
    body = request.get_json(silent=True) or {}
    question = str(body.get("question", "")).strip() or "สรุปสิ่งที่อยู่บนหน้าจอตอนนี้"
    include_island = bool(body.get("include_island", True))
    res = run_fast_screen_qa(question=question, include_island=include_island)
    status_code = 200 if res.get("ok") else 503
    return jsonify(res), status_code


@subsystems_v2_bp.route("/system/anatomy", methods=["GET"])
def system_anatomy_endpoint():
    from jarvis_core.cognitive.system_anatomy import system_anatomy_engine
    refresh = request.args.get("refresh", "0").lower() in ("1", "true", "yes")
    manifest = system_anatomy_engine.scan_codebase_manifest(force_refresh=refresh)
    return jsonify(
        {
            "ok": True,
            "hardware": system_anatomy_engine.get_hardware_snapshot(),
            "total_files": manifest["total_files"],
            "total_lines": manifest["total_lines"],
            "domains": manifest["domains"],
        }
    )


@subsystems_v2_bp.route("/system/code_search", methods=["GET"])
def system_code_search_endpoint():
    from jarvis_core.cognitive.system_anatomy import system_anatomy_engine
    q = str(request.args.get("q", "")).strip()
    limit = min(20, max(1, int(request.args.get("limit", 8))))
    hits = system_anatomy_engine.search_own_code(q, max_results=limit)
    return jsonify({"ok": True, "query": q, "count": len(hits), "matches": hits})


@subsystems_v2_bp.route("/computer/status", methods=["GET"])
def computer_control_status():
    from jarvis_core.perception.realtime_control import get_action_guard
    guard = get_action_guard()
    return jsonify({"ok": True, "realtime_control": guard.get_status()})


@subsystems_v2_bp.route("/computer/interrupt", methods=["POST"])
def computer_control_interrupt():
    from jarvis_core.perception.realtime_control import get_action_guard
    body = request.get_json(silent=True) or {}
    reason = str(body.get("reason", "api_interrupt"))
    redirect_goal = body.get("redirect_goal")
    guard = get_action_guard()
    guard.request_interrupt(reason=reason, redirect_goal=redirect_goal)
    return jsonify({"ok": True, "realtime_control": guard.get_status()})


def register_subsystems_v2_routes(app: Any) -> bool:
    """Idempotently register Phase B–F subsystem routes on a Flask app."""
    _ensure_subsystems_registered()
    if "jarvis_subsystems_v2" not in app.blueprints:
        app.register_blueprint(subsystems_v2_bp)
        logger.info("[WEB_V2] Registered Phase B–F Core Subsystems Blueprint (/api/v2/*).")
    return True
