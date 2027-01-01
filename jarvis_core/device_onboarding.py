"""
jarvis_core/device_onboarding.py
─────────────────────────────────────────────────────────────────────────────
Universal Self-Onboarding Device Registry & Dynamic Tool Synthesizer for J.A.R.V.I.S.

Lets the user introduce ANY new hardware or device once — AR glasses, ESP32/Arduino,
Raspberry Pi, Smart TV, LED matrix, 3D printer, robot arm, Home Assistant entity,
IP camera, Serial/COM gadget, or custom LAN API — and J.A.R.V.I.S. automatically:
  1. Validates endpoint safety (RFC1918 private LAN SSRF guard for HTTP/WS).
  2. Saves a structured Device Manifest (`data/devices/<device_id>.json`).
  3. Writes a human-readable reference card (`docs/devices/<device_id>.md`)
     for Auto-Ingest & Research Wall recall.
  4. Records the new device into Memory & Knowledge Graph (`data/jarvis.db`).
  5. Generates an AST-verified, hot-reloadable dynamic tool
     (`dynamic_tools/device_<device_id>.py`) compatible with BOTH
     `load_dynamic_tools()` (`TOOL_SCHEMA`) and `run_dynamic_tool()` (CLI flags).
  6. Never modifies core files (`jarvis.py`, `jarvis_core/*`).
"""

from __future__ import annotations

import ast
import json
import logging
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.DeviceOnboarding")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

SUPPORTED_PROTOCOLS = frozenset({
    "lan_http",
    "iot_bridge",
    "home_assistant",
    "serial",
    "websocket",
    "rtsp",
    "generic",
})

_DEVICE_ID_RE = re.compile(r"[^a-z0-9_]+")
_SERIAL_PORT_RE = re.compile(r"^(COM\d+|/dev/tty[A-Za-z0-9._-]+)$", re.IGNORECASE)


def sanitize_device_id(raw: str) -> str:
    """Convert arbitrary device name/ID into a safe lowercase slug `[a-z0-9_]`."""
    s = (raw or "").strip().lower().replace("-", "_").replace(" ", "_")
    s = _DEVICE_ID_RE.sub("_", s).strip("_")
    if not s:
        raise ValueError("กรุณาระบุ device_id หรือชื่ออุปกรณ์ภาษาอังกฤษที่ถูกต้องครับท่าน")
    return s[:48]


def _devices_dir(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "data", "devices")


def _docs_devices_dir(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "docs", "devices")


def _dynamic_tools_dir(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "dynamic_tools")


def _validate_endpoint(protocol: str, endpoint: str) -> Tuple[bool, str]:
    ep = (endpoint or "").strip()
    if protocol in ("generic",):
        return True, "OK"
    if not ep:
        return True, "OK (endpoint will be configured later)"

    if protocol == "lan_http":
        from jarvis_core.lan_http_control import validate_lan_url

        return validate_lan_url(ep)

    if protocol == "websocket":
        parsed = urllib.parse.urlparse(ep)
        if parsed.scheme not in ("ws", "wss"):
            return False, f"WebSocket endpoint must use ws:// or wss:// (got '{parsed.scheme}')"
        host = (parsed.hostname or "").strip()
        from jarvis_core.lan_http_control import validate_lan_url

        return validate_lan_url(f"http://{host}/")

    if protocol == "serial":
        if not _SERIAL_PORT_RE.match(ep):
            return False, f"Invalid serial port '{ep}' (expected COM3 or /dev/ttyUSB0)"
        return True, "OK"

    if protocol == "rtsp":
        parsed = urllib.parse.urlparse(ep)
        if parsed.scheme not in ("rtsp", "rtsps"):
            return False, f"RTSP endpoint must use rtsp:// or rtsps:// (got '{parsed.scheme}')"
        return True, "OK"

    if protocol in ("iot_bridge", "home_assistant"):
        return True, "OK"

    return False, f"Unsupported protocol '{protocol}'"


def _normalize_capabilities(raw: Any) -> Dict[str, Dict[str, Any]]:
    """
    Normalize capabilities into `{action_name: {"method": ..., "path": ..., "description": ...}}`.
    Accepts either a list of strings (["display", "camera"]) or a dict mapping action -> spec.
    """
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            act = sanitize_device_id(str(k))
            if isinstance(v, dict):
                out[act] = {
                    "method": str(v.get("method") or "POST").upper(),
                    "path": str(v.get("path") or f"/api/{act}"),
                    "description": str(v.get("description") or f"Run '{act}' on device"),
                }
            else:
                out[act] = {
                    "method": "POST",
                    "path": str(v or f"/api/{act}"),
                    "description": f"Run '{act}' on device",
                }
    elif isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, dict) and item.get("name"):
                act = sanitize_device_id(str(item["name"]))
                out[act] = {
                    "method": str(item.get("method") or "POST").upper(),
                    "path": str(item.get("path") or f"/api/{act}"),
                    "description": str(item.get("description") or f"Run '{act}' on device"),
                }
            elif item:
                act = sanitize_device_id(str(item))
                out[act] = {
                    "method": "POST",
                    "path": f"/api/{act}",
                    "description": f"Run '{act}' on device",
                }
    elif isinstance(raw, str) and raw.strip():
        for part in re.split(r"[,;/\n]+", raw):
            part = part.strip()
            if part:
                act = sanitize_device_id(part)
                out[act] = {
                    "method": "POST",
                    "path": f"/api/{act}",
                    "description": f"Run '{act}' on device",
                }
    if not out:
        out["status"] = {"method": "GET", "path": "/api/status", "description": "Check device status"}
    return out


