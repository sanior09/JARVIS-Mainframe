"""
jarvis_core/vision_hud.py
─────────────────────────────────────────────────────
Stateful Live Camera Object Highlighting Engine (ROSE-style HUD).
Supports voice/text commands over a live desktop/mobile camera stream:
  - open_camera / close_camera
  - highlight <targets>   (replace boxes with new targets)
  - add <targets>         (append new target boxes to existing ones)
  - remove <targets>      (remove specific labels)
  - keep_only <targets>   (clear everything except matching labels)
  - clear                 (remove all boxes)
Uses Gemini Vision API lazily (zero heavy local GPU/RAM models on 8 GB hosts).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.VisionHUD")

_LOCK = threading.RLock()
_STATE: Dict[str, Any] = {
    "camera_open": False,
    "boxes": [],  # list of {id, label, box_norm: [ymin, xmin, ymax, xmax], color, confidence, updated_at}
    "last_command": "",
    "last_reply": "",
    "updated_at": 0.0,
    "revision": 0,
}

_BOX_PALETTE = ("#ff2e55", "#00f0ff", "#ffb800", "#3dff8b", "#b266ff")


def _clean_label(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw or "").strip())[:48]


def _normalize_box(box: Any) -> Optional[List[int]]:
    """Clamp bounding box to [ymin, xmin, ymax, xmax] in 0..1000 scale."""
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        return None
    try:
        vals = [int(round(float(v))) for v in box]
    except (TypeError, ValueError):
        return None
    ymin, xmin, ymax, xmax = [max(0, min(1000, v)) for v in vals]
    if ymax <= ymin or xmax <= xmin:
        return None
    return [ymin, xmin, ymax, xmax]


def _label_matches(existing_label: str, query_label: str) -> bool:
    a = existing_label.strip().lower()
    b = query_label.strip().lower()
    if not a or not b:
        return False
    return a == b or b in a or a in b


def _split_targets(raw_targets: str) -> List[str]:
    if not raw_targets:
        return []
    # Split on Thai/English conjunctions and commas
    cleaned = re.sub(
        r"\b(?:and|also|as well|with|the|a|an)\b",
        ",",
        raw_targets,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"(?:และ|กับ|แล้วก็|ด้วย|หน่อย|ครับ|ค่ะ|นะ)", ",", cleaned)
    parts = [p.strip(" .!?\"'()[]{}") for p in cleaned.split(",")]
    return [p for p in parts if len(p) >= 2]


def parse_vision_command(text: str) -> Dict[str, Any]:
    """Parse Thai/English natural voice commands into structured HUD actions."""
    s = (text or "").strip()
    low = s.lower()

    # Check Thai 'เปิดกล้อง' BEFORE 'ปิดกล้อง' because 'เปิดกล้อง' contains 'ปิดกล้อง' as a substring!
    if any(k in low for k in ("เปิดกล้อง", "open camera", "start camera", "turn on camera", "open up the camera")):
        return {"action": "open_camera", "targets": []}
    if any(k in low for k in ("ปิดกล้อง", "close camera", "stop camera", "turn off camera")):
        return {"action": "close_camera", "targets": []}

    # "clear everything other than X" / "ล้างทั้งหมดเหลือแค่X" (Thai has no spaces!)
    m_keep = re.search(
        r"(?:(?:other than|except(?:\s+for)?|only keep|keep only)\s+|(?:เหลือแค่|ยกเว้น|เอาไว้แค่)\s*)(.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m_keep:
        return {"action": "keep_only", "targets": _split_targets(m_keep.group(1))}

    if any(k in low for k in ("ล้างทั้งหมด", "ลบกรอบทั้งหมด", "clear all", "clear boxes", "remove all")):
        return {"action": "clear", "targets": []}

    # Remove specific target(s)
    m_rem = re.search(
        r"(?:(?:remove|unhighlight|hide)\s+|(?:ลบกรอบ|เอาออก|ซ่อน)\s*)(.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m_rem:
        return {"action": "remove", "targets": _split_targets(m_rem.group(1))}

    # Add to existing boxes ("what about the mouse", "เพิ่มเมาส์")
    m_add = re.search(
        r"(?:(?:what about|add|also highlight)\s+|(?:เพิ่มกรอบ|วงเพิ่ม|เพิ่ม)\s*)(.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m_add:
        return {"action": "add", "targets": _split_targets(m_add.group(1))}

    # Highlight (replace)
    m_hi = re.search(
        r"(?:(?:highlight|box|point at|find|detect)\s+|(?:วงกรอบ|ไฮไลท์|ไฮไลต์|วง|ชี้|หา)\s*)(.+)$",
        s,
        flags=re.IGNORECASE,
    )
    if m_hi:
        return {"action": "highlight", "targets": _split_targets(m_hi.group(1))}

    # Fallback: treat raw text as target list
    return {"action": "highlight", "targets": _split_targets(s)}


def detect_objects_with_gemini(image_base64: str, targets: List[str]) -> List[Dict[str, Any]]:
    """
    Call Gemini Flash Vision to locate requested targets in a camera frame.
    Returns list of {"label": str, "box_norm": [ymin, xmin, ymax, xmax], "confidence": float}.
    """
    from jarvis_core import reliability as _reliability

    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
    img_bytes = base64.b64decode(raw_b64)
    if len(img_bytes) < 64:
        raise ValueError("Camera image frame is empty")

    target_csv = ", ".join(targets)
    prompt = (
        f"Locate ONLY these requested objects in the image: [{target_csv}]. "
        "Return strict JSON ONLY as an array of objects: "
        '[{"label": "<requested name>", "box_2d": [ymin, xmin, ymax, xmax], "confidence": 0.95}]. '
        "Coordinates MUST be integers on a 0..1000 normalized scale (top-left is [0,0], bottom-right is [1000,1000]). "
        "Omit any target not clearly visible. Do not include markdown fences or extra commentary."
    )

    t0 = time.perf_counter()
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        resp = client.models.generate_content(
            model=model_name,
            contents=[
                types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                prompt,
            ],
            config=types.GenerateContentConfig(temperature=0.1),
        )
        raw_text = (getattr(resp, "text", None) or "").strip()
        raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text, flags=re.IGNORECASE).strip()
        parsed = json.loads(raw_text) if raw_text else []
        if not isinstance(parsed, list):
            parsed = []

        results: List[Dict[str, Any]] = []
        for item in parsed:
            if not isinstance(item, dict):
                continue
            label = _clean_label(item.get("label") or "")
            box = _normalize_box(item.get("box_2d") or item.get("box_norm"))
            if not label or box is None:
                continue
            conf = float(item.get("confidence", 0.9))
            results.append({"label": label, "box_norm": box, "confidence": round(max(0.0, min(1.0, conf)), 2)})

        _reliability.record_provider_ok("vision_hud_gemini", latency_ms=(time.perf_counter() - t0) * 1000.0)
        return results
    except Exception as exc:
        _reliability.record_provider_failure("vision_hud_gemini", exc, latency_ms=(time.perf_counter() - t0) * 1000.0)
        raise


def apply_vision_command(
    action: str,
    targets: Optional[List[str]] = None,
    image_base64: Optional[str] = None,
    detector_fn: Optional[Callable[[str, List[str]], List[Dict[str, Any]]]] = None,
    raw_command: str = "",
) -> Dict[str, Any]:
    """Execute a live HUD vision command and update shared state."""
    act = (action or "").strip().lower()
    tgt_list = [_clean_label(t) for t in (targets or []) if _clean_label(t)]
    now = time.time()

    with _LOCK:
        if act == "open_camera":
            _STATE["camera_open"] = True
            _STATE["last_command"] = raw_command or "open_camera"
            _STATE["last_reply"] = "เปิดกล้อง HUD เรียบร้อยแล้วครับเจ้านาย สั่งวงวัตถุที่ต้องการได้เลยครับ"
            _STATE["updated_at"] = now
            _STATE["revision"] += 1
            return get_vision_state()

        if act == "close_camera":
            _STATE["camera_open"] = False
            _STATE["boxes"] = []
            _STATE["last_command"] = raw_command or "close_camera"
            _STATE["last_reply"] = "ปิดกล้องและล้างกรอบทั้งหมดเรียบร้อยครับท่าน"
            _STATE["updated_at"] = now
            _STATE["revision"] += 1
            return get_vision_state()

        if act == "clear":
            _STATE["boxes"] = []
            _STATE["last_command"] = raw_command or "clear"
            _STATE["last_reply"] = "ล้างกรอบทั้งหมดบนหน้าจอเรียบร้อยครับท่าน"
            _STATE["updated_at"] = now
            _STATE["revision"] += 1
            return get_vision_state()

        if act == "remove":
            before = len(_STATE["boxes"])
            _STATE["boxes"] = [
                b for b in _STATE["boxes"]
                if not any(_label_matches(b["label"], t) for t in tgt_list)
            ]
            removed = before - len(_STATE["boxes"])
            _STATE["last_command"] = raw_command or f"remove {', '.join(tgt_list)}"
            _STATE["last_reply"] = f"ลบออก {removed} กรอบ เหลือทั้งหมด {len(_STATE['boxes'])} กรอบครับท่าน"
            _STATE["updated_at"] = now
            _STATE["revision"] += 1
            return get_vision_state()

        if act == "keep_only":
            _STATE["boxes"] = [
                b for b in _STATE["boxes"]
                if any(_label_matches(b["label"], t) for t in tgt_list)
            ]
            kept = ", ".join(b["label"] for b in _STATE["boxes"]) or "ไม่มี"
            _STATE["last_command"] = raw_command or f"keep_only {', '.join(tgt_list)}"
            _STATE["last_reply"] = f"ล้างรายการอื่นออกหมดแล้วครับ เหลือเฉพาะ: {kept}"
            _STATE["updated_at"] = now
            _STATE["revision"] += 1
            return get_vision_state()

    # highlight / add requires object detection
    if act not in ("highlight", "add"):
        raise ValueError(f"Unsupported vision HUD action: {act}")
    if not tgt_list:
        raise ValueError("กรุณาระบุชื่อวัตถุที่ต้องการให้วงกรอบครับท่าน")
    if not image_base64:
        raise ValueError("ต้องส่งภาพจากกล้อง (`image_base64`) เพื่อหาตำแหน่งวัตถุครับท่าน")

    det = detector_fn or detect_objects_with_gemini
    detected = det(image_base64, tgt_list)

    with _LOCK:
        _STATE["camera_open"] = True
        current_boxes = list(_STATE["boxes"]) if act == "add" else []

        for item in detected:
            box_norm = _normalize_box(item.get("box_norm") or item.get("box_2d"))
            label = _clean_label(item.get("label") or "")
            if not label or box_norm is None:
                continue
            # Replace if same label already exists
            current_boxes = [b for b in current_boxes if not _label_matches(b["label"], label)]
            color = _BOX_PALETTE[len(current_boxes) % len(_BOX_PALETTE)]
            current_boxes.append({
                "id": f"box_{len(current_boxes) + 1}_{int(now * 1000) % 10000}",
                "label": label,
                "box_norm": box_norm,
                "color": color,
                "confidence": float(item.get("confidence", 0.9)),
                "updated_at": now,
            })

        _STATE["boxes"] = current_boxes
        _STATE["last_command"] = raw_command or f"{act} {', '.join(tgt_list)}"
        if detected:
            names = ", ".join(b["label"] for b in current_boxes)
            _STATE["last_reply"] = f"จับตำแหน่งเรียบร้อยครับ ({len(current_boxes)} ชิ้นบนจอ): {names}"
        else:
            _STATE["last_reply"] = f"ยังไม่พบ {', '.join(tgt_list)} ในเฟรมกล้องตอนนี้ครับท่าน"
        _STATE["updated_at"] = now
        _STATE["revision"] += 1
        return get_vision_state()


def get_vision_state() -> Dict[str, Any]:
    with _LOCK:
        return {
            "camera_open": _STATE["camera_open"],
            "boxes": [dict(b) for b in _STATE["boxes"]],
            "count": len(_STATE["boxes"]),
            "last_command": _STATE["last_command"],
            "last_reply": _STATE["last_reply"],
            "updated_at": _STATE["updated_at"],
            "revision": _STATE["revision"],
        }


def reset_for_tests() -> None:
    with _LOCK:
        _STATE["camera_open"] = False
        _STATE["boxes"] = []
        _STATE["last_command"] = ""
        _STATE["last_reply"] = ""
        _STATE["updated_at"] = 0.0
        _STATE["revision"] = 0
