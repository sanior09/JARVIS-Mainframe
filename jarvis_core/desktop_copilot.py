"""
jarvis_core/desktop_copilot.py
─────────────────────────────────────────────────────────────────────────────
J.A.R.V.I.S. Hybrid Desktop Copilot (Skydive-Class + Local Privacy Advantage).

Features:
  1. Smart Dual-Mode Policy (`auto` | `show_me` | `takeover`):
     - Automatically TAKES OVER for safe, routine desktop actions.
     - Automatically switches to SHOW-ME (draws glowing circle/arrow/callout
       overlay for the user to click themselves) when:
         * The user explicitly asks to be shown / guided ("วงให้", "อยู่ตรงไหน", "show me")
         * The action is risky / irreversible (delete, pay, send, password, OTP, shutdown)
         * Confidence is low or direct takeover fails / is blocked
  2. Visual Target Grounding via Gemini Flash Vision (with injectable mocks for tests).
  3. Lightweight Desktop Frame-Diff Watcher (160x90 grayscale diff, <15 KB/frame)
     so vision triggers only when the screen meaningfully changes.
  4. Instant Human Override (Double-Esc OR sudden mouse move OR stop flag)
     and thread-safe Mid-Task Voice Steering queue.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.DesktopCopilot")

# Explicit "show me / guide me" phrases -> NEVER hijack mouse
_SHOW_ME_KEYWORDS = (
    "อยู่ตรงไหน",
    "กดตรงไหน",
    "คลิกตรงไหน",
    "ชี้ให้",
    "ชี้เป้า",
    "ชี้หน่อย",
    "วงให้",
    "วงกลมให้",
    "ตีกรอบให้",
    "สอนกด",
    "สอนหน่อย",
    "บอกตำแหน่ง",
    "show me",
    "where is",
    "point to",
    "circle it",
    "highlight on screen",
    "guide me",
)

# High-risk / irreversible / sensitive actions -> ALWAYS guide user instead of clicking blindly
_HIGH_RISK_KEYWORDS = (
    "delete",
    "remove",
    "format",
    "uninstall",
    "permanently",
    "transfer",
    "payment",
    "checkout",
    "purchase",
    "buy now",
    "place order",
    "password",
    "passwd",
    "otp",
    "credit card",
    "bank",
    "send email",
    "send message",
    "publish",
    "shutdown",
    "restart",
    "ลบไฟล์",
    "ลบถาวร",
    "ล้างข้อมูล",
    "ฟอร์แมต",
    "ถอนการติดตั้ง",
    "โอนเงิน",
    "จ่ายเงิน",
    "ชำระเงิน",
    "สั่งซื้อ",
    "รหัสผ่าน",
    "พาสเวิร์ด",
    "บัตรเครดิต",
    "ส่งอีเมล",
    "ส่งข้อความ",
    "โพสต์เลย",
    "ปิดคอม",
    "รีสตาร์ท",
)

_HIGH_RISK_PROTECTED_WINDOWS = (
    "user account control",
    "task manager",
    "windows security",
    "registry editor",
    "bitlocker",
    "password",
    "1password",
    "bitwarden",
    "keepass",
)

# Shared steering queue & active state
_LOCK = threading.RLock()
_STEER_QUEUE: Deque[str] = deque(maxlen=16)
_LAST_ANNOTATIONS: List[Dict[str, Any]] = []
_LAST_MODE: str = "idle"
_OVERRIDE_TRIGGERED: bool = False


def steer_copilot(instruction: str) -> None:
    """Queue a mid-task voice/text steering instruction (like Skydive live interruption)."""
    clean = (instruction or "").strip()
    if not clean:
        return
    with _LOCK:
        _STEER_QUEUE.append(clean)
        if any(k in clean.lower() for k in ("หยุด", "พอแล้ว", "ยกเลิก", "stop", "cancel", "abort")):
            global _OVERRIDE_TRIGGERED
            _OVERRIDE_TRIGGERED = True


def consume_steering() -> List[str]:
    with _LOCK:
        items = list(_STEER_QUEUE)
        _STEER_QUEUE.clear()
        return items


def clear_override() -> None:
    global _OVERRIDE_TRIGGERED
    with _LOCK:
        _OVERRIDE_TRIGGERED = False


def is_override_triggered() -> bool:
    with _LOCK:
        return _OVERRIDE_TRIGGERED


def get_copilot_state() -> Dict[str, Any]:
    with _LOCK:
        return {
            "last_mode": _LAST_MODE,
            "annotation_count": len(_LAST_ANNOTATIONS),
            "annotations": [dict(a) for a in _LAST_ANNOTATIONS],
            "override_triggered": _OVERRIDE_TRIGGERED,
            "pending_steering": len(_STEER_QUEUE),
        }


def decide_action_mode(
    goal: str,
    *,
    requested_mode: str = "auto",
    active_window_title: str = "",
    confidence: Optional[float] = None,
    min_takeover_confidence: float = 0.65,
) -> Tuple[str, str]:
    """
    Decide whether J.A.R.V.I.S. should `takeover` (click/type directly) or
    `show_me` (draw glowing annotation circle/arrow so the user clicks).

    Returns: (mode, reason_th)
    """
    req = (requested_mode or "auto").strip().lower()
    if req in ("show_me", "show", "guide", "annotate"):
        return "show_me", "เจ้านายสั่งให้วง/ชี้ตำแหน่งบนหน้าจอแทนการคุมเมาส์"

    blob = f"{goal or ''}".lower()
    win_low = (active_window_title or "").lower()

    # Safety always wins — even if caller asked for takeover on risky/protected targets
    if any(k in win_low for k in _HIGH_RISK_PROTECTED_WINDOWS):
        return "show_me", f"หน้าต่าง '{active_window_title}' เป็นหน้าต่างระบบสำคัญ จึงวงชี้ตำแหน่งให้ท่านกดเองเพื่อความปลอดภัยครับ"

    if any(k in blob for k in _HIGH_RISK_KEYWORDS):
        return "show_me", "คำสั่งนี้มีความเสี่ยงหรือย้อนกลับไม่ได้ จึงเปลี่ยนเป็นวงชี้ตำแหน่งให้ท่านตรวจสอบและกดยืนยันเองครับ"

    if req in ("takeover", "do", "auto_click"):
        if confidence is not None and confidence < min_takeover_confidence:
            return "show_me", f"ความมั่นใจตำแหน่งต่ำ ({confidence:.0%}) จึงวงชี้ตำแหน่งให้ท่านกดเองแทนครับ"
        return "takeover", "โหมดควบคุมหน้าจอโดยตรง (กด Esc×2 หรือขยับเมาส์แรงๆ เพื่อหยุดได้ทันที)"

    # Auto mode: check explicit guide phrasing or low visual confidence
    if any(k in blob for k in _SHOW_ME_KEYWORDS):
        return "show_me", "ตรวจพบคำขอให้ชี้/สอนกด จึงแสดงกรอบและลูกศรชี้เป้าให้ครับ"

    if confidence is not None and confidence < min_takeover_confidence:
        return "show_me", f"ความมั่นใจตำแหน่งต่ำ ({confidence:.0%}) จึงสลับเป็นโหมดวงชี้เป้าแทนการคลิกพลาดครับ"

    return "takeover", "งานประจำความเสี่ยงต่ำ — ระบบเข้าคุมหน้าจอให้อัตโนมัติ (หยุดฉุกเฉินได้ด้วย Esc×2)"


def capture_desktop_frame_base64(max_width: int = 1280) -> Tuple[Optional[str], int, int]:
    """Capture the primary desktop screen as compact JPEG base64 + (screen_w, screen_h)."""
    try:
        from PIL import ImageGrab  # lazy import

        img = ImageGrab.grab()
        sw, sh = img.size
        if img.width > max_width:
            nh = int(img.height * (max_width / float(img.width)))
            img = img.resize((max_width, nh))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=76)
        return base64.b64encode(buf.getvalue()).decode("ascii"), sw, sh
    except Exception as exc:
        logger.warning(f"[DesktopCopilot] Screen capture failed: {exc}")
        return None, 1920, 1080


def locate_desktop_targets(
    query: str,
    image_base64: Optional[str] = None,
    *,
    screen_w: int = 1920,
    screen_h: int = 1080,
    vision_fn: Optional[Callable[[str, str], List[Dict[str, Any]]]] = None,
) -> List[Dict[str, Any]]:
    """
    Ground desktop UI targets using Gemini Flash Vision (or injected `vision_fn`).
    Returns pixel-ready annotation dicts with:
      label, note, shape ('circle'|'box'|'arrow'), rect_px [x, y, w, h],
      center_px [cx, cy], confidence, step, color
    """
    if not image_base64:
        image_base64, screen_w, screen_h = capture_desktop_frame_base64()
    if not image_base64:
        return []

    raw_items: List[Dict[str, Any]]
    if vision_fn is not None:
        raw_items = vision_fn(image_base64, query)
    else:
        raw_items = _call_gemini_locate(image_base64, query)

    annotations: List[Dict[str, Any]] = []
    palette = ("#38bdf8", "#34d399", "#fbbf24", "#ff2e55", "#c084fc")
    for idx, item in enumerate(raw_items[:6], start=1):
        box = item.get("box_norm") or [0, 0, 0, 0]
        if not isinstance(box, (list, tuple)) or len(box) != 4:
            continue
        ymin, xmin, ymax, xmax = [max(0.0, min(1000.0, float(v))) for v in box]
        if xmax <= xmin or ymax <= ymin:
            continue
        x = int((xmin / 1000.0) * screen_w)
        y = int((ymin / 1000.0) * screen_h)
        w = max(24, int(((xmax - xmin) / 1000.0) * screen_w))
        h = max(24, int(((ymax - ymin) / 1000.0) * screen_h))
        shape = str(item.get("shape") or "circle").lower()
        if shape not in ("circle", "box", "arrow"):
            shape = "circle"
        annotations.append({
            "step": int(item.get("step") or idx),
            "label": str(item.get("label") or query)[:48],
            "note": str(item.get("note") or "").strip()[:120],
            "shape": shape,
            "box_norm": [ymin, xmin, ymax, xmax],
            "rect_px": [x, y, w, h],
            "center_px": [x + w // 2, y + h // 2],
            "confidence": round(float(item.get("confidence", 0.85)), 3),
            "color": str(item.get("color") or palette[(idx - 1) % len(palette)]),
        })
    return annotations


def _call_gemini_locate(image_base64: str, query: str) -> List[Dict[str, Any]]:
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured for desktop visual grounding")

    raw_b64 = image_base64.split(",", 1)[1] if "," in image_base64 else image_base64
    img_bytes = base64.b64decode(raw_b64)

    prompt = (
        f"You are a precision desktop UI grounder. Locate the UI element(s) on this Windows screenshot "
        f"matching the user request: '{query}'.\n"
        "Return strict JSON array ONLY (max 5 items, ordered as steps if multi-step), each object having:\n"
        '{"label": "<short element name>", "note": "<concise Thai hint for user>", '
        '"box_norm": [ymin, xmin, ymax, xmax], "shape": "circle|box|arrow", "confidence": 0.0-1.0}\n'
        "Use integer coordinates normalized to 0..1000. Do NOT wrap in markdown fences."
    )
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
        config=types.GenerateContentConfig(temperature=0.05),
    )
    txt = (getattr(resp, "text", None) or "").strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.IGNORECASE).strip()
    data = json.loads(txt) if txt else []
    return data if isinstance(data, list) else []


class DesktopFrameDiffWatcher:
    """
    Lightweight Skydive-style desktop frame-diff detector.
    Compares 160x90 grayscale thumbnails (~14 KB/frame) and triggers only when
    changed pixel ratio exceeds `threshold`, saving CPU/RAM/API quota.
    """

    def __init__(self, thumb_size: Tuple[int, int] = (160, 90), threshold: float = 0.03) -> None:
        self.thumb_size = thumb_size
        self.threshold = float(threshold)
        self._prev_bytes: Optional[bytes] = None

    def _to_luma_bytes(self, image: Any) -> bytes:
        small = image.convert("L").resize(self.thumb_size)
        return small.tobytes()

    def check_changed(self, image: Any, pixel_delta: int = 18) -> Dict[str, Any]:
        cur = self._to_luma_bytes(image)
        if self._prev_bytes is None:
            self._prev_bytes = cur
            return {"changed": True, "diff_ratio": 1.0, "dirty_bbox_norm": [0, 0, 1000, 1000]}

        w, h = self.thumb_size
        prev = self._prev_bytes
        self._prev_bytes = cur

        changed_px = 0
        min_x, min_y, max_x, max_y = w, h, -1, -1
        total = w * h
        for i in range(total):
            if abs(cur[i] - prev[i]) >= pixel_delta:
                changed_px += 1
                yy, xx = divmod(i, w)
                if xx < min_x:
                    min_x = xx
                if xx > max_x:
                    max_x = xx
                if yy < min_y:
                    min_y = yy
                if yy > max_y:
                    max_y = yy

        ratio = changed_px / float(max(1, total))
        bbox = None
        if max_x >= min_x and max_y >= min_y:
            bbox = [
                int((min_y / h) * 1000),
                int((min_x / w) * 1000),
                int(((max_y + 1) / h) * 1000),
                int(((max_x + 1) / w) * 1000),
            ]
        return {
            "changed": ratio >= self.threshold,
            "diff_ratio": round(ratio, 4),
            "dirty_bbox_norm": bbox,
        }


class OverrideMonitor:
    """
    Instant Human Override detector (Double-Esc OR sudden user mouse drag).
    """

    def __init__(self, double_esc_window: float = 0.45, mouse_jitter_px: int = 55) -> None:
        self.double_esc_window = double_esc_window
        self.mouse_jitter_px = mouse_jitter_px
        self._last_esc_ts: float = 0.0
        self._esc_was_down: bool = False
        self._agent_cursor: Optional[Tuple[int, int]] = None

    def note_agent_cursor(self, x: int, y: int) -> None:
        self._agent_cursor = (int(x), int(y))

    def check_double_esc(self, esc_down: bool, now: Optional[float] = None) -> bool:
        ts = time.time() if now is None else now
        triggered = False
        if esc_down and not self._esc_was_down:
            if self._last_esc_ts > 0 and (ts - self._last_esc_ts) <= self.double_esc_window:
                triggered = True
                self._last_esc_ts = 0.0
            else:
                self._last_esc_ts = ts
        self._esc_was_down = esc_down
        return triggered

    def check_user_mouse_override(self, current_xy: Tuple[int, int]) -> bool:
        if self._agent_cursor is None:
            return False
        dx = abs(int(current_xy[0]) - self._agent_cursor[0])
        dy = abs(int(current_xy[1]) - self._agent_cursor[1])
        return max(dx, dy) > self.mouse_jitter_px


def run_hybrid_desktop_copilot(
    goal: str,
    *,
    mode: str = "auto",
    active_window_title: str = "",
    image_base64: Optional[str] = None,
    screen_w: int = 1920,
    screen_h: int = 1080,
    vision_fn: Optional[Callable[[str, str], List[Dict[str, Any]]]] = None,
    click_fn: Optional[Callable[[int, int], bool]] = None,
    annotate_fn: Optional[Callable[[List[Dict[str, Any]], str], bool]] = None,
    pointer_fn: Optional[Callable[[int, int, str], bool]] = None,
    auto_clear_sec: float = 12.0,
) -> Dict[str, Any]:
    """
    Skydive-style hybrid desktop action:
      - Locates target UI element(s) visually.
      - Uses `decide_action_mode()` to either TAKE OVER (move pointer + click)
        OR SHOW-ME (draw glowing circle/arrow/note overlay for the user to click).
      - Automatically degrades from `takeover` -> `show_me` if confidence is low,
        target is risky, override triggered, or click execution fails.
    """
    global _LAST_ANNOTATIONS, _LAST_MODE
    clean_goal = (goal or "").strip()
    if not clean_goal:
        raise ValueError("กรุณาระบุเป้าหมายหรือตำแหน่งบนหน้าจอที่ต้องการให้ช่วยครับท่าน")

    clear_override()
    if image_base64 is None:
        image_base64, screen_w, screen_h = capture_desktop_frame_base64()

    annotations = locate_desktop_targets(
        clean_goal,
        image_base64=image_base64,
        screen_w=screen_w,
        screen_h=screen_h,
        vision_fn=vision_fn,
    )
    if not annotations:
        return {
            "status": "not_found",
            "mode_used": "show_me",
            "goal": clean_goal,
            "annotations": [],
            "message": f"ยังไม่พบปุ่มหรือตำแหน่ง '{clean_goal}' ชัดเจนบนหน้าจอครับท่าน",
        }

    top = annotations[0]
    chosen_mode, reason = decide_action_mode(
        clean_goal,
        requested_mode=mode,
        active_window_title=active_window_title,
        confidence=top.get("confidence"),
    )

    if annotate_fn is None:
        def _default_annotate(items: List[Dict[str, Any]], banner: str) -> bool:
            try:
                from modules.jarvis_screen_takeover import show_desktop_annotations

                return show_desktop_annotations(items, banner_text=banner, auto_clear_sec=auto_clear_sec)
            except Exception:
                return False
        annotate_fn = _default_annotate

    if pointer_fn is None:
        def _default_pointer(px: int, py: int, lbl: str) -> bool:
            try:
                from modules.jarvis_screen_takeover import move_virtual_pointer

                return move_virtual_pointer(px, py, label=lbl)
            except Exception:
                return False
        pointer_fn = _default_pointer

    cx, cy = top["center_px"]

    if chosen_mode == "takeover":
        pointer_fn(cx, cy, f"J.A.R.V.I.S. → {top['label'][:18]}")
        clicked = False
        click_err = ""
        try:
            if is_override_triggered():
                click_err = "user_override"
            elif click_fn is not None:
                clicked = bool(click_fn(cx, cy))
            else:
                import pyautogui
                from modules.jarvis_screen_takeover import notify_agent_click

                notify_agent_click()
                pyautogui.click(cx, cy)
                clicked = True
        except Exception as exc:
            click_err = str(exc)

        if clicked:
            with _LOCK:
                _LAST_MODE = "takeover"
                _LAST_ANNOTATIONS = list(annotations)
            return {
                "status": "ok",
                "mode_used": "takeover",
                "reason": reason,
                "goal": clean_goal,
                "clicked_at": [cx, cy],
                "target": top,
                "annotations": annotations,
                "message": f"กด '{top['label']}' ที่ ({cx}, {cy}) ให้เรียบร้อยแล้วครับท่าน",
            }
        # Fallback cleanly to Show-Me circle overlay if direct control failed or was blocked!
        reason = f"คุมเมาส์ไม่สำเร็จ ({click_err or 'blocked'}) จึงวงชี้ตำแหน่งให้ท่านกดเองแทนครับ"
        chosen_mode = "show_me"

    shown = bool(annotate_fn(annotations, f"👆 {top['label']} — {top.get('note') or reason}"))
    with _LOCK:
        _LAST_MODE = "show_me"
        _LAST_ANNOTATIONS = list(annotations)

    return {
        "status": "ok",
        "mode_used": "show_me",
        "reason": reason,
        "goal": clean_goal,
        "overlay_shown": shown,
        "target": top,
        "annotations": annotations,
        "message": f"วงชี้ตำแหน่ง '{top['label']}' บนหน้าจอให้แล้วครับท่าน ({reason})",
    }


# ══════════════════════════════════════════════════════════════════════════════
# Unified Toggleable Skydive Mode (Live Video + Iapetus Voice + Show-Me Overlay)
# ══════════════════════════════════════════════════════════════════════════════
_SKYDIVE_ACTIVE = False


def start_skydive_mode(
    source: str = "screen",
    fps: float = 1.0,
    voice_enabled: bool = True,
    on_reply: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """Enable unified Skydive Mode: live screen/camera stream + live Iapetus voice + Dynamic Island transcript."""
    global _SKYDIVE_ACTIVE
    from jarvis_core.video_intel import start_live_video_stream

    clear_override()

    def _default_reply_hook(text: str) -> None:
        try:
            from modules.native_hud_windows import notify_island

            notify_island("Skydive Live", text[:140], icon="🛸")
        except Exception:
            pass
        if callable(on_reply):
            on_reply(text)

    st = start_live_video_stream(
        source=source,
        fps=fps,
        enable_audio=True,
        muted=not bool(voice_enabled),
        on_reply=_default_reply_hook,
    )
    with _LOCK:
        _SKYDIVE_ACTIVE = True
    try:
        from modules.native_hud_windows import notify_island

        v_label = "เปิดเสียง Iapetus" if voice_enabled else "ปิดเสียง (ข้อความอย่างเดียว)"
        notify_island("โหมด Skydive เปิดแล้ว", f"{source} @ {st['fps']} FPS • {v_label}", icon="🛸")
    except Exception:
        pass
    return get_skydive_mode_status()


def stop_skydive_mode() -> Dict[str, Any]:
    """Disable Skydive Mode immediately: stop stream, flush audio, clear Show-Me overlay & pointer."""
    global _SKYDIVE_ACTIVE
    from jarvis_core.video_intel import stop_live_video_stream

    stream_st = stop_live_video_stream()
    try:
        from modules.jarvis_screen_takeover import clear_desktop_annotations, hide_virtual_pointer

        clear_desktop_annotations()
        hide_virtual_pointer()
    except Exception:
        pass
    with _LOCK:
        _SKYDIVE_ACTIVE = False
    try:
        from modules.native_hud_windows import notify_island

        notify_island(
            "ปิดโหมด Skydive แล้ว",
            f"ส่ง {stream_st.get('frames_sent', 0)} เฟรม • ข้ามเฟรมซ้ำ {stream_st.get('frames_skipped', 0)} เฟรม",
            icon="🛑",
        )
    except Exception:
        pass
    return {
        "active": False,
        "stream": stream_st,
    }


def toggle_skydive_mode(source: str = "screen", fps: float = 1.0, voice_enabled: bool = True) -> Dict[str, Any]:
    if get_skydive_mode_status()["active"]:
        return stop_skydive_mode()
    return start_skydive_mode(source=source, fps=fps, voice_enabled=voice_enabled)


def set_skydive_muted(muted: bool) -> Dict[str, Any]:
    from jarvis_core.video_intel import set_live_video_stream_muted

    now_muted = set_live_video_stream_muted(muted)
    st = get_skydive_mode_status()
    st["muted"] = now_muted
    return st


def ask_skydive(prompt: str) -> bool:
    from jarvis_core.video_intel import ask_live_video_stream

    return ask_live_video_stream(prompt)


def get_skydive_mode_status() -> Dict[str, Any]:
    from jarvis_core.video_intel import get_live_video_stream_status

    stream_st = get_live_video_stream_status()
    with _LOCK:
        active = bool(_SKYDIVE_ACTIVE and stream_st.get("running"))
    return {
        "active": active,
        "muted": bool(stream_st.get("muted", True)),
        "voice": stream_st.get("voice", "Iapetus"),
        "stream": stream_st,
    }