def _generate_dynamic_tool_code(manifest: Dict[str, Any]) -> str:
    """
    Build clean, AST-verified Python adapter code exposing BOTH `TOOL_SCHEMA`
    (for hot-reload into LLM) and CLI argparse + `execute(args)` (for runtime dispatch).
    """
    dev_id = manifest["device_id"]
    tool_name = f"device_{dev_id}"
    caps = list((manifest.get("capabilities") or {}).keys())
    desc = (
        f"ควบคุมอุปกรณ์ '{manifest['name']}' ({manifest['device_type']}, "
        f"protocol={manifest['protocol']}) Actions: {', '.join(caps)}"
    )
    schema = {
        "type": "function",
        "function": {
            "name": tool_name,
            "description": desc[:320],
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": caps,
                        "description": f"คำสั่งที่รองรับ: {', '.join(caps)}",
                    },
                    "payload": {
                        "type": "string",
                        "description": "(Optional) JSON string หรือข้อความที่ต้องการส่งเข้าอุปกรณ์",
                    },
                },
                "required": ["action"],
            },
        },
    }

    code = f'''"""
Auto-generated J.A.R.V.I.S. Device Adapter for: {manifest['name']} ({dev_id})
Protocol: {manifest['protocol']}
Generated by: jarvis_core.device_onboarding
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

DEVICE_ID = {dev_id!r}
TOOL_SCHEMA = {json.dumps(schema, ensure_ascii=False, indent=4)}


def execute(args: dict) -> dict:
    from jarvis_core.device_onboarding import execute_device_action

    action = str((args or {{}}).get("action") or "status").strip()
    raw_payload = (args or {{}}).get("payload")
    payload = None
    if isinstance(raw_payload, dict):
        payload = raw_payload
    elif isinstance(raw_payload, str) and raw_payload.strip():
        try:
            payload = json.loads(raw_payload)
        except Exception:
            payload = {{"text": raw_payload.strip()}}
    return execute_device_action(DEVICE_ID, action, payload=payload, base_dir=ROOT_DIR)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--action", default="status")
    parser.add_argument("--payload", default="")
    parsed, _unknown = parser.parse_known_args()
    out = execute({{"action": parsed.action, "payload": parsed.payload}})
    print(json.dumps(out, ensure_ascii=False))
'''
    # Strict syntax / AST verification BEFORE ever writing to disk
    ast.parse(code, filename=f"{tool_name}.py")
    return code


def _write_device_doc(manifest: Dict[str, Any], base_dir: str) -> str:
    docs_dir = _docs_devices_dir(base_dir)
    os.makedirs(docs_dir, exist_ok=True)
    doc_path = os.path.join(docs_dir, f"{manifest['device_id']}.md")
    cap_lines = "\n".join(
        f"- `{act}` — `{spec.get('method', 'POST')} {spec.get('path', '')}`: {spec.get('description', '')}"
        for act, spec in (manifest.get("capabilities") or {}).items()
    )
    content = (
        f"# Device: {manifest['name']} (`{manifest['device_id']}`)\n\n"
        f"- **Type:** {manifest['device_type']}\n"
        f"- **Protocol:** `{manifest['protocol']}`\n"
        f"- **Endpoint:** `{manifest.get('endpoint') or 'N/A'}`\n"
        f"- **Dynamic Tool:** `device_{manifest['device_id']}`\n"
        f"- **Registered At:** {manifest['registered_at_str']}\n\n"
        f"## Description\n{manifest.get('description') or '-'}\n\n"
        f"## Capabilities\n{cap_lines}\n\n"
        f"## Notes\n{manifest.get('notes') or '-'}\n"
    )
    with open(doc_path, "w", encoding="utf-8") as f:
        f.write(content)
    return doc_path


