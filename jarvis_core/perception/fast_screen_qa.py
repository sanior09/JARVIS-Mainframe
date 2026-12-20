"""
jarvis_core/perception/fast_screen_qa.py
─────────────────────────────────────────────────────────────────────────────
Direct Fast-Path Screen Q&A for J.A.R.V.I.S. Dynamic Island.

Bypasses LangGraph, ChromaDB, Memory retrieval, Tool routing, and Reflection
nodes for snappy ~1-2s screen questions ("ดูหน้าจอนี้", "เฉลยข้อนี้", etc.),
displaying the concise structured answer directly inside the Dynamic Island
Answer Card.
"""

from __future__ import annotations

import io
import logging
import os
import time
from typing import Any, Callable, Optional, Tuple

logger = logging.getLogger("FastScreenQA")

FAST_SCREEN_TRIGGERS: Tuple[str, ...] = (
    "ดูจอ",
    "ดูหน้าจอ",
    "ช่วยดูจอ",
    "ช่วยดูหน้าจอ",
    "เฉลย",
    "ตอบข้อนี้",
    "บนจอ",
    "บนหน้าจอ",
    "หน้าจอนี้",
    "อ่านจอ",
    "อ่านหน้าจอ",
    "what's on my screen",
    "whats on my screen",
    "read screen",
    "screen qa",
)


def is_fast_screen_qa_query(text: str) -> bool:
    """Returns True when a user prompt is a direct screen-inspection question."""
    t = (text or "").strip().lower()
    if not t:
        return False
    return any(kw in t for kw in FAST_SCREEN_TRIGGERS)


def _grab_optimized_screen(
    max_width: int = 1024,
    jpeg_quality: int = 80,
    grab_fn: Optional[Callable[[], Any]] = None,
):
    from PIL import Image, ImageGrab

    img = (grab_fn or ImageGrab.grab)()
    if img is None:
        return None
    img = img.convert("RGB")
    if img.width > max_width:
        ratio = max_width / float(img.width)
        new_size = (max_width, max(1, int(img.height * ratio)))
        img = img.resize(new_size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=jpeg_quality)
    buf.seek(0)
    return Image.open(buf)


# Ordered by real measured image+Thai latency on 2026-12-20 (all verified active).
# Excluded: gemini-2.5-flash-lite (404 deprecated), gemini-3.6-flash (15-79s), gemini-3.8-flash (504 timeout).
DEFAULT_FAST_VISION_MODELS: Tuple[str, ...] = (
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
)


def _get_fast_vision_model_chain() -> Tuple[str, ...]:
    env_override = os.getenv("GEMINI_FAST_VISION_MODEL", "").strip()
    if env_override and env_override not in DEFAULT_FAST_VISION_MODELS:
        return (env_override,) + DEFAULT_FAST_VISION_MODELS
    return DEFAULT_FAST_VISION_MODELS


def _load_gemini_model_by_name(model_name: str):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key.startswith("YOUR_"):
        return None
    import google.generativeai as genai

    genai.configure(api_key=api_key)
    return genai.GenerativeModel(model_name)


def _load_default_gemini_model():
    return _load_gemini_model_by_name(_get_fast_vision_model_chain()[0])


def run_fast_screen_qa(
    question: str,
    include_island: bool = True,
    grab_fn: Optional[Callable[[], Any]] = None,
    model: Optional[Any] = None,
    max_width: int = 1024,
) -> dict:
    """
    Executes a single-hop Screenshot -> Gemini Vision -> Dynamic Island Answer Card
    fast path without LangGraph or Memory overhead.
    """
    t0 = time.perf_counter()
    clean_q = (question or "สรุปสิ่งที่อยู่บนหน้าจอตอนนี้").strip()

    try:
        img = _grab_optimized_screen(max_width=max_width, grab_fn=grab_fn)
    except Exception as e:
        return {
            "ok": False,
            "error": f"ไม่สามารถจับภาพหน้าจอได้: {e}",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "fast_path": True,
        }

    if img is None:
        return {
            "ok": False,
            "error": "ไม่สามารถจับภาพหน้าจอได้ในขณะนี้ครับท่าน",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "fast_path": True,
        }

    prompt = (
        "คุณคือ J.A.R.V.I.S. กำลังตอบคำถามจากภาพหน้าจอของผู้ใช้แบบความเร็วสูง\n"
        "กฎการตอบ:\n"
        "- ตอบภาษาไทยกระชับ ตรงประเด็น อ่านง่ายทันทีบน Dynamic Island\n"
        "- หากเป็นโจทย์/ข้อสอบ/คำถามหลายข้อ ให้ขึ้นบรรทัดใหม่เป็นข้อๆ (1., 2., ...) ชัดเจน\n"
        "- ห้ามเกริ่นยาว ห้ามแต่งข้อมูลที่มองไม่เห็นบนจอ\n\n"
        f"คำถาม: {clean_q}"
    )

    answer = ""
    used_model = "injected"
    last_err: Optional[Exception] = None

    if model is not None:
        try:
            resp = model.generate_content([prompt, img])
            answer = (getattr(resp, "text", "") or "").strip()
        except Exception as e:
            last_err = e
    else:
        for candidate in _get_fast_vision_model_chain():
            try:
                m = _load_gemini_model_by_name(candidate)
                if m is None:
                    continue
                resp = m.generate_content([prompt, img], request_options={"timeout": 8})
                text_out = (getattr(resp, "text", "") or "").strip()
                if text_out:
                    answer = text_out
                    used_model = candidate
                    break
            except Exception as e:
                last_err = e
                logger.warning(f"[FAST_SCREEN_QA] {candidate} failed ({type(e).__name__}), trying next fast model...")

    if not answer:
        logger.warning(f"[FAST_SCREEN_QA] All fast vision models failed: {last_err}")
        return {
            "ok": False,
            "error": f"วิเคราะห์หน้าจอไม่สำเร็จ: {last_err}",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "fast_path": True,
        }

    latency_ms = round((time.perf_counter() - t0) * 1000, 1)

    if include_island and answer:
        try:
            from dynamic_island import send_answer_to_island  # type: ignore

            send_answer_to_island(clean_q[:120], answer[:1200])
        except Exception:
            pass

    return {
        "ok": True,
        "question": clean_q,
        "answer": answer,
        "model": used_model,
        "latency_ms": latency_ms,
        "fast_path": True,
    }
