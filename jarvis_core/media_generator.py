"""
jarvis_core/media_generator.py
─────────────────────────────────────────────────────
Text-to-Image generation subsystem with real image payload validation
and automatic multi-provider fallback (Pollinations Flux -> Pollinations Default
-> optional Gemini Imagen). Heavy SDKs are lazily imported to keep boot RAM low.
"""

from __future__ import annotations

import logging
import os
import shutil
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

logger = logging.getLogger("JARVIS.MediaGenerator")


def is_valid_image_bytes(data: bytes) -> bool:
    """Validate real JPEG/PNG/WEBP magic bytes so HTML 503 pages are never saved as .jpg."""
    if not data or len(data) < 256:
        return False
    if data[:3] == b"\xff\xd8\xff":  # JPEG
        return True
    if data[:8] == b"\x89PNG\r\n\x1a\n":  # PNG
        return True
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":  # WEBP
        return True
    return False


def generate_image_with_fallback(
    prompt: str,
    base_dir: str,
    temp_images_dir: Optional[str] = None,
    ngrok_public_url: str = "",
    on_island_notify: Optional[Callable[[str], None]] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Generate an image across the fallback chain and save it under static/generated_images.
    Returns (thai_response_message, metadata_dict_or_none).
    """
    from jarvis_core import reliability as _reliability

    logger.info(f"[Image Generation] Generating image for prompt: {prompt}")
    encoded_prompt = urllib.parse.quote(prompt)
    output_dir = os.path.join(base_dir, "static", "generated_images")
    os.makedirs(output_dir, exist_ok=True)
    filename = f"gen_img_{int(time.time())}.jpg"
    filepath = os.path.join(output_dir, filename)

    providers = [
        (
            "image_pollinations_flux",
            f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true&model=flux",
        ),
        (
            "image_pollinations",
            f"https://image.pollinations.ai/prompt/{encoded_prompt}.jpg?width=1024&height=1024&nologo=true",
        ),
    ]

    image_bytes: Optional[bytes] = None
    used_provider: Optional[str] = None
    used_url = ""
    failures = []

    for prov_name, url in providers:
        t0 = time.perf_counter()
        try:
            logger.debug(f"[Image Generation] Trying {prov_name}: {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as response:  # nosec B310
                ctype = (response.headers.get("Content-Type") or "").lower()
                raw = response.read()
            if ("image/" not in ctype and not is_valid_image_bytes(raw)) or not is_valid_image_bytes(raw):
                raise ValueError(f"invalid image payload (content-type={ctype or 'unknown'}, bytes={len(raw)})")
            lat_ms = (time.perf_counter() - t0) * 1000.0
            _reliability.record_provider_ok(prov_name, latency_ms=lat_ms)
            if failures:
                _reliability.record_fallback(failures[0][0], prov_name, reason=failures[0][1])
            image_bytes = raw
            used_provider = prov_name
            used_url = url
            break
        except Exception as exc:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            _reliability.record_provider_failure(prov_name, exc, latency_ms=lat_ms)
            failures.append((prov_name, str(exc)))
            logger.warning(f"[Image Generation] {prov_name} failed: {exc}")

    # Optional Fallback 3: Gemini Imagen (lazy import, graceful skip if unavailable)
    if image_bytes is None and os.getenv("GEMINI_API_KEY"):
        t0 = time.perf_counter()
        try:
            from google import genai  # type: ignore

            client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
            res = client.models.generate_images(
                model=os.getenv("GEMINI_IMAGEN_MODEL", "imagen-3.0-generate-002"),
                prompt=prompt,
                config={"number_of_images": 1},
            )
            gen_list = getattr(res, "generated_images", None) or []
            if gen_list and getattr(gen_list[0], "image", None) is not None:
                raw = getattr(gen_list[0].image, "image_bytes", None)
                if raw and is_valid_image_bytes(raw):
                    lat_ms = (time.perf_counter() - t0) * 1000.0
                    _reliability.record_provider_ok("image_gemini_imagen", latency_ms=lat_ms)
                    if failures:
                        _reliability.record_fallback(failures[0][0], "image_gemini_imagen", reason=failures[0][1])
                    image_bytes = raw
                    used_provider = "image_gemini_imagen"
        except Exception as exc:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            _reliability.record_provider_failure("image_gemini_imagen", exc, latency_ms=lat_ms)
            failures.append(("image_gemini_imagen", str(exc)))
            logger.warning(f"[Image Generation] image_gemini_imagen failed: {exc}")

    if image_bytes is None:
        detail = "; ".join(f"{n}: {e}" for n, e in failures) or "unknown error"
        logger.error(f"[Image Generation Error] All image providers failed: {detail}")
        return (
            f"ไม่สามารถสร้างรูปภาพได้ชั่วคราวเนื่องจากบริการสร้างภาพภายนอกไม่พร้อมใช้งานครบทุกตัว ({detail}) "
            "กรุณาแจ้งเจ้านายตรงๆ ตามนี้และห้ามเรียกเครื่องมือ generate_image ซ้ำในรอบนี้ครับ",
            None,
        )

    try:
        with open(filepath, "wb") as out_file:
            out_file.write(image_bytes)
        logger.info(f"[Image Generation] Image saved to {filepath} via {used_provider}")

        temp_dir = temp_images_dir or os.path.join(base_dir, "temp_images")
        os.makedirs(temp_dir, exist_ok=True)
        temp_filepath = os.path.join(temp_dir, filename)
        shutil.copy2(filepath, temp_filepath)

        public_url = f"{ngrok_public_url}/temp_images/{filename}" if ngrok_public_url else (used_url or f"/temp_images/{filename}")
        metadata = {
            "filename": filename,
            "filepath": filepath,
            "temp_filepath": temp_filepath,
            "url": public_url,
            "pollinations_url": used_url,
            "provider": used_provider,
            "timestamp": time.time(),
            "prompt": prompt,
        }

        if on_island_notify is not None:
            try:
                on_island_notify(filepath)
            except Exception as ex:
                logger.error(f"[Image Generation] Dynamic Island trigger failed: {ex}")

        fb_note = f" (สลับใช้ตัวสำรอง {used_provider} อัตโนมัติ)" if failures else ""
        msg = (
            f"[WINDOW: Hologram Diagnostic]\n"
            f"✅ สร้างรูปภาพเสร็จเรียบร้อยแล้วครับเจ้านาย!{fb_note}\n"
            f"<img src='{public_url}'>\n"
            f"![Generated Image]({public_url})\n"
            f"Prompt: {prompt}\n"
            f"[END_WINDOW]\n"
            f"รูปภาพถูกสร้างเรียบร้อยและส่งเข้าสมาร์ตโฟนของคุณทาง LINE พร้อมแสดงตัวอย่างบน Dynamic Island แล้วครับ"
        )
        return msg, metadata
    except OSError as e:
        logger.error(f"[Image Generation Save Error]: {e}")
        return (
            f"สร้างรูปได้แต่บันทึกไฟล์ไม่สำเร็จ ({e}) "
            "กรุณาแจ้งเจ้านายตรงๆ ตามนี้และห้ามเรียกเครื่องมือ generate_image ซ้ำในรอบนี้ครับ",
            None,
        )
