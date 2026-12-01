"""
J.A.R.V.I.S. Stark Tech Add-on (Exclusive Capabilities Beyond Generic Bots)
===========================================================================
Modular extension for C:\\JARVIS\\cloud_bot\\jarvis_cloud_bot.py:
  1. /matchscore — Gemini Vision PUBG match screenshot analyzer & automatic Leaderboard points
  2. /recap      — Daily Prophet nightly voice-room conversation summary & quote highlights
  3. /wanted & /prophet — Real-time Pillow PNG poster & newspaper generator with friend Avatars
  4. /translate  — Voice-to-Voice live interpreter helpers (EN / JA / KO / ZH / TH)
  5. /pc         — Founder-only, private-channel-only PC telemetry, screenshot & approval-gated shutdown
"""

from __future__ import annotations

import base64
import datetime
import io
import json
import logging
import os
import random
import re
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests

try:
    from PIL import Image, ImageDraw, ImageFont, ImageGrab, ImageOps
except ImportError:  # pragma: no cover - optional dep
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore
    ImageGrab = None  # type: ignore
    ImageOps = None  # type: ignore

try:
    import psutil
except ImportError:  # pragma: no cover - optional dep
    psutil = None  # type: ignore

logger = logging.getLogger("JARVIS.StarkTech")
_RNG = random.SystemRandom()
CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

COLOR_STARK_CYAN = 0x06B6D4
COLOR_STARK_GOLD = 0xEAB308
COLOR_STARK_GREEN = 0x10B981
COLOR_STARK_CRIMSON = 0xEF4444
COLOR_PROPHET_SEPIA = 0xB45309

TRANSLATE_LANG_CONFIG: Dict[str, Dict[str, str]] = {
    "vi": {"label": "🇻🇳 เวียดนาม (Vietnamese)", "voice": "vi-VN-NamMinhNeural", "alt_voice": "vi-VN-HoaiMyNeural", "gtts": "vi", "target_name": "natural spoken Vietnamese"},
    "ms": {"label": "🇲🇾 มาเลย์ (Malay)", "voice": "ms-MY-OsmanNeural", "alt_voice": "ms-MY-YasminNeural", "gtts": "ms", "target_name": "natural spoken Bahasa Melayu (Malaysian Malay)"},
    "en": {"label": "🇬🇧 อังกฤษ (English — British Butler)", "voice": "en-GB-RyanNeural", "alt_voice": "en-GB-SoniaNeural", "gtts": "en", "target_name": "natural spoken English"},
    "id": {"label": "🇮🇩 อินโดนีเซีย (Indonesian)", "voice": "id-ID-ArdiNeural", "alt_voice": "id-ID-GadisNeural", "gtts": "id", "target_name": "natural spoken Bahasa Indonesia"},
    "fil": {"label": "🇵🇭 ฟิลิปปินส์ / ตากาล็อก (Filipino)", "voice": "fil-PH-AngeloNeural", "alt_voice": "fil-PH-BlessicaNeural", "gtts": "tl", "target_name": "natural spoken Filipino/Tagalog"},
    "lo": {"label": "🇱🇦 ลาว (Lao)", "voice": "lo-LA-ChanthavongNeural", "alt_voice": "lo-LA-KeomanyNeural", "gtts": "", "target_name": "natural spoken Lao"},
    "my": {"label": "🇲🇲 พม่า (Burmese)", "voice": "my-MM-ThihaNeural", "alt_voice": "my-MM-NilarNeural", "gtts": "my", "target_name": "natural spoken Burmese"},
    "km": {"label": "🇰🇭 กัมพูชา / เขมร (Khmer)", "voice": "km-KH-PisethNeural", "alt_voice": "km-KH-SreymomNeural", "gtts": "km", "target_name": "natural spoken Khmer"},
    "ja": {"label": "🇯🇵 ญี่ปุ่น (Japanese)", "voice": "ja-JP-KeitaNeural", "alt_voice": "ja-JP-NanamiNeural", "gtts": "ja", "target_name": "natural spoken Japanese"},
    "ko": {"label": "🇰🇷 เกาหลี (Korean)", "voice": "ko-KR-InJoonNeural", "alt_voice": "ko-KR-SunHiNeural", "gtts": "ko", "target_name": "natural spoken Korean"},
    "zh": {"label": "🇨🇳 จีนกลาง (Mandarin Chinese)", "voice": "zh-CN-YunjianNeural", "alt_voice": "zh-CN-XiaoxiaoNeural", "gtts": "zh-CN", "target_name": "natural spoken Mandarin Chinese"},
    "ru": {"label": "🇷🇺 รัสเซีย (Russian)", "voice": "ru-RU-DmitryNeural", "alt_voice": "ru-RU-SvetlanaNeural", "gtts": "ru", "target_name": "natural spoken Russian"},
    "th": {"label": "🇹🇭 ไทย (Thai)", "voice": "th-TH-NiwatNeural", "alt_voice": "th-TH-PremwadeeNeural", "gtts": "th", "target_name": "natural spoken Thai"},
}

DEFAULT_WANTED_CRIMES: List[str] = [
    "ข้อหาเก็บของฟาร์มคนเดียวไม่แบ่งกระสุนเพื่อน",
    "ข้อหายิงว่าวระยะเผาขน 3 แม็กติด",
    "ข้อหาโดดร่มแยกตี้แล้วตะโกนให้เพื่อนวิ่งไปชุบ",
    "ข้อหาแอบปาระเบิดใส่เพื่อนร่วมทีมโดยอ้างว่ามือลั่น",
    "ข้อหาสิงห้องเสียงจนตีสามแล้วบอกว่าตาสุดท้าย",
    "ข้อหาลักลอบซ่อนสโคป x8 ไว้ในกระเป๋าคนเดียว",
    "ข้อหาขับรถพาเพื่อนทั้งตี้พุ่งชนกำแพงระเบิดยกแก๊ง",
]