def _record_device_in_db(manifest: Dict[str, Any], base_dir: str) -> None:
    db_path = os.path.join(base_dir, "data", "jarvis.db")
    if not os.path.exists(db_path):
        return
    try:
        conn = sqlite3.connect(db_path, timeout=5)
        try:
            summary = (
                f"อุปกรณ์ที่ลงทะเบียน: {manifest['name']} (id={manifest['device_id']}, "
                f"type={manifest['device_type']}, protocol={manifest['protocol']}, "
                f"endpoint={manifest.get('endpoint') or 'local'}, "
                f"tool=device_{manifest['device_id']})"
            )
            conn.execute(
                "INSERT INTO memories (action, content) VALUES (?, ?)",
                (f"device_onboard_{manifest['device_id']}", summary),
            )
            conn.execute(
                "INSERT INTO knowledge_graph (entity_a, relation, entity_b, created_at) VALUES (?, ?, ?, ?)",
                ("J.A.R.V.I.S.", "CONNECTED_DEVICE", manifest["name"], time.time()),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.debug(f"[DeviceOnboarding] DB log skipped: {exc}")


def _probe_lan_device(endpoint: str, timeout_sec: float = 1.5) -> Dict[str, Any]:
    """Non-destructive GET reachability probe for private LAN HTTP devices."""
    from jarvis_core.lan_http_control import validate_lan_url

    ok, msg = validate_lan_url(endpoint)
    if not ok:
        return {"reachable": False, "detail": msg}
    try:
        req = urllib.request.Request(endpoint, method="GET", headers={"User-Agent": "JARVIS-Probe/1.0"})
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:  # nosec B310
            return {"reachable": True, "http_status": int(getattr(resp, "status", 200))}
    except Exception as exc:
        return {"reachable": False, "detail": str(exc)[:140]}


def register_new_device(
    device_id: str,
    name: str,
    device_type: str = "custom_gadget",
    protocol: str = "lan_http",
    endpoint: str = "",
    capabilities: Any = None,
    description: str = "",
    notes: str = "",
    *,
    generate_tool: bool = True,
    dry_run_probe: bool = False,
    base_dir: str = ROOT_DIR,
    hot_reload_fn: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    """
    Teach J.A.R.V.I.S. a brand-new hardware device or gadget once.
    Saves manifest + Markdown library card + DB memory + AST-verified dynamic tool.
    """
    clean_id = sanitize_device_id(device_id or name)
    clean_proto = (protocol or "generic").strip().lower()
    if clean_proto not in SUPPORTED_PROTOCOLS:
        raise ValueError(
            f"ไม่รองรับโปรโตคอล '{clean_proto}' (รองรับ: {', '.join(sorted(SUPPORTED_PROTOCOLS))})"
        )

    ok_ep, ep_msg = _validate_endpoint(clean_proto, endpoint)
    if not ok_ep:
        raise PermissionError(f"Endpoint ถูกบล็อกเพื่อความปลอดภัย: {ep_msg}")

    caps = _normalize_capabilities(capabilities)
    now = time.time()
    manifest: Dict[str, Any] = {
        "device_id": clean_id,
        "name": (name or clean_id).strip(),
        "device_type": (device_type or "custom_gadget").strip(),
        "protocol": clean_proto,
        "endpoint": (endpoint or "").strip(),
        "capabilities": caps,
        "description": (description or "").strip(),
        "notes": (notes or "").strip(),
        "tool_name": f"device_{clean_id}",
        "registered_at": now,
        "registered_at_str": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
    }

    dev_dir = _devices_dir(base_dir)
    os.makedirs(dev_dir, exist_ok=True)
    manifest_path = os.path.join(dev_dir, f"{clean_id}.json")
    tmp_path = manifest_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, manifest_path)

    doc_path = _write_device_doc(manifest, base_dir)
    _record_device_in_db(manifest, base_dir)

    tool_path = None
    if generate_tool:
        tools_dir = _dynamic_tools_dir(base_dir)
        os.makedirs(tools_dir, exist_ok=True)
        code = _generate_dynamic_tool_code(manifest)
        tool_path = os.path.join(tools_dir, f"device_{clean_id}.py")
        with open(tool_path, "w", encoding="utf-8") as f:
            f.write(code)
        if callable(hot_reload_fn):
            try:
                hot_reload_fn()
            except Exception as exc:
                logger.debug(f"[DeviceOnboarding] hot_reload warning: {exc}")

    probe_result = None
    if dry_run_probe and clean_proto == "lan_http" and manifest["endpoint"]:
        probe_result = _probe_lan_device(manifest["endpoint"])

    logger.info(f"[DeviceOnboarding] Registered '{manifest['name']}' ({clean_id}, {clean_proto})")
    return {
        "status": "ok",
        "device": manifest,
        "manifest_path": manifest_path,
        "doc_path": doc_path,
        "tool_path": tool_path,
        "probe": probe_result,
        "message": (
            f"ลงทะเบียนอุปกรณ์ '{manifest['name']}' เรียบร้อยแล้วครับท่าน "
            f"(protocol={clean_proto}, tool=device_{clean_id}, actions={', '.join(caps.keys())})"
        ),
    }


def list_registered_devices(base_dir: str = ROOT_DIR) -> List[Dict[str, Any]]:
    dev_dir = _devices_dir(base_dir)
    if not os.path.isdir(dev_dir):
        return []
    devices: List[Dict[str, Any]] = []
    for fn in sorted(os.listdir(dev_dir)):
        if not fn.endswith(".json"):
            continue
        fp = os.path.join(dev_dir, fn)
        try:
            data = json.load(open(fp, "r", encoding="utf-8"))
            if isinstance(data, dict) and data.get("device_id"):
                devices.append(data)
        except Exception:
            continue
    return devices


def get_device(device_id: str, base_dir: str = ROOT_DIR) -> Optional[Dict[str, Any]]:
    try:
        clean_id = sanitize_device_id(device_id)
    except ValueError:
        return None
    fp = os.path.join(_devices_dir(base_dir), f"{clean_id}.json")
    if not os.path.exists(fp):
        return None
    try:
        return json.load(open(fp, "r", encoding="utf-8"))
    except Exception:
        return None


def unregister_device(device_id: str, base_dir: str = ROOT_DIR) -> Dict[str, Any]:
    clean_id = sanitize_device_id(device_id)
    removed: List[str] = []
    for path in (
        os.path.join(_devices_dir(base_dir), f"{clean_id}.json"),
        os.path.join(_docs_devices_dir(base_dir), f"{clean_id}.md"),
        os.path.join(_dynamic_tools_dir(base_dir), f"device_{clean_id}.py"),
    ):
        if os.path.exists(path):
            os.remove(path)
            removed.append(path)
    return {
        "status": "ok" if removed else "not_found",
        "device_id": clean_id,
        "removed": removed,
    }


def _join_endpoint(base_url: str, sub_path: str) -> str:
    b = (base_url or "").strip().rstrip("/")
    p = (sub_path or "").strip()
    if not p:
        return b
    if p.startswith(("http://", "https://")):
        return p
    parsed = urllib.parse.urlparse(b)
    if parsed.path and parsed.path != "/" and not p.startswith("/"):
        return f"{b}/{p}"
    return f"{parsed.scheme}://{parsed.netloc}/{p.lstrip('/')}"


def execute_device_action(
    device_id: str,
    action: str = "status",
    payload: Optional[Dict[str, Any]] = None,
    *,
    base_dir: str = ROOT_DIR,
    lan_sender_fn: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Universal command dispatcher for any self-onboarded device."""
    manifest = get_device(device_id, base_dir=base_dir)
    if manifest is None:
        return {
            "status": "error",
            "error": f"ไม่พบอุปกรณ์ '{device_id}' ในทะเบียนครับท่าน — สั่งลงทะเบียนก่อนได้เลยครับ",
        }

    clean_action = sanitize_device_id(action or "status")
    caps = manifest.get("capabilities") or {}
    spec = caps.get(clean_action) or {"method": "POST", "path": f"/api/{clean_action}"}
    proto = manifest.get("protocol", "generic")
    endpoint = manifest.get("endpoint", "")

    if proto == "lan_http":
        if not endpoint:
            return {"status": "error", "error": f"อุปกรณ์ '{device_id}' ยังไม่ได้ระบุ LAN URL ครับ"}
        target_url = _join_endpoint(endpoint, spec.get("path", ""))
        method = str(spec.get("method") or "POST").upper()
        if lan_sender_fn is not None:
            return lan_sender_fn(url=target_url, method=method, payload=payload)
        from jarvis_core.lan_http_control import send_lan_http_request

        return send_lan_http_request(url=target_url, method=method, payload=payload)

    if proto == "iot_bridge":
        from jarvis_core.iot_bridge import enqueue_command

        node_id = endpoint or manifest["device_id"]
        ok, res = enqueue_command(node_id, clean_action, value=payload)
        return {"status": "ok" if ok else "error", "device_id": device_id, "result": res}

    if proto == "home_assistant":
        from jarvis_core.smarthome_telemetry import call_home_assistant_service

        entity_id = endpoint or ""
        domain = entity_id.split(".", 1)[0] if "." in entity_id else "switch"
        msg = call_home_assistant_service(domain, clean_action, entity_id, data=payload)
        return {"status": "ok", "device_id": device_id, "result": msg}

    return {
        "status": "registered_only",
        "device_id": device_id,
        "protocol": proto,
        "action": clean_action,
        "endpoint": endpoint,
        "payload": payload,
        "message": f"บันทึกคำสั่ง '{clean_action}' สำหรับอุปกรณ์ '{manifest['name']}' ({proto}) เรียบร้อยแล้วครับ",
    }