FONT_CANDIDATES_BOLD = (
    "C:/Windows/Fonts/LeelaUIb.ttf",
    "C:/Windows/Fonts/tahomabd.ttf",
    "C:/Windows/Fonts/LeelawUI.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)
FONT_CANDIDATES_REG = (
    "C:/Windows/Fonts/LeelawUI.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arial.ttf",
)


def _load_font(size: int, bold: bool = False) -> Any:
    if ImageFont is None:
        return None
    paths = FONT_CANDIDATES_BOLD if bold else FONT_CANDIDATES_REG
    for path in paths:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_text(draw: Any, text: str, font: Any, max_width: int, max_lines: int = 3) -> List[str]:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return []
    lines: List[str] = []
    cur = ""
    # Support both spaced words and continuous Thai strings
    tokens = clean.split(" ") if " " in clean else list(clean)
    sep = " " if " " in clean else ""
    for tok in tokens:
        cand = f"{cur}{sep}{tok}" if cur else tok
        bbox = draw.textbbox((0, 0), cand, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
                if len(lines) >= max_lines:
                    break
                cur = tok
            else:
                # Single long token -> split by char
                sub = ""
                for ch in tok:
                    sb = draw.textbbox((0, 0), sub + ch, font=font)
                    if (sb[2] - sb[0]) <= max_width:
                        sub += ch
                    else:
                        if sub:
                            lines.append(sub)
                            if len(lines) >= max_lines:
                                cur = ""
                                break
                        sub = ch
                if len(lines) < max_lines:
                    cur = sub
    if cur and len(lines) < max_lines:
        lines.append(cur)
    return lines[:max_lines]


def _download_avatar_bytes(avatar_url: str, timeout: float = 6.0) -> Optional[bytes]:
    if not avatar_url or not avatar_url.startswith(("https://cdn.discordapp.com/", "https://media.discordapp.net/")):
        return None
    try:
        r = requests.get(avatar_url, timeout=timeout)
        if 200 <= r.status_code < 300 and r.content and len(r.content) <= 4 * 1024 * 1024:
            return r.content
    except Exception as exc:
        logger.warning(f"[STARK-IMG] Avatar download skipped: {exc}")
    return None


def _open_avatar_square(avatar_bytes: Optional[bytes], size: int, grayscale: bool = False) -> Any:
    if Image is None:
        return None
    if avatar_bytes:
        try:
            im = Image.open(io.BytesIO(avatar_bytes)).convert("RGB")
            im = ImageOps.fit(im, (size, size), method=Image.Resampling.LANCZOS)
            if grayscale:
                im = ImageOps.grayscale(im).convert("RGB")
            return im
        except Exception:
            pass
    # Fallback stark silhouette portrait
    im = Image.new("RGB", (size, size), (38, 44, 58))
    d = ImageDraw.Draw(im)
    d.ellipse((size * 0.28, size * 0.16, size * 0.72, size * 0.60), fill=(180, 190, 205))
    d.pieslice((size * 0.12, size * 0.56, size * 0.88, size * 1.15), 180, 360, fill=(140, 152, 168))
    return im


# ==================== 3. PNG POSTERS (/wanted & /prophet) ====================

def render_wanted_poster_png(
    display_name: str,
    crime: str = "",
    bounty: str = "",
    avatar_bytes: Optional[bytes] = None,
) -> bytes:
    """Renders a 720x960 parchment Wanted Poster PNG in memory with Thai typography."""
    if Image is None:
        raise RuntimeError("ยังไม่ได้ติดตั้ง Pillow สำหรับสร้างภาพครับ")

    W, H = 720, 960
    img = Image.new("RGB", (W, H), (235, 217, 179))
    draw = ImageDraw.Draw(img)

    # Subtle weathered paper grain & borders
    for y in range(0, H, 6):
        shade = 232 + ((y * 7) % 11) - 5
        draw.line([(0, y), (W, y)], fill=(shade, shade - 18, shade - 55), width=2)
    draw.rectangle((22, 22, W - 22, H - 22), outline=(72, 46, 26), width=8)
    draw.rectangle((36, 36, W - 36, H - 36), outline=(120, 82, 46), width=3)

    # Header: WANTED
    f_huge = _load_font(84, bold=True)
    f_sub = _load_font(28, bold=True)
    f_name = _load_font(46, bold=True)
    f_crime = _load_font(28, bold=False)
    f_bounty = _load_font(42, bold=True)
    f_foot = _load_font(20, bold=False)

    draw.text((W // 2, 92), "WANTED", fill=(58, 32, 16), font=f_huge, anchor="mm")
    draw.text((W // 2, 152), "— DEAD OR ALIVE • SANIOR'S 9¾ —", fill=(115, 65, 30), font=f_sub, anchor="mm")

    # Framed Portrait
    box_s = 400
    px = (W - box_s) // 2
    py = 185
    draw.rectangle((px - 10, py - 10, px + box_s + 10, py + box_s + 10), fill=(72, 46, 26))
    portrait = _open_avatar_square(avatar_bytes, box_s, grayscale=False)
    # Apply slight warm sepia tint blend
    warm = Image.new("RGB", (box_s, box_s), (220, 185, 130))
    portrait = Image.blend(portrait, warm, 0.16)
    img.paste(portrait, (px, py))

    # Name
    clean_name = re.sub(r"[\r\n]+", " ", (display_name or "UNKNOWN").strip())[:24]
    draw.text((W // 2, 642), clean_name, fill=(45, 24, 12), font=f_name, anchor="mm")
    draw.line([(90, 678), (W - 90, 678)], fill=(110, 72, 38), width=3)

    # Crime text (wrapped up to 2 lines)
    crime_txt = (crime or "").strip() or _RNG.choice(DEFAULT_WANTED_CRIMES)
    c_lines = _wrap_text(draw, crime_txt, f_crime, W - 120, max_lines=2)
    cy = 716
    for ln in c_lines:
        draw.text((W // 2, cy), ln, fill=(80, 42, 20), font=f_crime, anchor="mm")
        cy += 38

    # Bounty amount
    bounty_txt = (bounty or "").strip()
    if not bounty_txt:
        amt = _RNG.choice(["99,000,000", "420,000,000", "777,777,777", "1,500,000,000", "3,000,000,000", "50"])
        bounty_txt = f"฿ {amt} BERRY"
    draw.rectangle((95, 804, W - 95, 874), fill=(58, 32, 16))
    draw.text((W // 2, 839), bounty_txt[:28], fill=(250, 224, 145), font=f_bounty, anchor="mm")

    draw.text((W // 2, 908), "ISSUED BY J.A.R.V.I.S. • MINISTRY OF STARK SECURITY", fill=(115, 78, 45), font=f_foot, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def render_daily_prophet_png(
    display_name: str,
    headline: str,
    subtext: str = "",
    avatar_bytes: Optional[bytes] = None,
) -> bytes:
    """Renders an 800x980 vintage 'THE DAILY PROPHET' newspaper front page PNG in memory."""
    if Image is None:
        raise RuntimeError("ยังไม่ได้ติดตั้ง Pillow สำหรับสร้างภาพครับ")

    W, H = 800, 980
    img = Image.new("RGB", (W, H), (236, 229, 212))
    draw = ImageDraw.Draw(img)

    # Outer double border
    draw.rectangle((20, 20, W - 20, H - 20), outline=(28, 25, 22), width=6)
    draw.rectangle((32, 32, W - 32, H - 32), outline=(28, 25, 22), width=2)

    f_mast = _load_font(62, bold=True)
    f_meta = _load_font(20, bold=True)
    f_head = _load_font(44, bold=True)
    f_sub = _load_font(26, bold=False)
    f_cap = _load_font(24, bold=True)

    # Masthead banner
    draw.rectangle((42, 44, W - 42, 142), fill=(26, 24, 22))
    draw.text((W // 2, 93), "THE DAILY PROPHET", fill=(242, 234, 214), font=f_mast, anchor="mm")

    bkk = datetime.timezone(datetime.timedelta(hours=7))
    now_str = datetime.datetime.now(bkk).strftime("%d %b %Y • %H:%M BKK")
    draw.line([(42, 154), (W - 42, 154)], fill=(28, 25, 22), width=2)
    draw.text((54, 170), "SANIOR'S 9¾ EXCLUSIVE EDITION", fill=(40, 36, 32), font=f_meta, anchor="lm")
    draw.text((W - 54, 170), now_str, fill=(40, 36, 32), font=f_meta, anchor="rm")
    draw.line([(42, 188), (W - 42, 188)], fill=(28, 25, 22), width=4)

    # Headline (up to 2 lines)
    hl_lines = _wrap_text(draw, headline or f"ช็อกฮอกวอตส์! พบ {display_name} ก่อเหตุสุดปั่น!", f_head, W - 100, max_lines=2)
    hy = 232
    for ln in hl_lines:
        draw.text((W // 2, hy), ln, fill=(20, 18, 16), font=f_head, anchor="mm")
        hy += 54

    # Vintage grayscale photo in center
    pic_s = 410
    px = (W - pic_s) // 2
    py = max(325, hy + 10)
    draw.rectangle((px - 8, py - 8, px + pic_s + 8, py + pic_s + 8), outline=(28, 25, 22), width=5)
    photo = _open_avatar_square(avatar_bytes, pic_s, grayscale=True)
    img.paste(photo, (px, py))

    # Photo caption
    cap_y = py + pic_s + 34
    draw.text((W // 2, cap_y), f"ผู้ต้องสงสัยหลักในข่าว: {display_name[:28]}", fill=(55, 48, 40), font=f_cap, anchor="mm")
    draw.line([(70, cap_y + 24), (W - 70, cap_y + 24)], fill=(90, 82, 72), width=2)

    # Subtext column
    body_txt = (subtext or "").strip() or "แหล่งข่าววงในรายงานว่าเหตุการณ์เกิดขึ้นท่ามกลางเสียงหัวเราะในห้องเสียง ด้าน J.A.R.V.I.S. เก็บหลักฐานไว้ครบทุกคำพูดแล้ว"
    s_lines = _wrap_text(draw, body_txt, f_sub, W - 110, max_lines=3)
    sy = cap_y + 54
    for ln in s_lines:
        draw.text((W // 2, sy), ln, fill=(40, 36, 32), font=f_sub, anchor="mm")
        sy += 36

    draw.text((W // 2, H - 46), "PRINTED BY J.A.R.V.I.S. PRESS • PRICE: 1 KNUT", fill=(75, 68, 60), font=f_meta, anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ==================== 1. VISION MATCH SCORE JUDGE (/matchscore) ====================

def analyze_match_screenshot(
    image_url: str,
    mime_type: str,
    submitter_name: str,
    note: str = "",
    gemini_key: str = "",
    timeout: float = 18.0,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Uses Gemini Vision to read a PUBG / game end-of-match screenshot and extract placement,
    kills, damage, MVP, and a witty Stark-style Thai commentary.
    """
    gkey = (gemini_key or os.getenv("GEMINI_API_KEY") or "").strip()
    if not gkey:
        return False, "ยังไม่ได้ตั้งค่า `GEMINI_API_KEY` สำหรับระบบอ่านภาพครับ", {}

    try:
        r_img = requests.get(image_url, timeout=10.0)
        if not (200 <= r_img.status_code < 300) or not r_img.content or len(r_img.content) > 8 * 1024 * 1024:
            return False, "ดาวน์โหลดรูปหน้าจอเกมไม่สำเร็จ (หรือไฟล์ใหญ่เกิน 8 MB ครับ)", {}
        b64 = base64.b64encode(r_img.content).decode("ascii")
    except Exception as exc:
        return False, f"ดาวน์โหลดรูปไม่สำเร็จ: {exc}", {}

    prompt = (
        f"วิเคราะห์ภาพสกรีนช็อตสรุปผลการเล่นเกม (เช่น PUBG, Valorant, RoV ฯลฯ) ที่ส่งโดย '{submitter_name}'"
        + (f" (หมายเหตุ: {note[:100]})" if note else "")
        + "\nอ่านตัวเลขจริงจากภาพเท่านั้น ห้ามเดาตัวเลขที่มองไม่เห็น\n"
        "ตอบกลับเป็น JSON เท่านั้นตามโครงสร้างนี้:\n"
        '{"is_match_screen": true, "game": "PUBG", "placement": 1, "total_teams": 25, '
        '"players": [{"name": "ชื่อในเกม", "kills": 5, "damage": 620, "assists": 2}], '
        '"mvp": "ชื่อคนที่แบกสุด", "roast": "คอมเมนต์ภาษาไทยสไตล์ J.A.R.V.I.S. 1-2 ประโยค ชมคนแบกและแซวคนทำดาเมจต่ำแบบสุภาพปนกวน"}'
    )
    payload = {
        "contents": [{
            "role": "user",
            "parts": [
                {"text": prompt},
                {"inlineData": {"mimeType": mime_type or "image/png", "data": b64}},
            ],
        }],
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 900},
    }

    raw_text = ""
    for model in ("gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"):
        try:
            p_cur = json.loads(json.dumps(payload))
            if "2.5" in model:
                p_cur["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": gkey},
                headers={"Content-Type": "application/json"},
                json=p_cur,
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                parts = (((resp.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                raw_text = "".join(p.get("text", "") for p in parts).strip()
                if raw_text:
                    break
        except Exception as exc:
            logger.warning(f"[STARK-MATCH] Vision {model} error: {exc}")

    if not raw_text:
        return False, "ระบบอ่านภาพไม่ตอบสนองชั่วคราว ลองส่งใหม่อีกครั้งนะครับ", {}

    m = re.search(r"\{[\s\S]*\}", raw_text)
    if not m:
        return False, "อ่านข้อมูลตารางคะแนนจากรูปไม่ชัดเจน ลองแคปให้เห็นอันดับและสถิติชัดๆ นะครับ", {}
    try:
        data = json.loads(m.group(0))
    except Exception:
        return False, "แปลงผลวิเคราะห์ภาพไม่สำเร็จครับ ลองส่งใหม่อีกครั้ง", {}

    if not isinstance(data, dict) or not data.get("is_match_screen", True):
        return False, "ภาพนี้ดูเหมือนไม่ใช่หน้าจอสรุปจบเกมนะครับท่าน ลองส่งหน้าสรุปอันดับ/Kill/Damage ดูครับ", {}

    return True, "", data


def compute_match_reward_points(data: Dict[str, Any]) -> Tuple[int, str]:
    """Calculates fair capped Leaderboard bonus points (5–40 pts) from parsed match stats."""
    try:
        placement = int(data.get("placement") or 0)
    except Exception:
        placement = 0
    players = data.get("players") if isinstance(data.get("players"), list) else []
    total_kills = 0
    max_dmg = 0
    for pl in players:
        if not isinstance(pl, dict):
            continue
        try:
            total_kills += max(0, int(pl.get("kills") or 0))
        except Exception:
            pass
        try:
            max_dmg = max(max_dmg, int(pl.get("damage") or 0))
        except Exception:
            pass

    if placement == 1:
        base, badge = 25, "🍗 Winner Winner Chicken Dinner (#1)!"
    elif 2 <= placement <= 3:
        base, badge = 15, f"🥈 เกือบกินไก่! อันดับ #{placement}"
    elif 4 <= placement <= 10:
        base, badge = 10, f"🔥 Top 10! อันดับ #{placement}"
    else:
        base, badge = 5, (f"🪂 จบอันดับ #{placement}" if placement > 0 else "🎮 จบแมตช์แล้ว!")

    kill_bonus = min(15, total_kills)
    pts = min(40, base + kill_bonus)
    return pts, badge


# ==================== 2. VOICE RECAP (/recap) ====================

def build_voice_recap_embed(
    entries: List[Tuple[str, str, str]],
    llm_fn: Callable[..., str],
) -> Dict[str, Any]:
    """Generates a hilarious, crisp Daily Prophet Nightly Recap embed from voice transcript lines."""
    if not entries:
        return {
            "title": "🗞️ The Daily Prophet — Nightly Voice Recap",
            "description": "ยังไม่มีข้อความเสียงที่ถูกจดบันทึกไว้เลยครับ ลองพูดคุยในห้องเสียงสักพักแล้วค่อยกดสรุปนะครับ!",
            "color": COLOR_PROPHET_SEPIA,
        }

    transcript_text = "\n".join(f"[{ts}] {speaker}: {txt}" for ts, speaker, txt in entries[-100:])
    prompt = (
        "คุณคือบรรณาธิการหนังสือพิมพ์ The Daily Prophet แห่งเซิร์ฟเวอร์ SANIOR's 9¾ (สไตล์ J.A.R.V.I.S. สุภาพปนกวน)\n"
        "จากบทสนทนาจริงในห้องเสียงด้านล่าง ให้สรุปเป็นข่าวหน้าหนึ่งสั้นกระชับ อ่านสนุก:\n"
        "1. 📰 **พาดหัวข่าวเด็ดประจำคืนนี้** (1 บรรทัด)\n"
        "2. 📌 **สรุปเรื่องที่แก๊งคุยกัน & นัดหมาย** (2–4 ข้อสั้นๆ)\n"
        "3. 💬 **คำคม/ประโยคเด็ดประจำวง** (หยิบ 1–3 ประโยคจริงที่ฮาหรือเด่นที่สุดพร้อมชื่อคนพูด)\n"
        "ห้ามแต่งเรื่องที่ไม่ได้พูดจริง:\n\n"
        f"{transcript_text[:3500]}"
    )
    msgs = [
        {"role": "system", "content": "You summarize Thai Discord voice conversations accurately and wittily."},
        {"role": "user", "content": prompt},
    ]
    try:
        try:
            summary = llm_fn(msgs, timeout=16.0, max_rounds=1)
        except TypeError:
            summary = llm_fn(msgs)
    except Exception as exc:
        summary = f"สรุปอัตโนมัติไม่สำเร็จ ({exc}) — บันทึกได้ทั้งหมด {len(entries)} ประโยคครับ"

    speakers = sorted({spk for _, spk, _ in entries})
    return {
        "title": "🗞️ The Daily Prophet — สรุปวงเม้าท์ประจำคืนนี้!",
        "description": (summary or "สรุปไม่สำเร็จ")[:3800],
        "color": COLOR_PROPHET_SEPIA,
        "footer": {"text": f"กลั่นจาก {len(entries)} ประโยค • ผู้ร่วมวง: {', '.join(speakers[:8])} • ข้อมูลเสียงถูกลบจาก RAM แล้ว"},
    }


# ==================== 4. LIVE VOICE TRANSLATOR (/translate) ====================

def translate_voice_utterance(
    text: str,
    target_lang: str,
    llm_fn: Callable[..., str],
) -> str:
    """Translates a spoken utterance cleanly into the target language for immediate TTS playback."""
    cfg = TRANSLATE_LANG_CONFIG.get(target_lang)
    if not cfg or not (text or "").strip() or not callable(llm_fn):
        return ""
    msgs = [
        {
            "role": "system",
            "content": (
                f"You are a fast real-time voice interpreter. Translate the speaker's line into {cfg['target_name']}. "
                "Output ONLY the natural translated spoken sentence, with zero quotes, notes, or explanations."
            ),
        },
        {"role": "user", "content": text.strip()[:300]},
    ]
    try:
        try:
            out = llm_fn(msgs, timeout=7.0, max_rounds=1, temperature=0.2)
        except TypeError:
            try:
                out = llm_fn(msgs, timeout=7.0, max_rounds=1)
            except TypeError:
                out = llm_fn(msgs)
        return re.sub(r"\s+", " ", (out or "").strip()).strip('"\' ')[:300]
    except Exception as exc:
        logger.warning(f"[STARK-TRANS] Translate error: {exc}")
        return ""


def translate_with_pronunciation(
    text: str,
    target_lang: str,
    llm_fn: Callable[..., str],
) -> Dict[str, str]:
    """
    Translates any phrase (including PUBG/gaming callouts) into target_lang AND provides
    accurate Thai phonetic reading (คำอ่านภาษาไทย) + romanization + usage note.
    """
    cfg = TRANSLATE_LANG_CONFIG.get(target_lang)
    clean = re.sub(r"\s+", " ", (text or "").strip())[:300]
    if not cfg or not clean or not callable(llm_fn):
        return {}
    prompt = (
        f"แปลข้อความนี้เป็นภาษา {cfg['label']} ({cfg['target_name']}) ให้เป็นธรรมชาติแบบคนท้องถิ่น/เกมเมอร์พูดกันจริง "
        "(ถ้าเป็นคำศัพท์เกมอย่าง ชุบ/น็อก/วงบีบ/ฟาร์ม/ศัตรู ให้แปลตามสำนวนเกมเมอร์ที่ใช้จริง)\n"
        f"ข้อความต้นฉบับ: \"{clean}\"\n"
        "ตอบเป็น JSON เท่านั้น ห้ามอธิบายนอก JSON:\n"
        '{"translated": "คำแปลภาษาปลายทาง", "thai_reading": "คำอ่านออกเสียงเป็นภาษาไทยที่คนไทยอ่านตามแล้วพูดได้เลย (ใส่วรรณยุกต์ใกล้เคียงเสียงจริง)", '
        '"romanized": "คำอ่านอักษรโรมัน/พินอิน/โรมาจิ (ถ้าภาษาปลายทางใช้อักษรโรมันอยู่แล้วใส่เว้นว่างได้)", '
        '"note": "คำแนะนำสั้นๆ 1 ประโยค (ถ้ามี)"}'
    )
    msgs = [
        {"role": "system", "content": "You are an expert multilingual translator and Thai phonetic pronunciation coach. Output ONLY valid JSON."},
        {"role": "user", "content": prompt},
    ]
    raw = ""
    try:
        try:
            raw = llm_fn(msgs, timeout=10.0, max_rounds=1, prefer_gemini=True, temperature=0.2)
        except TypeError:
            try:
                raw = llm_fn(msgs, timeout=10.0, max_rounds=1)
            except TypeError:
                raw = llm_fn(msgs)
    except Exception as exc:
        logger.warning(f"[STARK-SAY] LLM translate error: {exc}")
        return {}
    if not raw:
        return {}
    m = re.search(r"\{[\s\S]*\}", raw)
    if m:
        try:
            obj = json.loads(m.group(0))
            if isinstance(obj, dict) and str(obj.get("translated") or "").strip():
                return {
                    "translated": str(obj.get("translated") or "").strip()[:300],
                    "thai_reading": str(obj.get("thai_reading") or "").strip()[:300],
                    "romanized": str(obj.get("romanized") or "").strip()[:240],
                    "note": str(obj.get("note") or "").strip()[:240],
                }
        except Exception:
            pass
    # Plain fallback if model answered without JSON wrapper
    fallback_txt = re.sub(r"\s+", " ", raw.strip()).strip('"\' ')[:300]
    return {"translated": fallback_txt, "thai_reading": "", "romanized": "", "note": ""} if fallback_txt else {}


def _fetch_gtts_mp3_bytes(text: str, lang_code: str, timeout: float = 6.0) -> bytes:
    """Zero-auth Google Translate TTS MP3 fallback when Microsoft Edge TTS drops a WebSocket."""
    clean = re.sub(r"\s+", " ", (text or "").strip())[:200]
    if not clean or not lang_code:
        return b""
    try:
        r = requests.get(
            "https://translate.google.com/translate_tts",
            params={"ie": "UTF-8", "client": "tw-ob", "tl": lang_code, "q": clean},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=timeout,
        )
        ctype = str(r.headers.get("content-type") or "").lower()
        if 200 <= r.status_code < 300 and r.content and ("audio" in ctype or len(r.content) > 500):
            return r.content
    except Exception as exc:
        logger.warning(f"[STARK-TTS] gTTS fallback error ({lang_code}): {exc}")
    return b""


_EDGE_SAY_COOLDOWN_UNTIL: Dict[str, float] = {}


def synthesize_edge_mp3_bytes(
    text: str,
    voice: str,
    rate: str = "+0%",
    timeout: float = 10.0,
    alt_voice: str = "",
    gtts_lang: str = "",
) -> bytes:
    """Resilient 3-tier MP3 synthesizer: Edge primary -> Edge alt/retry -> Google Translate TTS."""
    clean = re.sub(r"\s+", " ", (text or "").strip())[:320]
    if not clean:
        return b""

    candidates: List[str] = []
    if voice:
        candidates.append(voice)
    if alt_voice and alt_voice != voice:
        candidates.append(alt_voice)

    now_m = time.monotonic()
    for v_cand in candidates:
        if now_m < _EDGE_SAY_COOLDOWN_UNTIL.get(v_cand, 0.0):
            continue
        try:
            import asyncio
            import edge_tts  # type: ignore

            async def _gen(vc: str = v_cand) -> bytes:
                kw: Dict[str, Any] = {"voice": vc}
                if rate and rate != "+0%":
                    kw["rate"] = rate
                comm = edge_tts.Communicate(clean, **kw)
                chunks: List[bytes] = []
                async for chunk in comm.stream():
                    if chunk.get("type") == "audio" and chunk.get("data"):
                        chunks.append(chunk["data"])
                return b"".join(chunks)

            loop = asyncio.new_event_loop()
            try:
                data = loop.run_until_complete(asyncio.wait_for(_gen(), timeout=min(timeout, 6.0)))
                if data:
                    return data
            finally:
                loop.close()
        except Exception as exc:
            if gtts_lang or (alt_voice and alt_voice != v_cand):
                _EDGE_SAY_COOLDOWN_UNTIL[v_cand] = time.monotonic() + 300.0
            logger.warning(f"[STARK-SAY] Edge MP3 synthesis error ({v_cand}): {exc}")

    if gtts_lang:
        fb = _fetch_gtts_mp3_bytes(clean, gtts_lang, timeout=min(timeout, 6.0))
        if fb:
            logger.info(f"[STARK-SAY] Used gTTS fallback ({gtts_lang}, {len(fb)} bytes)")
            return fb
    return b""


# ==================== 5. FOUNDER REMOTE PC CONTROL (/pc) ====================

def _query_nvidia_gpu_line() -> str:
    try:
        p = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,temperature.gpu,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=3.0,
            creationflags=CREATE_NO_WINDOW,
        )
        if p.returncode == 0 and p.stdout.strip():
            parts = [x.strip() for x in p.stdout.strip().splitlines()[0].split(",")]
            if len(parts) >= 5:
                return f"🎮 **GPU:** {parts[0]} • `{parts[1]}°C` • Load `{parts[2]}%` • VRAM `{parts[3]}/{parts[4]} MB`"
    except Exception:
        pass
    return ""


def collect_pc_telemetry_embed() -> Dict[str, Any]:
    """Collects live Windows host CPU, RAM, GPU, Disk, Uptime & Top 5 processes for Founder."""
    if psutil is None:
        return {"title": "🖥️ Stark PC Telemetry", "description": "ไม่พบแพ็กเกจ `psutil` ในระบบครับ", "color": COLOR_STARK_CRIMSON}

    cpu_pct = psutil.cpu_percent(interval=0.25)
    vm = psutil.virtual_memory()
    ram_used_gb = vm.used / (1024 ** 3)
    ram_tot_gb = vm.total / (1024 ** 3)
    boot_ts = psutil.boot_time()
    up_sec = max(0, int(time.time() - boot_ts))
    up_h, rem = divmod(up_sec, 3600)
    up_m = rem // 60

    disk_lines: List[str] = []
    for drv in ("C:\\", "D:\\", "E:\\"):
        if os.path.exists(drv):
            try:
                du = psutil.disk_usage(drv)
                free_gb = du.free / (1024 ** 3)
                tot_gb = du.total / (1024 ** 3)
                disk_lines.append(f"`{drv[0]}:` เหลือ `{free_gb:.1f} / {tot_gb:.0f} GB` ({du.percent:.0f}%)")
            except Exception:
                pass

    procs: List[Tuple[float, str]] = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            mi = p.info.get("memory_info")
            mb = (mi.rss / (1024 ** 2)) if mi else 0.0
            procs.append((mb, str(p.info.get("name") or "?")))
        except Exception:
            continue
    procs.sort(key=lambda x: -x[0])
    top_str = ", ".join(f"`{nm}` ({mb:.0f}MB)" for mb, nm in procs[:5])

    lines = [
        f"⚡ **CPU:** `{cpu_pct:.1f}%` ({psutil.cpu_count(logical=True)} threads)",
        f"🧠 **RAM:** `{ram_used_gb:.1f} / {ram_tot_gb:.1f} GB` (`{vm.percent:.0f}%`)",
    ]
    gpu_ln = _query_nvidia_gpu_line()
    if gpu_ln:
        lines.append(gpu_ln)
    if disk_lines:
        lines.append("💾 **Disk:** " + " • ".join(disk_lines))
    lines.append(f"⏱️ **Uptime:** `{up_h} ชม. {up_m} นาที`")
    if top_str:
        lines.append(f"📊 **Top RAM:** {top_str}")

    return {
        "title": "🖥️ Stark Mainframe — Live PC Telemetry",
        "description": "\n".join(lines),
        "color": COLOR_STARK_CYAN,
        "footer": {"text": "J.A.R.V.I.S. Founder Secure Telemetry • เฉพาะห้องลับ"},
    }


def capture_pc_screenshot_png(max_width: int = 1600) -> bytes:
    """Captures the current Windows desktop screen as a crisp resized PNG."""
    if ImageGrab is None or Image is None:
        raise RuntimeError("ไม่พบ Pillow ImageGrab สำหรับแคปหน้าจอครับ")
    shot = ImageGrab.grab(all_screens=False)
    if shot.width > max_width:
        ratio = max_width / float(shot.width)
        shot = shot.resize((max_width, max(1, int(shot.height * ratio))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    shot.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


# ==================== MANAGER CLASS ====================

class JarvisStarkTechManager:
    """Coordinates /matchscore, /wanted, /prophet, /recap, /translate, and /pc approvals."""

    def __init__(self, bot: Any) -> None:
        self._bot = bot
        self._lock = threading.RLock()
        self._match_cooldown: Dict[str, float] = {}
        self._pending_pc_actions: Dict[str, Dict[str, Any]] = {}
        self._say_cache: Dict[str, Dict[str, Any]] = {}

    def handle_say(
        self,
        uid: str,
        uname: str,
        text: str,
        lang_key: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]], Optional[List[Dict[str, Any]]], bytes, str, str, str]:
        cfg = TRANSLATE_LANG_CONFIG.get(lang_key)
        if not cfg:
            return False, "ไม่รองรับภาษานี้ครับ", None, None, b"", "", "", ""
        llm_fn = getattr(self._bot, "_llm_fn", None)
        res = translate_with_pronunciation(text, lang_key, llm_fn)
        translated = res.get("translated") or ""
        if not translated:
            return False, "แปลข้อความนี้ไม่สำเร็จชั่วคราว ลองส่งใหม่อีกครั้งนะครับ", None, None, b"", "", "", ""

        voice_name = cfg["voice"]
        alt_voice = cfg.get("alt_voice", "")
        gtts_lang = cfg.get("gtts", "")
        mp3_bytes = synthesize_edge_mp3_bytes(
            translated,
            voice=voice_name,
            rate="+0%",
            alt_voice=alt_voice,
            gtts_lang=gtts_lang,
        )
        sid = uuid.uuid4().hex[:8]
        with self._lock:
            self._say_cache[sid] = {
                "lang": lang_key,
                "translated": translated,
                "voice": voice_name,
                "alt_voice": alt_voice,
                "gtts": gtts_lang,
                "created_at": time.time(),
            }
            if len(self._say_cache) > 40:
                oldest = sorted(self._say_cache.items(), key=lambda kv: float(kv[1].get("created_at", 0.0)))
                for k, _ in oldest[:-40]:
                    self._say_cache.pop(k, None)

        lines = [
            f"📝 **ต้นฉบับ:** {text.strip()[:200]}",
            f"🗣️ **คำแปล ({cfg['label']}):**\n### `{translated}`",
        ]
        if res.get("thai_reading"):
            lines.append(f"📖 **คำอ่านไทย:** **`{res['thai_reading']}`**")
        if res.get("romanized") and res["romanized"].lower() != translated.lower():
            lines.append(f"🔤 **คำอ่านสากล:** *{res['romanized']}*")
        if res.get("note"):
            lines.append(f"💡 *เกร็ดเพิ่มเติม:* {res['note']}")

        embed = {
            "title": f"🌐 J.A.R.V.I.S. Pronunciation Coach • {cfg['label']}",
            "description": "\n".join(lines),
            "color": COLOR_STARK_CYAN,
            "footer": {"text": "กด ▶ ไฟล์เสียง MP3 ด้านล่าง หรือกด 🔊 ให้ออกเสียงในห้องเสียงได้เลยครับ!"},
        }
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 1, "label": "🔊 ออกเสียงในห้องเสียง", "custom_id": f"jarvis:say:{sid}:speak"},
            ],
        }]
        fname = f"say_{lang_key}_{sid}.mp3"
        return True, "", embed, comps, mp3_bytes, fname, translated, voice_name

    def handle_say_button(self, custom_id: str, int_id: str, int_token: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4 or parts[3] != "speak":
            return
        sid = parts[2]
        with self._lock:
            item = self._say_cache.get(sid)
        if not item:
            self._bot.respond_interaction(int_id, int_token, content="⏳ คำแปลนี้หมดอายุแล้วครับ พิมพ์ `/say` ใหม่ได้เลย!", ephemeral=True)
            return
        vmgr = getattr(self._bot, "_voice_mgr", None)
        if vmgr is None or getattr(vmgr, "_vc", None) is None:
            self._bot.respond_interaction(int_id, int_token, content="🔇 บอทยังไม่ได้อยู่ในห้องเสียงครับ (กดเล่นไฟล์ MP3 ด้านบน หรือพิมพ์ `/join` ก่อนนะ)", ephemeral=True)
            return
        self._bot.respond_interaction(int_id, int_token, content=f"🔊 กำลังออกเสียง **`{item['translated'][:80]}`** ในห้องเสียงครับ!", ephemeral=True)
        threading.Thread(
            target=vmgr.speak_foreign_tts,
            args=(item["translated"], item["voice"], item["lang"] != "th"),
            kwargs={"alt_voice": item.get("alt_voice", ""), "gtts_lang": item.get("gtts", "")},
            daemon=True,
            name="jarvis_say_replay",
        ).start()

    def handle_matchscore(
        self,
        uid: str,
        uname: str,
        image_url: str,
        mime_type: str,
        note: str = "",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        now = time.monotonic()
        with self._lock:
            last = self._match_cooldown.get(str(uid), 0.0)
            if now - last < 90.0:
                wait_s = int(90.0 - (now - last))
                return False, f"⏳ รออีก `{wait_s}` วินาทีก่อนส่งผลแมตช์รอบถัดไปนะครับ", None

        disp = self._bot._get_preferred_name(uid, uname) if hasattr(self._bot, "_get_preferred_name") else uname
        ok, err, data = analyze_match_screenshot(image_url, mime_type, disp, note=note)
        if not ok:
            return False, err, None

        pts, badge = compute_match_reward_points(data)
        with self._lock:
            self._match_cooldown[str(uid)] = time.monotonic()

        # Award points cleanly via GamesManager or Bot scores
        games_mgr = getattr(self._bot, "_games_mgr", None)
        if games_mgr is not None and hasattr(games_mgr, "_award_points"):
            new_total = games_mgr._award_points(uid, disp, pts, count_correct=True)
        else:
            with self._bot._lock:
                sc = self._bot._scores.setdefault(str(uid), {"name": disp, "points": 0, "correct": 0})
                sc["name"] = disp
                sc["points"] = int(sc.get("points", 0)) + pts
                new_total = int(sc["points"])
                self._bot._save_state_unlocked()

        game_nm = str(data.get("game") or "PUBG")[:40]
        mvp = str(data.get("mvp") or "").strip()
        roast = str(data.get("roast") or "เล่นได้ดีมากครับ!").strip()
        players = data.get("players") if isinstance(data.get("players"), list) else []
        p_lines: List[str] = []
        for pl in players[:6]:
            if not isinstance(pl, dict):
                continue
            p_nm = str(pl.get("name") or "Player")[:28]
            k = pl.get("kills", "-")
            dmg = pl.get("damage", "-")
            a = pl.get("assists", "")
            a_str = f" • Assists `{a}`" if a not in ("", None) else ""
            crown = " 👑" if mvp and mvp.lower() in p_nm.lower() else ""
            p_lines.append(f"• **{p_nm}**{crown}: Kills `{k}` • Damage `{dmg}`{a_str}")

        desc = (
            f"### {badge}\n"
            + ("\n".join(p_lines) + "\n\n" if p_lines else "\n")
            + (f"🏆 **MVP:** `{mvp}`\n" if mvp else "")
            + f"🎙️ **ความเห็น J.A.R.V.I.S.:** *{roast}*\n\n"
            + f"🎁 <@{uid}> (**{disp}**) รับโบนัสแมตช์นี้ **`+{pts}` แต้ม** *(สะสม `{new_total}` แต้ม)*"
        )
        embed = {
            "title": f"📸 J.A.R.V.I.S. Vision Match Judge • {game_nm}",
            "description": desc,
            "color": COLOR_STARK_GOLD if int(data.get("placement") or 0) == 1 else COLOR_STARK_GREEN,
            "thumbnail": {"url": image_url},
            "footer": {"text": "วิเคราะห์สถิติอัตโนมัติด้วย Gemini Vision • แต้มรวมเข้าถ้วยบ้านฮอกวอตส์แล้ว!"},
        }
        return True, "", embed

    def build_poster_png(
        self,
        kind: str,
        target_uid: str,
        target_name: str,
        avatar_url: str = "",
        text1: str = "",
        text2: str = "",
    ) -> Tuple[bytes, str, Dict[str, Any]]:
        disp = self._bot._get_preferred_name(target_uid, target_name) if hasattr(self._bot, "_get_preferred_name") else target_name
        av_bytes = _download_avatar_bytes(avatar_url) if avatar_url else None
        if kind == "wanted":
            png = render_wanted_poster_png(disp, crime=text1, bounty=text2, avatar_bytes=av_bytes)
            fname = f"wanted_{target_uid}.png"
            embed = {
                "title": f"🏴‍☠️ ใบประกาศจับด่วน — {disp}!",
                "color": COLOR_PROPHET_SEPIA,
                "image": {"url": f"attachment://{fname}"},
                "footer": {"text": "J.A.R.V.I.S. Wanted Press • SANIOR’s 9¾"},
            }
            return png, fname, embed

        png = render_daily_prophet_png(disp, headline=text1, subtext=text2, avatar_bytes=av_bytes)
        fname = f"prophet_{target_uid}.png"
        embed = {
            "title": f"🗞️ ข่าวด่วนหน้าหนึ่ง Daily Prophet — {disp}!",
            "color": COLOR_PROPHET_SEPIA,
            "image": {"url": f"attachment://{fname}"},
            "footer": {"text": "The Daily Prophet • SANIOR’s 9¾ Exclusive"},
        }
        return png, fname, embed

    def create_pc_shutdown_approval(self, uid: str, minutes: int) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        mins = max(1, min(360, int(minutes or 30)))
        aid = uuid.uuid4().hex[:8]
        with self._lock:
            self._pending_pc_actions[aid] = {
                "id": aid,
                "owner_id": str(uid),
                "action": "shutdown_timer",
                "minutes": mins,
                "created_at": time.time(),
            }
        embed = {
            "title": "🛡️ Stark Security Gate — ยืนยันตั้งเวลาปิดเครื่อง PC",
            "description": (
                f"คำสั่ง: **ตั้งเวลาปิดเครื่อง Windows อัตโนมัติในอีก `{mins}` นาที**\n"
                f"(`shutdown /s /t {mins * 60}`)\n\n"
                "⚠️ กรุณากดยืนยันด้านล่างเพื่อดำเนินการครับท่าน *(ยกเลิกทีหลังได้ด้วย `/pc action:cancel_shutdown`)*"
            ),
            "color": COLOR_STARK_CRIMSON,
            "footer": {"text": f"Approval ID: {aid} • เฉพาะ Founder เท่านั้น"},
        }
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 4, "label": f"✅ ยืนยันปิดเครื่องใน {mins} นาที", "custom_id": f"jarvis:pc:{aid}:approve"},
                {"type": 2, "style": 2, "label": "❌ ยกเลิก", "custom_id": f"jarvis:pc:{aid}:cancel"},
            ],
        }]
        return embed, comps

    def handle_pc_button(self, custom_id: str, int_id: str, int_token: str, uid: str) -> None:
        if not self._bot._is_owner(uid):
            self._bot.respond_interaction(int_id, int_token, content="🛡️ สงวนสิทธิ์เฉพาะ Founder เท่านั้นครับ", ephemeral=True)
            return
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        aid, action = parts[2], parts[3]
        with self._lock:
            item = self._pending_pc_actions.pop(aid, None)
        if not item:
            self._bot.respond_interaction(int_id, int_token, content="⏳ คำขออนุมัตินี้หมดอายุหรือดำเนินการไปแล้วครับ", ephemeral=True)
            return
        if action == "cancel":
            self._bot.respond_interaction(
                int_id,
                int_token,
                response_type=7,
                embed={"title": "❌ ยกเลิกคำสั่งตั้งเวลาปิดเครื่องแล้ว", "description": "เครื่อง PC จะยังคงทำงานต่อตามปกติครับท่าน", "color": 0x64748B},
                components=[],
            )
            return
        if action == "approve":
            mins = int(item.get("minutes") or 30)
            sec = mins * 60
            try:
                p = subprocess.run(["shutdown", "/s", "/t", str(sec)], capture_output=True, text=True, timeout=5.0, creationflags=CREATE_NO_WINDOW)
                if p.returncode == 0:
                    emb = {
                        "title": "⏱️ ตั้งเวลาปิดเครื่องสำเร็จแล้วครับท่าน",
                        "description": f"เครื่อง PC จะปิดตัวอัตโนมัติในอีก **`{mins}` นาที** (`{sec}` วินาที)\nหากเปลี่ยนใจพิมพ์ `/pc action:cancel_shutdown` ได้ทันทีครับ",
                        "color": COLOR_STARK_GREEN,
                    }
                else:
                    err = (p.stderr or p.stdout or f"exit {p.returncode}").strip()[:200]
                    emb = {"title": "⚠️ ตั้งเวลาปิดเครื่องไม่สำเร็จ", "description": f"`{err}`", "color": COLOR_STARK_CRIMSON}
            except Exception as exc:
                emb = {"title": "⚠️ เกิดข้อผิดพลาด", "description": str(exc), "color": COLOR_STARK_CRIMSON}
            self._bot.respond_interaction(int_id, int_token, response_type=7, embed=emb, components=[])
            return

    def cancel_pc_shutdown(self) -> Tuple[bool, str]:
        try:
            p = subprocess.run(["shutdown", "/a"], capture_output=True, text=True, timeout=5.0, creationflags=CREATE_NO_WINDOW)
            if p.returncode == 0:
                return True, "✅ ยกเลิกคิวปิดเครื่องอัตโนมัติเรียบร้อยแล้วครับท่าน"
            return False, "ตอนนี้ไม่มีคิวตั้งเวลาปิดเครื่องค้างอยู่ครับท่าน"
        except Exception as exc:
            return False, f"ยกเลิกไม่สำเร็จ: {exc}"
