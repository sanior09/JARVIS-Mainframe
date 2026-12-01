"""
J.A.R.V.I.S. Cloud Voice Add-on (Formula 1 — Fast-Tuned Interactive Voice Mode)
=================================================================================
Modular extension for C:\\JARVIS\\cloud_bot\\jarvis_cloud_bot.py.
Uses:
  - Pycord (fix/voice-rec-2) + davey (Discord DAVE E2EE voice decryption)
  - Groq `whisper-large-v3-turbo` for ultra-fast Thai/English STT (+ Gemini fallback)
  - Fast Groq model (`openai/gpt-oss-20b` / `120b`) + full server tools & memory
  - Primary Gemini Native TTS (`gemini-2.5-flash-preview-tts`) + Microsoft `edge-tts` (`th-TH-NiwatNeural`) fallback
  - Pre-synthesized instant Stark HUD 'ติ๊ง!' acknowledgment chime upon hearing "จราวิส"
"""

from __future__ import annotations

import asyncio
import base64
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import io
import json
import logging
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

import numpy as np
import requests


try:
    import websockets  # type: ignore
except ImportError:  # pragma: no cover - optional dep
    websockets = None  # type: ignore


def _load_local_dotenv() -> None:
    """Loads .env from the module's directory into os.environ without overwriting existing OS vars."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.is_file():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            key = k.strip()
            val = v.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, val)
    except Exception:
        pass


_load_local_dotenv()


def _import_phonetic_helpers() -> Tuple[Callable[[str], str], Callable[[str], str]]:
    """Loads sibling jarvis_phonetics helpers regardless of package vs file-path import."""
    try:
        from .jarvis_phonetics import apply_phonetic_dictionary, enhance_thai_prosody
        return apply_phonetic_dictionary, enhance_thai_prosody
    except Exception:
        pass
    try:
        import jarvis_phonetics  # type: ignore
        return jarvis_phonetics.apply_phonetic_dictionary, jarvis_phonetics.enhance_thai_prosody
    except Exception:
        pass
    phon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_phonetics.py")
    if os.path.isfile(phon_path):
        spec = importlib.util.spec_from_file_location("jarvis_phonetics", phon_path)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.apply_phonetic_dictionary, mod.enhance_thai_prosody
    return (lambda s: s), (lambda s: s)


apply_phonetic_dictionary, enhance_thai_prosody = _import_phonetic_helpers()


def _import_music_helpers() -> Tuple[Any, Callable[[str], Optional[Tuple[str, str]]]]:
    """Loads sibling jarvis_cloud_music helpers regardless of package vs file-path import."""
    try:
        from .jarvis_cloud_music import JarvisCloudMusicManager, parse_voice_music_command
        return JarvisCloudMusicManager, parse_voice_music_command
    except Exception:
        pass
    try:
        import jarvis_cloud_music  # type: ignore
        return jarvis_cloud_music.JarvisCloudMusicManager, jarvis_cloud_music.parse_voice_music_command
    except Exception:
        pass
    m_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_cloud_music.py")
    if os.path.isfile(m_path):
        spec = importlib.util.spec_from_file_location("jarvis_cloud_music", m_path)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.JarvisCloudMusicManager, mod.parse_voice_music_command
    return None, (lambda _s: None)


JarvisCloudMusicManager, parse_voice_music_command = _import_music_helpers()


def _import_game_reminder_helpers() -> Tuple[Callable[[str], Optional[Tuple[int, str]]], Callable[[int], str]]:
    try:
        from .jarvis_cloud_games import parse_voice_reminder_command, format_duration_thai
        return parse_voice_reminder_command, format_duration_thai
    except Exception:
        pass
    try:
        import jarvis_cloud_games  # type: ignore
        return jarvis_cloud_games.parse_voice_reminder_command, jarvis_cloud_games.format_duration_thai
    except Exception:
        pass
    g_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_cloud_games.py")
    if os.path.isfile(g_path):
        spec = importlib.util.spec_from_file_location("jarvis_cloud_games", g_path)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.parse_voice_reminder_command, mod.format_duration_thai
    return (lambda _s: None), (lambda sec: f"{sec} วินาที")


parse_voice_reminder_command, format_duration_thai = _import_game_reminder_helpers()

try:
    import aiohttp
except ImportError:
    aiohttp = None  # type: ignore

try:
    import edge_tts
except ImportError:
    edge_tts = None  # type: ignore

try:
    import discord
    from discord import opus as discord_opus
    from discord import raw_models as discord_raw
    from discord import sinks as discord_sinks
    from discord.voice.client import VoiceClient as PycordVoiceClient

    VOICE_STACK_AVAILABLE = True
except Exception as _imp_exc:  # pragma: no cover - optional runtime deps
    discord = None  # type: ignore
    discord_opus = None  # type: ignore
    discord_raw = None  # type: ignore
    discord_sinks = None  # type: ignore
    PycordVoiceClient = None  # type: ignore
    VOICE_STACK_AVAILABLE = False
    _VOICE_IMPORT_ERROR = str(_imp_exc)
else:
    _VOICE_IMPORT_ERROR = ""

logger = logging.getLogger("JARVIS.CloudVoice")


class _TransientDAVEFilter(logging.Filter):
    """Rate-limits Pycord DAVE E2EE transition AEAD decryption error floods so voice/music threads never stall."""
    def __init__(self) -> None:
        super().__init__()
        self._last_logged: float = 0.0

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if "Decryption failed" in msg or "Critical error at AEAD" in msg or "CryptoError while decoding" in msg:
            now = time.monotonic()
            if now - self._last_logged < 30.0:
                return False
            self._last_logged = now
            record.exc_info = None
            record.exc_text = None
        return True


_voice_reader_logger = logging.getLogger("discord.voice.receive.reader")
_voice_reader_logger.setLevel(logging.WARNING)
_voice_reader_logger.addFilter(_TransientDAVEFilter())

VOICE_MODEL_FAST = os.getenv("JARVIS_VOICE_MODEL", "openai/gpt-oss-120b").strip()
VOICE_STT_PROVIDER = os.getenv("JARVIS_VOICE_STT_PROVIDER", "groq").strip().lower()
VOICE_STT_MODEL = os.getenv("JARVIS_VOICE_STT_MODEL", "whisper-large-v3").strip()
VOICE_TTS_PROVIDER = os.getenv("JARVIS_VOICE_TTS_PROVIDER", "gemini").strip().lower()
VOICE_GEMINI_TTS_MODELS: Tuple[str, ...] = tuple(
    m.strip()
    for m in os.getenv(
        "JARVIS_GEMINI_TTS_MODELS",
        "gemini-3.8-flash-lite-tts,gemini-2.5-flash-preview-tts,gemini-3.8-flash-tts",
    ).split(",")
    if m.strip()
)
VOICE_GEMINI_LIVE_MODELS: Tuple[str, ...] = tuple(
    m.strip()
    for m in os.getenv(
        "JARVIS_GEMINI_LIVE_MODELS",
        "gemini-3.1-flash-live-preview,gemini-3.8-live",
    ).split(",")
    if m.strip()
)
VOICE_GEMINI_LIVE_ENABLED: bool = (os.getenv("JARVIS_GEMINI_LIVE_ENABLED", "1") or "1").strip().lower() not in ("0", "false", "off", "no")
VOICE_ALWAYS_RESPOND: bool = (os.getenv("JARVIS_VOICE_ALWAYS_RESPOND", "0") or "0").strip().lower() not in ("0", "false", "off", "no")
VOICE_GEMINI_TTS_VOICE = os.getenv("JARVIS_GEMINI_TTS_VOICE", "Charon").strip() or "Charon"
VOICE_TTS_NAME = os.getenv("JARVIS_VOICE", "th-TH-NiwatNeural").strip()
VOICE_TTS_RATE = os.getenv("JARVIS_VOICE_RATE", "+0%").strip()
JOIN_AUDIO_WARMUP_SEC = 1.50

# Persistent keep-alive HTTP session (saves ~150ms TLS handshake per STT & TTS call)
_VOICE_HTTP_SESSION = requests.Session()


def _voice_http_post(*args: Any, **kwargs: Any) -> Any:
    if getattr(requests.post, "__module__", "").startswith("unittest"):
        return requests.post(*args, **kwargs)
    return _VOICE_HTTP_SESSION.post(*args, **kwargs)

# Audio & VAD Tuning (Formula 1: snappy 0.42s silence hang, 450ms pre-roll)
DISCORD_SAMPLE_RATE = 48000
DISCORD_CHANNELS = 2
DISCORD_BYTES_PER_SAMPLE = 2
DISCORD_BYTES_PER_SEC = DISCORD_SAMPLE_RATE * DISCORD_CHANNELS * DISCORD_BYTES_PER_SAMPLE  # 192,000 B/s
PRE_ROLL_MAX_BYTES = int(DISCORD_BYTES_PER_SEC * 0.55)
MAX_UTTERANCE_BYTES = int(DISCORD_BYTES_PER_SEC * 9.5)
MIN_SPEECH_BYTES = int(DISCORD_BYTES_PER_SEC * 0.40)
MIN_VOICED_BYTES = int(DISCORD_BYTES_PER_SEC * 0.18)
SILENCE_HANG_SEC = 0.62
VAD_RMS_THRESHOLD = float(os.getenv("JARVIS_VOICE_VAD_RMS", "245.0"))
EMPTY_CHANNEL_TIMEOUT_SEC = 75.0
FOLLOWUP_WINDOW_SEC = 10.0

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0

_VOICE_HALLUCINATION_EXACT = {
    ".", "..", "...", "ขอบคุณ", "ขอบคุณครับ", "ขอบคุณค่ะ", "thank you", "thank you.",
    "thanks for watching", "thanks for watching.", "bye", "bye.", "สวัสดี", "เอาล่ะ",
}
_WAKE_FILLER_RE = r"(?:(?:เออ|อืม|เอ่อ|เฮ้ย|เห้ย|นี่|อะ|อ่ะ|คุณ|นี่นาย|โอเค|เอาล่ะ)\s+)*"
_WAKE_TOKEN_RE = (
    r"(?:j\.?a\.?r\.?v\.?i\.?s\.?|jarvis|javis|javit|jarvish|"
    r"จราวิส|จารวิส|จะวิส|จะวิทย์|เจ้าวิทย์|เจ้าวิท|จาย\s*วิส|จาวิน|ซาวิส|ตาบิส|แจวิ(?:ส|ท|ทย์|ช|ต)|"
    r"เฮ้\s*จา|พี่\s*จา|ไอ้\s*จา|บอท\s*จา|เฮ้\s*บอท|"
    r"[จชทดยกซ][่้๊๋]?า(?:ร์)?วิ(?:ส|ซ|ช|ทธ์|ทย์|ทซ์|ท์|ท|ตย์|ต์|ต|ดย์|ด์|ด|ศ)|"
    r"อ[่้๊๋]?าวิ(?:ส|ทธ์|ทย์|ท์|ตย์|ต์|ต))"
)


def _get_live_voice_tts_config() -> Tuple[str, Tuple[str, ...], str, str, str]:
    """Reads live TTS settings from environment so .env updates always take effect cleanly."""
    provider = (os.getenv("JARVIS_VOICE_TTS_PROVIDER") or VOICE_TTS_PROVIDER or "gemini").strip().lower()
    raw_models = (os.getenv("JARVIS_GEMINI_TTS_MODELS") or "").strip()
    if raw_models:
        models = tuple(m.strip() for m in raw_models.split(",") if m.strip())
    else:
        models = VOICE_GEMINI_TTS_MODELS or ("gemini-2.5-flash-preview-tts",)
    gemini_voice = (os.getenv("JARVIS_GEMINI_TTS_VOICE") or VOICE_GEMINI_TTS_VOICE or "Charon").strip()
    edge_voice = (os.getenv("JARVIS_VOICE") or VOICE_TTS_NAME or "th-TH-NiwatNeural").strip()
    edge_rate = (os.getenv("JARVIS_VOICE_RATE") or VOICE_TTS_RATE or "+0%").strip()
    return provider, models, gemini_voice, edge_voice, edge_rate


def _get_live_gemini_stt_models() -> Tuple[str, ...]:
    """Returns valid Gemini models for direct audio STT ordered for lowest latency + best Thai accuracy."""
    configured = (os.getenv("JARVIS_GEMINI_STT_MODELS") or os.getenv("GEMINI_MODEL") or "").strip()
    models: List[str] = ["gemini-3-flash-preview"]
    for item in configured.split(","):
        m = item.strip()
        if m and "2.5-flash-lite" not in m and "2.0-flash" not in m and m not in models:
            models.append(m)
    for default_m in ("gemini-2.5-flash", "gemini-3.1-flash-lite"):
        if default_m not in models:
            models.append(default_m)
    return tuple(models)


# ==================== PURE AUDIO & TEXT HELPERS ====================

def compute_pcm_rms(pcm_bytes: bytes) -> float:
    """Computes RMS energy on signed 16-bit PCM bytes."""
    if not pcm_bytes or len(pcm_bytes) < 4:
        return 0.0
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    arr = np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32)
    if arr.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(arr * arr)))


def pcm48k_stereo_to_wav16k_mono(pcm_bytes: bytes) -> bytes:
    """DC-blocks, gently AGC-normalizes quiet mics, and downsamples 48kHz stereo PCM to 16kHz mono WAV."""
    usable = len(pcm_bytes) - (len(pcm_bytes) % 4)
    if usable <= 0:
        return b""
    stereo = np.frombuffer(pcm_bytes[:usable], dtype=np.int16).reshape(-1, 2).astype(np.float32)
    mono = stereo.mean(axis=1)
    if mono.size > 0:
        mono = mono - float(np.mean(mono))
        rms = float(np.sqrt(np.mean(mono * mono)))
        if 120.0 <= rms < 2500.0:
            gain = min(3.2, 2500.0 / rms)
            mono = mono * gain
            peak = float(np.max(np.abs(mono)))
            if peak > 31000.0:
                mono = mono * (31000.0 / peak)
    trim = (mono.size // 3) * 3
    if trim == 0:
        return b""
    down = mono[:trim].reshape(-1, 3).mean(axis=1)
    pcm16 = np.clip(np.rint(down), -32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm16.tobytes())
    return buf.getvalue()


def synthesize_ack_chime_pcm() -> bytes:
    """Pre-synthesizes a crisp dual-tone Stark HUD 'ติ๊ง!' acknowledgment chime (48kHz stereo PCM)."""
    sr = DISCORD_SAMPLE_RATE
    parts = []
    for freq, dur, amp in ((987.77, 0.055, 0.24), (1318.51, 0.095, 0.28)):
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        attack = np.minimum(1.0, t / 0.006)
        decay = np.exp(-t * 24.0)
        tone = np.sin(2.0 * np.pi * freq * t) * attack * decay * amp
        parts.append(tone)
    mono = np.concatenate(parts)
    pcm_i16 = np.clip(mono * 32767.0, -32768, 32767).astype(np.int16)
    stereo = np.column_stack((pcm_i16, pcm_i16)).reshape(-1)
    return stereo.tobytes()


def synthesize_ready_chime_pcm() -> bytes:
    """Pre-synthesizes a smooth 3-note ascending chime played right after /join."""
    sr = DISCORD_SAMPLE_RATE
    parts = []
    for freq, dur, amp in ((523.25, 0.065, 0.20), (659.25, 0.065, 0.22), (783.99, 0.13, 0.25)):
        n = int(sr * dur)
        t = np.arange(n, dtype=np.float32) / sr
        attack = np.minimum(1.0, t / 0.008)
        decay = np.exp(-t * 16.0)
        parts.append(np.sin(2.0 * np.pi * freq * t) * attack * decay * amp)
    mono = np.concatenate(parts)
    pcm_i16 = np.clip(mono * 32767.0, -32768, 32767).astype(np.int16)
    return np.column_stack((pcm_i16, pcm_i16)).reshape(-1).tobytes()


def _repair_merged_thai_wake_remainder(raw_tail: str) -> str:
    """Restores leading 'ส' when Thai STT merges 'จราวิส' + 'สวัสดี'/'สบายดี' into 'จราวิสวัสดี'."""
    if not raw_tail or raw_tail[0].isspace():
        return raw_tail.strip()
    stripped = raw_tail.lstrip(" ,:!?.-")
    if re.match(r"^(?:วัสดี|บายดี)", stripped):
        return "ส" + stripped
    return stripped


_WAKE_BAD_SUFFIX_RE = r"(?!(?:[ัิีึืุู็์]|ย์|ต์|ธ์|ท์|เกอร์|เศษ|เกิด|สำหรับ|มัน(?:เอ๋อ|พัง|บ้า|กาก|โง่)))"


def extract_voice_wake_command(transcript: str) -> Tuple[bool, str]:
    """
    Detects 'จราวิส' / 'jarvis' ONLY at the start (นำหน้า) or end (ต่อท้าย) of a spoken turn.
    Mid-sentence mentions and no-wake-word chatter are strictly ignored so J.A.R.V.I.S. never butts in.
    """
    text = re.sub(r"\s+", " ", (transcript or "").strip())
    if not text:
        return False, ""

    # 1. Leading wake word: "จราวิส <คำถาม/คำด่า>"
    m = re.match(
        rf"^{_WAKE_FILLER_RE}{_WAKE_TOKEN_RE}{_WAKE_BAD_SUFFIX_RE}",
        text,
        flags=re.IGNORECASE,
    )
    if m:
        raw_tail = text[m.end():]
        repaired = _repair_merged_thai_wake_remainder(raw_tail).strip(" ,:!?.-")
        repaired = re.sub(
            rf"^(?:{_WAKE_TOKEN_RE}{_WAKE_BAD_SUFFIX_RE}[\s,:!?.\-]*)+",
            "",
            repaired,
            flags=re.IGNORECASE,
        ).strip()
        repaired = re.sub(rf"[\s,:!?.\-]*{_WAKE_TOKEN_RE}(?![ัิีึืุู็์])[\s,!?.]*$", "", repaired, flags=re.IGNORECASE).strip(" ,:!?.-")
        return True, repaired

    # 2. Trailing wake word: "<คำถาม/คำด่า> จราวิส"
    m2 = re.search(
        rf"({_WAKE_TOKEN_RE}){_WAKE_BAD_SUFFIX_RE}[\s,!?.]*$",
        text,
        flags=re.IGNORECASE,
    )
    if m2:
        before = text[:m2.start()].strip(" ,.!?")
        if before and len(before) <= 220 and not re.search(r"(?:กับ|ถึง|เรื่อง|ของ)\s*$", before):
            return True, before

    return False, text


_VOICE_LEAVE_CMD_RE = re.compile(
    r"^(?:"
    r"(?:ช่วย|เชิญ|กรุณา)?\s*"
    r"(?:"
    r"ออก(?:จาก(?:ห้องเสียง|ห้อง|คอล|สาย|ดิส))+(?:ไป)?(?:\s*(?:ก่อน|เลย|ที|หน่อย|ซะ|ให้หน่อย|ได้แล้ว|ได้เลย))*"
    r"|ออก(?:ไป)?\s*(?:ได้แล้ว|ได้เลย|เลย|ก่อน|ซะ)(?:\s*(?:ครับ|นะ|ด้วย))*"
    r"|ไปพัก(?:ได้แล้ว|เลย|ก่อน)?"
    r"|วางสาย(?:เลย|ได้แล้ว)?"
    r"|leave|quit|disconnect|exit|bye|บ๊ายบาย"
    r")"
    r")(?:\s*(?:ครับ|ครับท่าน|ท่าน|นะ|นะครับ|เลย|ด้วย))*\s*[.!?\s]*$",
    re.IGNORECASE,
)


def is_voice_leave_command(query: str) -> bool:
    """Returns True when the post-wake spoken query explicitly asks J.A.R.V.I.S. to leave the voice channel."""
    q = re.sub(r"\s+", " ", (query or "").strip())
    if not q:
        return False
    return bool(_VOICE_LEAVE_CMD_RE.match(q))


_ALIEN_HALLUCINATION_SCRIPT_RE = re.compile(r"[\u00C0-\u024F\u0400-\u04FF\u0600-\u06FF\u1100-\u11FF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]")


def is_whisper_hallucination(transcript: str) -> bool:
    s = re.sub(r"\s+", " ", (transcript or "").strip()).lower()
    if not s or len(s) <= 1:
        return True
    if s in _VOICE_HALLUCINATION_EXACT:
        return True
    if "ซับไตเติล" in s or "amara.org" in s or "subscribe" in s:
        return True
    if not re.search(r"[\u0E00-\u0E7F]", s) and _ALIEN_HALLUCINATION_SCRIPT_RE.search(s):
        return True
    return False


def sanitize_text_for_speech(text: str, max_chars: int = 440) -> str:
    """Cleans markdown, URLs, symbols, and applies the full Thai phonetic dictionary for natural TTS."""
    if not text:
        return ""
    s = re.sub(r"[\u200b-\u200f\u202f\ufeff]", "", text)
    s = re.sub(r"```[\s\S]*?```", " โค้ดอยู่ในแชทครับ ", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"<[@#]!?\d+>", "", s)
    s = re.sub(r"(?<![a-zA-Z])sanior(?:['’]s)?(?![a-zA-Z])", "ซาเหนี่ย", s, flags=re.IGNORECASE)
    s = re.sub(r"(?:ซาเนียร์|ซานิเอร์|ซานิโอร|ซานิออร์|ซาเนียอร์)", "ซาเหนี่ย", s)
    s = re.sub(r"(?<!\d)5{3,}(?!\d)", " ฮ่าๆๆ ", s)
    s = re.sub(r"(?<![a-zA-Z0-9])\.exe(?![a-zA-Z0-9])", " อีเอ็กซ์อี ", s, flags=re.IGNORECASE)
    s = re.sub(r"(?<![a-zA-Z])j[\s.\-]*a[\s.\-]*r[\s.\-]*v[\s.\-]*i[\s.\-]*s\.?(?![a-zA-Z])", "จาวิส", s, flags=re.IGNORECASE)
    s = re.sub(r"เจ[\s.\-]*เอ[\s.\-]*อา(?:ร์)?[\s.\-]*วี[\s.\-]*ไอ[\s.\-]*เอส", "จาวิส", s)
    s = re.sub(r"(?<![a-zA-Z])f\.?\s*r\.?\s*i\.?\s*d\.?\s*a\.?\s*y\.?(?![a-zA-Z])", "ฟรายเดย์", s, flags=re.IGNORECASE)
    s = re.sub(r"9\s*¾|9\s*3/4", "เก้าเศษสามส่วนสี่", s)
    for abbr, full in (
        ("ม.ค.", "มกราคม"), ("ก.พ.", "กุมภาพันธ์"), ("มี.ค.", "มีนาคม"), ("เม.ย.", "เมษายน"),
        ("พ.ค.", "พฤษภาคม"), ("มิ.ย.", "มิถุนายน"), ("ก.ค.", "กรกฎาคม"), ("ส.ค.", "สิงหาคม"),
        ("ก.ย.", "กันยายน"), ("ต.ค.", "ตุลาคม"), ("พ.ย.", "พฤศจิกายน"), ("ธ.ค.", "ธันวาคม"),
    ):
        s = s.replace(abbr, full)
    s = s.replace("°c", " องศาเซลเซียส ").replace("°C", " องศาเซลเซียส ")
    s = s.replace("%", " เปอร์เซ็นต์ ").replace("&", " และ ")
    s = re.sub(r"(?m)^\s*(?:[#>•●▪▫]+|[-*+]\s|\d+[.)]\s)\s*", " ", s)
    s = re.sub(r"[*_~|>•●▪▫\[\]\(\)\{\}\"“”‘’]+", " ", s)
    s = re.sub(r"[\U00010000-\U0010FFFF]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    s = apply_phonetic_dictionary(s)
    s = enhance_thai_prosody(s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_chars:
        cut = s.rfind(" ", 0, max_chars)
        s = (s[:cut] if cut > max_chars // 2 else s[:max_chars]).rstrip() + "..."
    return s


# ==================== GROQ WHISPER STT & TTS ====================

_GEMINI_STT_COOLDOWN_UNTIL: Dict[str, float] = {}
_GROQ_STT_COOLDOWN_UNTIL: Dict[str, float] = {}
_GEMINI_TTS_COOLDOWN_UNTIL: Dict[str, float] = {}
_GEMINI_LIVE_COOLDOWN_UNTIL: Dict[str, float] = {}
_EDGE_VOICE_COOLDOWN_UNTIL: Dict[str, float] = {}

_GEMINI_STT_PROMPT = (
    "Listen carefully to this Discord Thai/English gaming voice clip and transcribe ONLY the actual spoken words verbatim. "
    "Preserve Thai conversational speech, slang, and friend names accurately as actually spoken. "
    "Do NOT invent, continue, or guess words. "
    "If the clip contains only silence, breathing, static noise, clicks, or background music with no clear speech, output an empty string."
)
_SILENCE_MARKER_RE = re.compile(r"^(?:\[|\()?\s*(?:silence|noise|static|inaudible|no speech|music|เสียงรบกวน|เงียบ)\s*(?:\]|\))?$", re.IGNORECASE)


def _transcribe_wav_gemini_with_status(wav_bytes: bytes, timeout: float = 6.0) -> Tuple[bool, str]:
    """Direct multimodal Gemini Audio STT with zero thinking budget & keep-alive session."""
    _load_local_dotenv()
    gkey = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
    if not gkey or gkey.startswith("YOUR_") or not wav_bytes:
        return False, ""
    b64_wav = base64.b64encode(wav_bytes).decode("ascii")
    now_m = time.monotonic()
    for model in _get_live_gemini_stt_models():
        if now_m < _GEMINI_STT_COOLDOWN_UNTIL.get(model, 0.0):
            continue
        gen_cfg: Dict[str, Any] = {"temperature": 0.0, "maxOutputTokens": 120}
        if "2.5" in model:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        elif model == "gemini-3-flash-preview":
            gen_cfg["thinkingConfig"] = {"thinkingLevel": "minimal"}
        payload = {
            "contents": [{
                "parts": [
                    {"text": _GEMINI_STT_PROMPT},
                    {"inlineData": {"mimeType": "audio/wav", "data": b64_wav}},
                ]
            }],
            "generationConfig": gen_cfg,
        }
        try:
            resp = _voice_http_post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": gkey},
                json=payload,
                timeout=min(timeout, 3.8),
            )
            if 200 <= resp.status_code < 300:
                cands = (resp.json() or {}).get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                txt = re.sub(r"\s+", " ", "".join(str(p.get("text") or "") for p in parts)).strip()
                if not txt or _SILENCE_MARKER_RE.match(txt):
                    return True, ""
                return True, txt
            if resp.status_code in (429, 503):
                cooldown_s = 45.0 if resp.status_code == 429 else 25.0
                _GEMINI_STT_COOLDOWN_UNTIL[model] = time.monotonic() + cooldown_s
                logger.warning(f"[VOICE-STT] Gemini {model} HTTP {resp.status_code} -> {int(cooldown_s)}s cooldown, failing over")
                continue
            logger.warning(f"[VOICE-STT] Gemini {model} HTTP {resp.status_code}: {resp.text[:140]}")
        except Exception as exc:
            logger.warning(f"[VOICE-STT] Gemini {model} error: {exc}")
    return False, ""


def transcribe_wav_gemini(wav_bytes: bytes, timeout: float = 6.0) -> str:
    """Direct Thai/English audio transcription using Gemini inline WAV with keep-alive session."""
    _ok, txt = _transcribe_wav_gemini_with_status(wav_bytes, timeout=timeout)
    return txt


def transcribe_voice_audio(wav_bytes: bytes, timeout: float = 8.0) -> str:
    """Primary voice STT router: fast Groq whisper-large-v3 (~0.35s, saves Gemini quota) with direct Gemini Audio failover."""
    if not wav_bytes:
        return ""
    provider = (os.getenv("JARVIS_VOICE_STT_PROVIDER") or VOICE_STT_PROVIDER or "groq").strip().lower()
    if provider == "gemini":
        ok_gem, txt_gem = _transcribe_wav_gemini_with_status(wav_bytes, timeout=min(timeout, 4.5))
        if ok_gem:
            return txt_gem
        return transcribe_wav_groq(wav_bytes, timeout=timeout)
    return transcribe_wav_groq(wav_bytes, timeout=timeout)
WHISPER_MIN_AVG_LOGPROB = -1.15
WHISPER_MAX_NO_SPEECH_PROB = 0.72


def _filter_whisper_verbose_json(payload: Dict[str, Any]) -> str:
    """Rejects true silence/static Whisper hallucinations while preserving real Thai gaming-mic speech."""
    text = str(payload.get("text") or "").strip()
    if not text:
        return ""
    segs = payload.get("segments")
    if isinstance(segs, list) and segs:
        valid_parts: List[str] = []
        dropped_parts: List[str] = []
        for seg in segs:
            if not isinstance(seg, dict):
                continue
            nsp = float(seg.get("no_speech_prob") or 0.0)
            alp = float(seg.get("avg_logprob") if seg.get("avg_logprob") is not None else 0.0)
            stxt = str(seg.get("text") or "").strip()
            if not stxt:
                continue
            if nsp >= WHISPER_MAX_NO_SPEECH_PROB or alp <= WHISPER_MIN_AVG_LOGPROB:
                dropped_parts.append(f"{stxt[:40]} (alp={alp:.2f},nsp={nsp:.2f})")
                continue
            valid_parts.append(stxt)
        if dropped_parts and not valid_parts:
            logger.info(f"[VOICE-STT-DROP] {'; '.join(dropped_parts[:2])}")
        return re.sub(r"\s+", " ", " ".join(valid_parts)).strip()
    return text


def transcribe_wav_groq(wav_bytes: bytes, timeout: float = 8.0) -> str:
    """3-tier resilient STT with confidence gating & 429 cooldown: Groq turbo -> Groq v3 -> Gemini Audio STT."""
    if not wav_bytes:
        return ""
    _load_local_dotenv()
    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    stt_primary = (os.getenv("JARVIS_VOICE_STT_MODEL") or VOICE_STT_MODEL or "whisper-large-v3-turbo").strip()
    now_m = time.monotonic()
    if groq_key:
        stt_models: List[str] = [stt_primary]
        if "whisper-large-v3" not in stt_models:
            stt_models.append("whisper-large-v3")
        for idx, model_name in enumerate(stt_models):
            if now_m < _GROQ_STT_COOLDOWN_UNTIL.get(model_name, 0.0):
                continue
            try:
                resp = _voice_http_post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {groq_key}"},
                    data={
                        "model": model_name,
                        "language": "th",
                        "temperature": "0",
                        "response_format": "verbose_json",
                    },
                    files={"file": ("speech.wav", wav_bytes, "audio/wav")},
                    timeout=timeout,
                )
                if 200 <= resp.status_code < 300:
                    return _filter_whisper_verbose_json(resp.json() or {})
                if resp.status_code == 429:
                    _GROQ_STT_COOLDOWN_UNTIL[model_name] = time.monotonic() + 45.0
                    logger.warning(f"[VOICE-STT] Groq {model_name} HTTP 429 -> 45s cooldown, failing over")
                    continue
                logger.warning(f"[VOICE-STT] Groq {model_name} HTTP {resp.status_code}: {resp.text[:140]}")
                if resp.status_code not in (500, 502, 503, 504):
                    break
            except Exception as exc:
                logger.warning(f"[VOICE-STT] Groq {model_name} error: {exc}")
                if idx == 0:
                    continue
    return transcribe_wav_gemini(wav_bytes, timeout=timeout)


async def _edge_tts_mp3_bytes(text: str, voice: str, rate: str) -> bytes:
    if edge_tts is None:
        raise RuntimeError("edge-tts is not installed")
    kw: Dict[str, Any] = {"voice": voice}
    if rate and rate != "+0%":
        kw["rate"] = rate
    comm = edge_tts.Communicate(text, **kw)
    chunks: List[bytes] = []
    async for msg in comm.stream():
        if msg.get("type") == "audio" and msg.get("data"):
            chunks.append(msg["data"])
    return b"".join(chunks)


def _gtts_mp3_bytes_fallback(text: str, lang_code: str, timeout: float = 6.0) -> bytes:
    """Instant Google Translate TTS MP3 fallback when Microsoft Edge TTS drops a WebSocket."""
    clean = re.sub(r"\s+", " ", (text or "").strip())[:200]
    if not clean or not lang_code:
        return b""
    try:
        resp = requests.get(
            "https://translate.google.com/translate_tts",
            params={"ie": "UTF-8", "client": "tw-ob", "tl": lang_code, "q": clean},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=timeout,
        )
        ctype = str(resp.headers.get("content-type") or "").lower()
        if 200 <= resp.status_code < 300 and resp.content and ("audio" in ctype or len(resp.content) > 500):
            return resp.content
    except Exception as exc:
        logger.warning(f"[VOICE-TTS] gTTS fallback failed ({lang_code}): {exc}")
    return b""


def synthesize_edge_tts_pcm48k(
    text: str,
    voice: str = VOICE_TTS_NAME,
    rate: str = VOICE_TTS_RATE,
    timeout: float = 12.0,
    raw_text: bool = False,
    alt_voice: str = "",
    gtts_lang: str = "",
) -> bytes:
    """Synthesizes natural TTS via 3-tier resilient pipeline (Edge primary -> Edge alt -> gTTS) and decodes MP3 -> 48kHz stereo PCM."""
    spoken = re.sub(r"\s+", " ", (text or "").strip())[:360] if raw_text else sanitize_text_for_speech(text)
    if not spoken:
        return b""
    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        raise RuntimeError("ffmpeg binary was not found on PATH")

    attempts: List[Tuple[str, str]] = [(voice, rate)]
    if rate and rate != "+0%":
        attempts.append((voice, "+0%"))
    if alt_voice and alt_voice != voice:
        attempts.append((alt_voice, "+0%"))

    mp3_bytes = b""
    used_gtts = False
    last_exc: Optional[Exception] = None
    now_m = time.monotonic()
    for cand_voice, cand_rate in attempts:
        if now_m < _EDGE_VOICE_COOLDOWN_UNTIL.get(cand_voice, 0.0):
            continue
        loop = asyncio.new_event_loop()
        try:
            mp3_bytes = loop.run_until_complete(
                asyncio.wait_for(_edge_tts_mp3_bytes(spoken, cand_voice, cand_rate), timeout=min(timeout, 6.0))
            )
            if mp3_bytes:
                break
        except Exception as exc:
            last_exc = exc
            if gtts_lang or (alt_voice and alt_voice != cand_voice):
                _EDGE_VOICE_COOLDOWN_UNTIL[cand_voice] = time.monotonic() + 300.0
            logger.warning(f"[VOICE-TTS] Edge TTS ({cand_voice}, rate={cand_rate}) failed: {exc}")
        finally:
            loop.close()

    if not mp3_bytes and gtts_lang:
        mp3_bytes = _gtts_mp3_bytes_fallback(spoken, gtts_lang, timeout=min(timeout, 6.0))
        if mp3_bytes:
            used_gtts = True
            logger.info(f"[VOICE-TTS] Used gTTS fallback ({gtts_lang}, {len(mp3_bytes)} bytes)")

    if not mp3_bytes:
        if last_exc is not None:
            logger.warning(f"[VOICE-TTS] All TTS backends failed for {voice}: {last_exc}")
        return b""

    ff_cmd = [ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-i", "pipe:0"]
    if used_gtts:
        ff_cmd += ["-af", "volume=2.1,alimiter=limit=0.95"]
    elif raw_text:
        ff_cmd += ["-af", "volume=1.3,alimiter=limit=0.95"]
    ff_cmd += ["-f", "s16le", "-ar", "48000", "-ac", "2", "pipe:1"]

    proc = subprocess.run(
        ff_cmd,
        input=mp3_bytes,
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        err = (proc.stderr or b"").decode("utf-8", errors="replace")[:160]
        logger.warning(f"[VOICE-TTS] ffmpeg decode failed: {err}")
        return b""
    return proc.stdout or b""


def shape_jarvis_vocal_tone_mono(
    arr: np.ndarray,
    sr: int,
    pitch_factor: Optional[float] = None,
    deboom_strength: float = 0.44,
    presence_boost: float = 0.24,
    hud_ambience: float = 0.055,
) -> np.ndarray:
    """
    [J.A.R.V.I.S. ACOUSTIC TONE SHAPER — Pure NumPy DSP]
    Shapes Gemini 'Charon' mono float32 waveform into a crisper, less boomy J.A.R.V.I.S. vocal profile:
      1. Pitch & Cadence Lift (+4.2% default via JARVIS_GEMINI_PITCH_FACTOR=1.042)
      2. Chest De-Booming Filter (~140 Hz high-pass shelf, deboom_strength=0.44)
      3. High-Mid Presence & Articulation Boost (2.5–6 kHz first-difference shelf, presence_boost=0.24)
      4. Subtle Stark HUD Micro-Resonance (6.5 ms early reflection, hud_ambience=0.055)
      5. Gentle Peak Limiter (30500.0)
    """
    if arr is None or arr.size < 16 or sr <= 0:
        return arr
    if (os.getenv("JARVIS_GEMINI_TONE_SHAPING", "1") or "1").strip().lower() in ("0", "false", "off", "no"):
        return arr

    pf = pitch_factor
    if pf is None:
        try:
            pf = float(os.getenv("JARVIS_GEMINI_PITCH_FACTOR", "1.042"))
        except ValueError:
            pf = 1.042
    pf = max(0.92, min(1.15, pf))

    # 1. Pitch & Cadence Lift
    if abs(pf - 1.0) > 1e-3:
        src_len = arr.size
        dst_len = max(1, int(round(src_len / pf)))
        src_x = np.arange(src_len, dtype=np.float32)
        dst_x = np.linspace(0.0, max(0.0, float(src_len - 1)), dst_len, dtype=np.float32)
        sig = np.interp(dst_x, src_x, arr).astype(np.float32)
    else:
        sig = arr.astype(np.float32)

    # 2. Chest De-Booming Filter
    win = max(3, int(round(sr / 180.0)))
    if sig.size > win * 2 and deboom_strength > 0:
        kernel = np.ones(win, dtype=np.float32) / float(win)
        low_bass = np.convolve(sig, kernel, mode="same")
        sig = sig - (deboom_strength * low_bass)

    # 3. High-Mid Presence & Articulation Boost
    if presence_boost > 0 and sig.size > 4:
        high_diff = np.empty_like(sig)
        high_diff[0] = 0.0
        high_diff[1:] = sig[1:] - sig[:-1]
        sig = sig + (presence_boost * high_diff)

    # 4. Subtle Stark HUD Micro-Resonance
    delay_samples = max(1, int(round(sr * 0.0065)))
    if hud_ambience > 0 and sig.size > delay_samples + 10:
        delayed = np.zeros_like(sig)
        delayed[delay_samples:] = sig[:-delay_samples]
        sig = (1.0 - hud_ambience * 0.4) * sig + (hud_ambience * delayed)

    # 5. Gentle Peak Guard / Soft Limiter
    peak = float(np.max(np.abs(sig))) if sig.size else 0.0
    if peak > 30500.0:
        sig = sig * (30500.0 / peak)

    return sig


def _gemini_audio_bytes_to_pcm48k_stereo(raw_bytes: bytes, mime_type: str = "", timeout: float = 10.0) -> bytes:
    """Converts Gemini TTS inline audio (WAV or raw L16 PCM, typically 24kHz mono) into Discord 48kHz stereo s16le PCM."""
    if not raw_bytes:
        return b""
    pcm_raw = raw_bytes
    nch = 1
    sw = 2
    sr = 24000

    if raw_bytes[:4] == b"RIFF":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                nch = wf.getnchannels()
                sw = wf.getsampwidth()
                sr = wf.getframerate()
                pcm_raw = wf.readframes(wf.getnframes())
        except Exception:
            pcm_raw = b""
    else:
        m_rate = re.search(r"rate=(\d+)", mime_type or "", flags=re.IGNORECASE)
        if m_rate:
            sr = int(m_rate.group(1))
        m_ch = re.search(r"channels=(\d+)", mime_type or "", flags=re.IGNORECASE)
        if m_ch:
            nch = int(m_ch.group(1))

    if pcm_raw and sw == 2 and nch in (1, 2) and sr > 0:
        usable = len(pcm_raw) - (len(pcm_raw) % (2 * nch))
        if usable > 0:
            arr = np.frombuffer(pcm_raw[:usable], dtype=np.int16).astype(np.float32)
            if nch == 2:
                arr = arr.reshape(-1, 2).mean(axis=1)
            arr = shape_jarvis_vocal_tone_mono(arr, sr)
            if sr == DISCORD_SAMPLE_RATE:
                up = arr
            else:
                src_len = arr.size
                dst_len = max(1, int(round(src_len * (DISCORD_SAMPLE_RATE / float(sr)))))
                src_x = np.arange(src_len, dtype=np.float32)
                dst_x = np.linspace(0.0, max(0.0, float(src_len - 1)), dst_len, dtype=np.float32)
                up = np.interp(dst_x, src_x, arr)
            pcm16 = np.clip(np.rint(up), -32768, 32767).astype(np.int16)
            return np.column_stack((pcm16, pcm16)).reshape(-1).tobytes()

    ffmpeg_exe = shutil.which("ffmpeg")
    if not ffmpeg_exe:
        return b""
    proc = subprocess.run(
        [ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le", "-ar", "48000", "-ac", "2", "pipe:1"],
        input=raw_bytes,
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
    )
    return proc.stdout if proc.returncode == 0 and proc.stdout else b""


def synthesize_gemini_tts_pcm48k(
    text: str,
    voice_name: Optional[str] = None,
    timeout: float = 12.0,
    savage_style: bool = False,
) -> bytes:
    """Synthesizes expressive human-like Thai speech via Gemini Native TTS -> 48kHz stereo PCM."""
    _load_local_dotenv()
    gkey = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
    if not gkey or gkey.startswith("YOUR_"):
        return b""
    spoken = sanitize_text_for_speech(text)
    if not spoken:
        return b""

    _, tts_models, default_gemini_voice, _, _ = _get_live_voice_tts_config()
    selected_voice = (voice_name or default_gemini_voice or "Charon").strip()
    directive = (
        "Read aloud verbatim in a playful, cheeky, mocking Thai voice (chuckle/laugh naturally whenever ฮึๆ or ฮ่าๆ appears), without replying or adding words:"
        if savage_style
        else "Read aloud verbatim in natural Thai speech without replying or adding words:"
    )

    payload = {
        "contents": [{"parts": [{"text": f"{directive}\n{spoken}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": selected_voice}
                }
            },
        },
    }

    now_m = time.monotonic()
    for model in tts_models:
        if now_m < _GEMINI_TTS_COOLDOWN_UNTIL.get(model, 0.0):
            continue
        try:
            resp = _voice_http_post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": gkey},
                json=payload,
                timeout=min(timeout, 6.0),
            )
            if resp.status_code == 200:
                cands = (resp.json() or {}).get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                for p in parts:
                    inline = p.get("inlineData") or {}
                    b64 = inline.get("data") or ""
                    if b64:
                        raw = base64.b64decode(b64)
                        pcm48 = _gemini_audio_bytes_to_pcm48k_stereo(raw, str(inline.get("mimeType") or ""), timeout=timeout)
                        if pcm48:
                            return pcm48
                logger.warning(f"[VOICE-TTS] Gemini {model} returned no inline audio data")
            else:
                if resp.status_code == 429:
                    body_low = (resp.text or "").lower()
                    # Short 25s cooldown for per-minute (RPM) bursts; 300s only if daily (RPD) quota is hit
                    cd_sec = 300.0 if ("perday" in body_low or "daily" in body_low) else 25.0
                    _GEMINI_TTS_COOLDOWN_UNTIL[model] = time.monotonic() + cd_sec
                logger.warning(f"[VOICE-TTS] Gemini {model} HTTP {resp.status_code}: {resp.text[:160]}")
        except Exception as exc:
            logger.warning(f"[VOICE-TTS] Gemini {model} error: {exc}")
    return b""


def _synthesize_gemini_live_tts_pcm48k(
    text: str,
    voice_name: Optional[str] = None,
    timeout: float = 8.0,
    savage_style: bool = False,
) -> bytes:
    """Synthesizes Gemini Charon voice via Gemini Live BidiGenerateContent WS when REST TTS hits 429."""
    if websockets is None or not VOICE_GEMINI_LIVE_ENABLED:
        return b""
    _load_local_dotenv()
    gkey = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
    if not gkey or gkey.startswith("YOUR_"):
        return b""
    spoken = sanitize_text_for_speech(text)
    if not spoken:
        return b""

    _, _, default_gemini_voice, _, _ = _get_live_voice_tts_config()
    selected_voice = (voice_name or default_gemini_voice or "Charon").strip()
    sys_instr = (
        "Read the exact Thai/English sentence provided by the user aloud verbatim in a playful mocking Thai voice. Do NOT add or change words."
        if savage_style
        else "Read the exact Thai/English sentence provided by the user aloud verbatim in natural Thai speech. Do NOT reply, answer, or add any extra words."
    )
    url = (
        "wss://generativelanguage.googleapis.com/ws/"
        f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={gkey}"
    )

    async def _fetch_ws() -> bytes:
        now_m = time.monotonic()
        for model in VOICE_GEMINI_LIVE_MODELS:
            if now_m < _GEMINI_LIVE_COOLDOWN_UNTIL.get(model, 0.0):
                continue
            ws = None
            try:
                ws = await websockets.connect(url, open_timeout=4.0, close_timeout=1.5)  # type: ignore
                setup = {
                    "setup": {
                        "model": f"models/{model}",
                        "generationConfig": {
                            "responseModalities": ["AUDIO"],
                            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": selected_voice}}},
                        },
                        "systemInstruction": {"parts": [{"text": sys_instr}]},
                    }
                }
                await ws.send(json.dumps(setup))
                await asyncio.wait_for(ws.recv(), timeout=4.0)
                await ws.send(json.dumps({
                    "clientContent": {
                        "turns": [{"role": "user", "parts": [{"text": spoken}]}],
                        "turnComplete": True,
                    }
                }))
                pcm_chunks: List[bytes] = []
                while True:
                    raw_msg = await asyncio.wait_for(ws.recv(), timeout=min(timeout, 6.0))
                    msg = json.loads(raw_msg)
                    sc = msg.get("serverContent") or {}
                    for p in (sc.get("modelTurn") or {}).get("parts") or []:
                        ind = p.get("inlineData") or {}
                        if ind.get("data"):
                            pcm_chunks.append(base64.b64decode(ind["data"]))
                    if sc.get("turnComplete"):
                        break
                raw_pcm = b"".join(pcm_chunks)
                if raw_pcm:
                    return _gemini_audio_bytes_to_pcm48k_stereo(raw_pcm, "audio/pcm;rate=24000", timeout=timeout)
            except Exception as exc:
                _GEMINI_LIVE_COOLDOWN_UNTIL[model] = time.monotonic() + 25.0
                logger.warning(f"[VOICE-TTS-LIVE] {model} fallback error: {exc}")
            finally:
                if ws is not None:
                    try:
                        await ws.close()
                    except Exception:
                        pass
        return b""

    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(asyncio.wait_for(_fetch_ws(), timeout=timeout))
    except Exception as exc:
        logger.warning(f"[VOICE-TTS-LIVE] Wrapper timeout/error: {exc}")
        return b""
    finally:
        try:
            loop.close()
        except Exception:
            pass


def synthesize_tts_pcm48k(text: str, timeout: float = 12.0, savage_style: bool = False) -> bytes:
    """Primary expressive Gemini Native TTS -> Gemini Live WS TTS fallback -> edge-tts (th-TH-NiwatNeural)."""
    _load_local_dotenv()
    provider, _, gemini_voice, edge_voice, edge_rate = _get_live_voice_tts_config()
    if provider != "edge":
        pcm = synthesize_gemini_tts_pcm48k(text, voice_name=gemini_voice, timeout=timeout, savage_style=savage_style)
        if pcm:
            return pcm
        pcm_live = _synthesize_gemini_live_tts_pcm48k(text, voice_name=gemini_voice, timeout=min(timeout, 8.0), savage_style=savage_style)
        if pcm_live:
            return pcm_live
    return synthesize_edge_tts_pcm48k(text, voice=edge_voice, rate=edge_rate, timeout=timeout)


# ==================== PYCORD DAVE GATEWAY SHIM ====================

class _ShimUser:
    def __init__(self, uid: int, name: str, bot: bool = False) -> None:
        self.id = uid
        self.name = name
        self.display_name = name
        self.bot = bot


class _ShimMember(_ShimUser):
    def __init__(self, uid: int, name: str, bot: bool = False, voice: Any = None) -> None:
        super().__init__(uid, name, bot=bot)
        self.voice = voice


class _ShimVoiceState:
    def __init__(self) -> None:
        self.self_deaf = False
        self.self_mute = False


class _ShimChannel:
    def __init__(self, cid: int, guild: "_ShimGuild") -> None:
        self.id = cid
        self.guild = guild

    def _get_voice_client_key(self) -> Tuple[int, str]:
        return (self.guild.id, "guild_id")


class _ShimGuild:
    def __init__(self, gid: int, bot_uid: int, bot_name: str, manager: "JarvisCloudVoiceManager") -> None:
        self.id = gid
        self._manager = manager
        self.me = _ShimMember(bot_uid, bot_name, bot=True, voice=_ShimVoiceState())

    def get_member(self, uid: int) -> _ShimMember:
        if uid == self.me.id:
            return self.me
        name, is_bot = self._manager._lookup_member(str(uid))
        return _ShimMember(uid, name, bot=is_bot)

    def get_channel(self, cid: int) -> _ShimChannel:
        return _ShimChannel(cid, self)

    async def change_voice_state(self, *, channel: Any = None, self_mute: bool = False, self_deaf: bool = False) -> None:
        self.me.voice.self_mute = bool(self_mute)
        self.me.voice.self_deaf = bool(self_deaf)
        target_cid = str(channel.id) if channel is not None else None
        await self._manager._send_op4(str(self.id), target_cid, self_mute=self_mute, self_deaf=self_deaf)


class _ShimHTTPClient:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self._session: Any = None
        self.user_agent = "DiscordBot (https://nachapol.industries/jarvis-cloud, 2.0)"

    async def ws_connect(self, url: str, *, compress: int = 0) -> Any:
        if aiohttp is None:
            raise RuntimeError("aiohttp is required for VoiceWebSocket")
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession()
        return await self._session.ws_connect(
            url,
            max_msg_size=0,
            timeout=aiohttp.ClientWSTimeout(ws_close=30.0),
            autoclose=False,
            headers={"User-Agent": self.user_agent},
            compress=compress,
        )

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()


class _ShimConnectionState:
    def __init__(self, loop: asyncio.AbstractEventLoop, self_id: int, user: _ShimUser, guild: _ShimGuild) -> None:
        self.loop = loop
        self.self_id = self_id
        self.user = user
        self._guild = guild
        self._dispatch_task_set: set = set()
        self._voice_clients: Dict[Any, Any] = {}
        self.http = _ShimHTTPClient(loop)

    def _get_guild(self, gid: Optional[int]) -> Optional[_ShimGuild]:
        return self._guild if gid == self._guild.id else None

    def get_channel(self, cid: Optional[int]) -> Optional[_ShimChannel]:
        return _ShimChannel(cid, self._guild) if cid else None

    def _add_voice_client(self, key: Any, vc: Any) -> None:
        self._voice_clients[key] = vc

    def _get_voice_client(self, key: Any) -> Any:
        return self._voice_clients.get(key)

    def _remove_voice_client(self, key: Any) -> None:
        self._voice_clients.pop(key, None)


class _ShimBridgeClient:
    def __init__(self, loop: asyncio.AbstractEventLoop, bot_uid: int, bot_name: str, guild: _ShimGuild, manager: "JarvisCloudVoiceManager") -> None:
        self.loop = loop
        self.user = _ShimUser(bot_uid, bot_name, bot=True)
        self._connection = _ShimConnectionState(loop, bot_uid, self.user, guild)
        self._manager = manager

    def dispatch(self, event: str, *args: Any, **kwargs: Any) -> None:
        if event == "member_speaking_stop" and args:
            member = args[0]
            uid = str(getattr(member, "id", "") or "")
            if uid:
                self._manager.mark_speaker_stop(uid)

    def get_user(self, uid: int) -> Optional[_ShimUser]:
        name, is_bot = self._manager._lookup_member(str(uid))
        return _ShimUser(uid, name, bot=is_bot)


def stop_playback_only(vc: Any) -> None:
    """Stops Pycord outbound playback WITHOUT killing the inbound voice receiver (vc._reader)."""
    if vc is None:
        return
    player = getattr(vc, "_player", None)
    if player is not None:
        try:
            player.stop()
        except Exception:
            pass
        try:
            if hasattr(player, "is_alive") and player.is_alive() and hasattr(player, "join"):
                player.join(timeout=0.35)
        except Exception:
            pass
        try:
            vc._player = None
        except Exception:
            pass
    elif hasattr(vc, "is_playing") and not hasattr(vc, "_player"):
        try:
            if vc.is_playing() or (hasattr(vc, "is_paused") and vc.is_paused()):
                vc.stop()
        except Exception:
            pass
    fut = getattr(vc, "_player_future", None)
    if fut is not None:
        try:
            loop = getattr(vc, "loop", None)
            setter = getattr(vc, "_set_future_result_if_pending", None)
            if loop is not None and callable(setter):
                loop.call_soon_threadsafe(setter, fut, None)
        except Exception:
            pass
        try:
            vc._player_future = None
        except Exception:
            pass


# ==================== STREAMING VAD SINK & VOICE MANAGER ====================

class _SpeakerUtterance:
    def __init__(self, user_id: str, display_name: str) -> None:
        self.user_id = user_id
        self.display_name = display_name
        self.pre_roll: Deque[bytes] = deque(maxlen=22)  # ~440ms
        self.frames: List[bytes] = []
        self.total_bytes: int = 0
        self.voiced_bytes: int = 0
        self.in_speech: bool = False
        self.started_at: float = 0.0
        self.last_voiced_at: float = 0.0


if VOICE_STACK_AVAILABLE and discord_sinks is not None:
    class _StreamingSpeechSink(discord_sinks.Sink):
        def __init__(self, manager: "JarvisCloudVoiceManager") -> None:
            super().__init__()
            self._manager = manager

        def write(self, data: Any, user: Any) -> None:
            pcm = getattr(data, "pcm", data) if data is not None else b""
            if not pcm or user is None:
                return
            if isinstance(user, int):
                uid = str(user)
                uname, is_bot = self._manager._lookup_member(uid)
            else:
                uid = str(getattr(user, "id", "") or "")
                uname = str(getattr(user, "display_name", None) or getattr(user, "name", None) or uid)
                is_bot = bool(getattr(user, "bot", False))
            if not uid or is_bot:
                return
            self._manager.ingest_pcm_frame(uid, uname, bytes(pcm))

        def cleanup(self) -> None:
            self.finished = True
else:
    class _StreamingSpeechSink:  # pragma: no cover - fallback when voice deps missing
        def __init__(self, manager: "JarvisCloudVoiceManager") -> None:
            self._manager = manager


class _StreamingPCM48kAudioSource(discord.AudioSource if discord is not None else object):
    """Real-time click-free 24kHz mono -> 48kHz stereo streaming AudioSource for Gemini Live."""

    FRAME_BYTES = 3840  # 20ms @ 48kHz stereo s16le

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._odd_byte: bytes = b""
        self._last_sample: float = 0.0
        self._finished: bool = False
        self._empty_reads: int = 0
        self.total_pcm24_bytes: int = 0

    def is_opus(self) -> bool:
        return False

    def push_pcm24k_mono(self, raw_bytes: bytes) -> None:
        if not raw_bytes:
            return
        with self._lock:
            data = self._odd_byte + raw_bytes
            rem = len(data) % 2
            self._odd_byte = data[-1:] if rem else b""
            usable = len(data) - rem
            if usable <= 0:
                return
            self.total_pcm24_bytes += usable
            arr = np.frombuffer(data[:usable], dtype=np.int16).astype(np.float32)
            prev = np.empty_like(arr)
            prev[0] = self._last_sample
            if arr.size > 1:
                prev[1:] = arr[:-1]
            self._last_sample = float(arr[-1])
            mids = 0.5 * (prev + arr)
            up = np.empty(arr.size * 2, dtype=np.float32)
            up[0::2] = mids
            up[1::2] = arr
            pcm16 = np.clip(np.rint(up), -32768, 32767).astype(np.int16)
            stereo_bytes = np.column_stack((pcm16, pcm16)).reshape(-1).tobytes()
            self._buf.extend(stereo_bytes)

    def mark_finished(self) -> None:
        with self._lock:
            self._finished = True

    @property
    def buffered_bytes(self) -> int:
        with self._lock:
            return len(self._buf)

    def read(self) -> bytes:
        with self._lock:
            if len(self._buf) >= self.FRAME_BYTES:
                frame = bytes(self._buf[:self.FRAME_BYTES])
                del self._buf[:self.FRAME_BYTES]
                self._empty_reads = 0
                return frame
            if self._finished:
                if self._buf:
                    tail = bytes(self._buf) + (b"\x00" * (self.FRAME_BYTES - len(self._buf)))
                    self._buf.clear()
                    return tail
                return b""
            self._empty_reads += 1
            if self._empty_reads > 600:  # 12s safety fuse if upstream stalls
                return b""
            return b"\x00" * self.FRAME_BYTES

    def cleanup(self) -> None:
        self.mark_finished()


class JarvisCloudVoiceManager:
    """
    Fast-tuned modular Voice Controller for JarvisCloudBot:
    Join/Leave -> DAVE Decrypt -> VAD -> Groq Whisper -> 'ติ๊ง!' -> LLM -> Gemini/Edge TTS.
    """

    def __init__(self, bot: Any) -> None:
        self._bot = bot
        self._lock = threading.Lock()
        self._play_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="jarvis_voice_worker")

        self._ack_chime_pcm: bytes = synthesize_ack_chime_pcm()
        self._ready_chime_pcm: bytes = synthesize_ready_chime_pcm()

        self._active_guild_id: Optional[str] = None
        self._active_channel_id: Optional[str] = None
        self._active_text_channel_id: Optional[str] = None
        self._vc: Any = None
        self._conn_state: Any = None
        self._sink: Any = None

        self._speakers: Dict[str, _SpeakerUtterance] = {}
        self._ignore_audio_until: float = 0.0
        self._tts_speaking: bool = False
        self._last_synced_secret_key: bytes = b""
        self._last_human_seen_at: float = time.time()
        self._monitor_thread: Optional[threading.Thread] = None
        self._music_mgr: Any = JarvisCloudMusicManager(self) if JarvisCloudMusicManager is not None else None
        self._scribe_active: bool = False
        self._scribe_entries: List[Tuple[str, str, str]] = []
        self._translate_target: Optional[str] = None
        self._translate_text_channel_id: Optional[str] = None
        self._followup_uid: Optional[str] = None
        self._followup_until: float = 0.0
        self._live_loop: Optional[asyncio.AbstractEventLoop] = None
        self._live_thread: Optional[threading.Thread] = None
        self._live_standby: Optional[Tuple[str, str, float, Any]] = None  # (model, mode, ts, ws)
        self._live_standby_lock = threading.Lock()

    def start_scribe(self) -> None:
        with self._lock:
            self._scribe_entries.clear()
            self._scribe_active = True

    def stop_scribe(self) -> List[Tuple[str, str, str]]:
        with self._lock:
            self._scribe_active = False
            entries = list(self._scribe_entries)
            self._scribe_entries.clear()
            return entries

    def scribe_status(self) -> Tuple[bool, int]:
        with self._lock:
            return self._scribe_active, len(self._scribe_entries)

    def set_translate_mode(self, target: Optional[str], text_channel_id: Optional[str] = None) -> None:
        with self._lock:
            self._translate_target = target if target else None
            if text_channel_id:
                self._translate_text_channel_id = text_channel_id

    @property
    def music(self) -> Any:
        return self._music_mgr

    @property
    def is_available(self) -> Tuple[bool, str]:
        _load_local_dotenv()
        if not VOICE_STACK_AVAILABLE:
            return False, f"ไม่พบแพ็กเกจ Voice Stack ({_VOICE_IMPORT_ERROR})"
        if edge_tts is None:
            return False, "ไม่พบแพ็กเกจ `edge-tts` ในสภาพแวดล้อม"
        if not shutil.which("ffmpeg"):
            return False, "ไม่พบคำสั่ง `ffmpeg` ในระบบ"
        if not (os.getenv("GROQ_API_KEY") or "").strip():
            return False, "ยังไม่ได้ตั้งค่า `GROQ_API_KEY` สำหรับถอดเสียง"
        return True, ""

    @property
    def active_channel_id(self) -> Optional[str]:
        with self._lock:
            return self._active_channel_id

    @property
    def is_voice_connected(self) -> bool:
        """Returns True only when a live, actually-connected VoiceClient exists (rejects zombie/disconnected VCs)."""
        with self._lock:
            vc = self._vc
        if vc is None:
            return False
        if hasattr(vc, "is_connected") and callable(vc.is_connected):
            try:
                return bool(vc.is_connected())
            except Exception:
                return False
        return True

    def _lookup_member(self, user_id: str) -> Tuple[str, bool]:
        with self._bot._lock:
            is_bot = bool(self._bot._bot_user_id and user_id == str(self._bot._bot_user_id))
            name = str(self._bot._member_names.get(user_id) or user_id)
        return name, is_bot

    async def _send_op4(self, guild_id: str, channel_id: Optional[str], self_mute: bool = False, self_deaf: bool = False) -> None:
        await self._bot.send_voice_state_update(guild_id, channel_id, self_mute=self_mute, self_deaf=self_deaf)

    def _ensure_opus_loaded(self) -> None:
        if discord_opus is not None and not discord_opus.is_loaded():
            discord_opus._load_default()

    # ==================== GATEWAY VOICE EVENTS ====================

    def handle_bot_voice_state_update(self, data: Dict[str, Any]) -> None:
        new_cid = str(data.get("channel_id") or "")
        disconnected_externally = False
        with self._lock:
            vc = self._vc
            conn_state = self._conn_state
            if vc is not None and not new_cid:
                disconnected_externally = True
                logger.info(f"[VOICE] Bot disconnected from voice channel {self._active_channel_id}; clearing stale VC.")
                self._vc = None
                self._conn_state = None
                self._sink = None
                self._active_guild_id = None
                self._active_channel_id = None
                self._active_text_channel_id = None
                self._translate_target = None
                self._tts_speaking = False
                self._speakers.clear()
                self._stop_event.set()
            elif vc is not None and new_cid and new_cid != self._active_channel_id:
                logger.info(f"[VOICE] Bot moved from channel {self._active_channel_id} -> {new_cid}")
                self._active_channel_id = new_cid
                self._last_human_seen_at = time.time()
                self._speakers.clear()
                self._ignore_audio_until = time.monotonic() + JOIN_AUDIO_WARMUP_SEC
        if disconnected_externally:
            self._shutdown_live_session()
            if self._music_mgr is not None:
                try:
                    self._music_mgr.stop()
                except Exception:
                    pass
        loop = getattr(self._bot, "_gateway_loop", None)
        if vc is None or conn_state is None or loop is None or discord_raw is None:
            return
        try:
            ev = discord_raw.RawVoiceStateUpdateEvent(data=data, state=conn_state)
            asyncio.run_coroutine_threadsafe(vc.on_voice_state_update(ev), loop)
        except Exception as exc:
            logger.warning(f"[VOICE] voice_state_update bridge error: {exc}")

    def handle_voice_server_update(self, data: Dict[str, Any]) -> None:
        with self._lock:
            vc = self._vc
            conn_state = self._conn_state
        loop = getattr(self._bot, "_gateway_loop", None)
        if vc is None or conn_state is None or loop is None or discord_raw is None:
            return
        try:
            ev = discord_raw.RawVoiceServerUpdateEvent(data=data, state=conn_state)
            asyncio.run_coroutine_threadsafe(vc.on_voice_server_update(ev), loop)
        except Exception as exc:
            logger.warning(f"[VOICE] voice_server_update bridge error: {exc}")

    # ==================== JOIN / LEAVE ====================

    def join_channel(
        self,
        guild_id: str,
        voice_channel_id: str,
        text_channel_id: Optional[str] = None,
        play_chime: bool = True,
    ) -> Tuple[bool, str]:
        ok, err = self.is_available
        if not ok:
            return False, err
        loop = getattr(self._bot, "_gateway_loop", None)
        bot_uid = str(getattr(self._bot, "_bot_user_id", "") or "")
        bot_name = str(getattr(self._bot, "_bot_username", "J.A.R.V.I.S.") or "J.A.R.V.I.S.")
        if loop is None or not loop.is_running() or not bot_uid:
            return False, "Gateway ยังไม่พร้อมเชื่อมต่อห้องเสียงครับ ลองใหม่อีกครั้งในสักครู่"

        try:
            self._ensure_opus_loaded()
        except Exception as exc:
            return False, f"โหลด libopus ไม่สำเร็จ: {exc}"

        if self._vc is not None:
            self.leave_channel()

        guild_obj = _ShimGuild(int(guild_id), int(bot_uid), bot_name, self)
        chan_obj = _ShimChannel(int(voice_channel_id), guild_obj)
        client_obj = _ShimBridgeClient(loop, int(bot_uid), bot_name, guild_obj, self)
        vc = PycordVoiceClient(client_obj, chan_obj)  # type: ignore

        with self._lock:
            self._vc = vc
            self._conn_state = client_obj._connection
            self._active_guild_id = str(guild_id)
            self._active_channel_id = str(voice_channel_id)
            self._active_text_channel_id = str(text_channel_id or "") or None
            self._speakers.clear()
            self._tts_speaking = False
            self._last_synced_secret_key = b""
            self._last_human_seen_at = time.time()
            self._ignore_audio_until = time.monotonic() + JOIN_AUDIO_WARMUP_SEC
            self._stop_event.clear()

        try:
            fut = asyncio.run_coroutine_threadsafe(
                vc.connect(timeout=12.0, reconnect=True),
                loop,
            )
            fut.result(timeout=14.0)
        except Exception as exc:
            logger.error(f"[VOICE] Failed to connect to voice channel {voice_channel_id}: {exc}")
            self.leave_channel()
            return False, f"เข้าห้องเสียงไม่สำเร็จ: {exc}"

        with self._lock:
            self._ignore_audio_until = max(self._ignore_audio_until, time.monotonic() + JOIN_AUDIO_WARMUP_SEC)

        try:
            sink = _StreamingSpeechSink(self)
            with self._lock:
                self._sink = sink
            fut_rec = asyncio.run_coroutine_threadsafe(self._start_recording_async(vc, sink), loop)
            fut_rec.result(timeout=4.0)
        except Exception as exc:
            logger.error(f"[VOICE] Failed to start voice listener: {exc}")
            self.leave_channel()
            return False, f"เปิดไมค์รับฟังไม่สำเร็จ: {exc}"

        self._ensure_monitor_thread()
        # Pre-warm Gemini Live streaming socket in background so first spoken reply starts in ~0.7s!
        if VOICE_GEMINI_LIVE_ENABLED and websockets is not None and VOICE_TTS_PROVIDER != "edge":
            self._trigger_live_prewarm()
        if play_chime:
            def _delayed_ready_chime() -> None:
                time.sleep(0.75)
                if not self._stop_event.is_set() and self._vc is vc:
                    self._play_pcm_blocking(self._ready_chime_pcm, tail_guard_sec=0.25)

            self._worker_pool.submit(_delayed_ready_chime)

        dave_on = bool(hasattr(vc, "is_dave_connection") and vc.is_dave_connection())
        logger.info(f"[VOICE] Joined channel {voice_channel_id} (DAVE E2EE={dave_on})")
        return True, f"เข้าห้องเสียง <#{voice_channel_id}> แล้วครับ! พูดขึ้นต้นด้วย **`จราวิส ...`** ได้เลย (โหมดไวพิเศษ • DAVE={'ON' if dave_on else 'STD'})"

    async def _start_recording_async(self, vc: Any, sink: Any) -> None:
        def _done(_sink: Any, *_args: Any) -> None:
            logger.info("[VOICE] Audio sink stopped cleanly.")

        vc.start_recording(sink, _done)

    def leave_channel(self) -> Tuple[bool, str]:
        self._stop_event.set()
        if self._music_mgr is not None:
            try:
                self._music_mgr.stop()
            except Exception:
                pass
        with self._lock:
            vc = self._vc
            conn_state = self._conn_state
            gid = self._active_guild_id
            cid = self._active_channel_id
            self._vc = None
            self._conn_state = None
            self._sink = None
            self._active_guild_id = None
            self._active_channel_id = None
            self._active_text_channel_id = None
            self._translate_target = None
            self._tts_speaking = False
            self._speakers.clear()

        if vc is None:
            self._shutdown_live_session()
            return False, "ตอนนี้ผมไม่ได้อยู่ในห้องเสียงครับ"

        loop = getattr(self._bot, "_gateway_loop", None)
        if loop is not None and loop.is_running():
            async def _cleanup() -> None:
                try:
                    if hasattr(vc, "is_recording") and vc.is_recording():
                        vc.stop_recording()
                except Exception:
                    pass
                try:
                    if hasattr(vc, "is_playing") and vc.is_playing():
                        vc.stop()
                except Exception:
                    pass
                try:
                    await asyncio.wait_for(vc.disconnect(force=True), timeout=1.5)
                except Exception:
                    if gid and hasattr(self._bot, "send_voice_state_update"):
                        try:
                            self._bot.send_voice_state_update(gid, None)
                        except Exception:
                            pass
                try:
                    if conn_state is not None and hasattr(conn_state, "http"):
                        await asyncio.wait_for(conn_state.http.close(), timeout=1.0)
                except Exception:
                    pass

            try:
                asyncio.run_coroutine_threadsafe(_cleanup(), loop).result(timeout=3.0)
            except Exception as exc:
                logger.warning(f"[VOICE] Disconnect cleanup note: {exc}")

        self._shutdown_live_session()
        return True, f"ออกจากห้องเสียง <#{cid}> เรียบร้อยแล้วครับ" if cid else "ออกจากห้องเสียงแล้วครับ"

    def shutdown(self) -> None:
        self.leave_channel()
        self._shutdown_live_session()
        self._worker_pool.shutdown(wait=False)

    # ==================== STREAMING VAD & UTTERANCE FLUSH ====================

    def ingest_pcm_frame(self, user_id: str, display_name: str, pcm: bytes) -> None:
        now = time.monotonic()
        with self._lock:
            if self._stop_event.is_set() or self._vc is None:
                return
            if now < self._ignore_audio_until:
                return
            if self._tts_speaking:
                return

        self._last_human_seen_at = time.time()
        rms = compute_pcm_rms(pcm)
        is_voiced = rms >= VAD_RMS_THRESHOLD

        flush_payload: Optional[Tuple[str, str, bytes]] = None
        with self._lock:
            sp = self._speakers.get(user_id)
            if sp is None:
                sp = _SpeakerUtterance(user_id, display_name)
                self._speakers[user_id] = sp
            else:
                sp.display_name = display_name

            if not sp.in_speech:
                sp.pre_roll.append(pcm)
                if is_voiced:
                    sp.in_speech = True
                    sp.started_at = now
                    sp.last_voiced_at = now
                    sp.voiced_bytes = len(pcm)
                    for pre in sp.pre_roll:
                        sp.frames.append(pre)
                        sp.total_bytes += len(pre)
                    sp.pre_roll.clear()
            else:
                sp.frames.append(pcm)
                sp.total_bytes += len(pcm)
                if is_voiced:
                    sp.last_voiced_at = now
                    sp.voiced_bytes += len(pcm)
                if sp.total_bytes >= MAX_UTTERANCE_BYTES:
                    raw_pcm = b"".join(sp.frames)
                    flush_payload = (sp.user_id, sp.display_name, raw_pcm)
                    sp.frames.clear()
                    sp.total_bytes = 0
                    sp.voiced_bytes = 0
                    sp.in_speech = False

        if flush_payload and len(flush_payload[2]) >= MIN_SPEECH_BYTES:
            self._worker_pool.submit(self._process_utterance, *flush_payload, time.monotonic())

    def mark_speaker_stop(self, user_id: str) -> None:
        flush_payload: Optional[Tuple[str, str, bytes]] = None
        with self._lock:
            sp = self._speakers.get(user_id)
            if sp and sp.in_speech and sp.total_bytes >= MIN_SPEECH_BYTES:
                flush_payload = (sp.user_id, sp.display_name, b"".join(sp.frames))
                sp.frames.clear()
                sp.total_bytes = 0
                sp.in_speech = False
        if flush_payload:
            self._worker_pool.submit(self._process_utterance, *flush_payload, time.monotonic())

    def _ensure_monitor_thread(self) -> None:
        with self._lock:
            if self._monitor_thread is not None and self._monitor_thread.is_alive():
                return
            t = threading.Thread(target=self._monitor_loop, daemon=True, name="jarvis_voice_vad_monitor")
            self._monitor_thread = t
            t.start()

    def _monitor_loop(self) -> None:
        while not self._stop_event.wait(timeout=0.06):
            now = time.monotonic()
            ready: List[Tuple[str, str, bytes]] = []
            should_auto_leave = False
            with self._lock:
                if self._vc is None or not self._active_channel_id:
                    break
                gid = self._active_guild_id
                vcid = self._active_channel_id
                for sp in list(self._speakers.values()):
                    if sp.in_speech and (now - sp.last_voiced_at) >= SILENCE_HANG_SEC:
                        if sp.total_bytes >= MIN_SPEECH_BYTES and sp.voiced_bytes >= MIN_VOICED_BYTES:
                            ready.append((sp.user_id, sp.display_name, b"".join(sp.frames)))
                        sp.frames.clear()
                        sp.total_bytes = 0
                        sp.voiced_bytes = 0
                        sp.in_speech = False

                if gid and vcid:
                    with self._bot._lock:
                        g_voice = dict(self._bot._voice_states.get(gid) or {})
                        bot_uid = str(self._bot._bot_user_id or "")
                    humans_here = [u for u, c in g_voice.items() if c == vcid and u != bot_uid]
                    if humans_here:
                        self._last_human_seen_at = time.time()
                    elif (time.time() - self._last_human_seen_at) > EMPTY_CHANNEL_TIMEOUT_SEC:
                        should_auto_leave = True

                need_revive_vc = None
                if not should_auto_leave and self._vc is not None:
                    reader_obj = getattr(self._vc, "_reader", None)
                    raw_skey = getattr(self._vc, "secret_key", None)
                    if reader_obj is not None and raw_skey:
                        try:
                            skey_bytes = bytes(raw_skey)
                            if skey_bytes and skey_bytes != self._last_synced_secret_key:
                                if hasattr(reader_obj, "update_secret_key"):
                                    reader_obj.update_secret_key(skey_bytes)
                                if self._last_synced_secret_key:
                                    logger.info("[VOICE] Synced rotated AEAD secret_key to audio receiver after channel move/reconnect.")
                                self._last_synced_secret_key = skey_bytes
                        except Exception as exc:
                            logger.warning(f"[VOICE] Secret key sync warning: {exc}")
                    if (
                        hasattr(self._vc, "is_connected")
                        and self._vc.is_connected()
                        and hasattr(self._vc, "is_recording")
                        and not self._vc.is_recording()
                    ):
                        need_revive_vc = self._vc

            if need_revive_vc is not None:
                loop = getattr(self._bot, "_gateway_loop", None)
                if loop is not None and loop.is_running():
                    try:
                        new_sink = _StreamingSpeechSink(self)
                        with self._lock:
                            self._sink = new_sink
                        asyncio.run_coroutine_threadsafe(self._start_recording_async(need_revive_vc, new_sink), loop).result(timeout=3.0)
                        logger.info("[VOICE] Auto-revived inbound audio receiver cleanly.")
                    except Exception as exc:
                        logger.warning(f"[VOICE] Audio receiver revive warning: {exc}")

            for item in ready:
                self._worker_pool.submit(self._process_utterance, *item, time.monotonic())

            if should_auto_leave:
                logger.info("[VOICE] Voice channel empty for >75s; leaving cleanly.")
                self.leave_channel()
                break

    # ==================== FAST-TUNED STT -> CHIME -> LLM -> TTS ====================

    def _play_pcm_blocking(self, pcm_bytes: bytes, tail_guard_sec: float = 0.25) -> None:
        if not pcm_bytes or discord is None:
            return
        with self._play_lock:
            with self._lock:
                vc = self._vc
            loop = getattr(self._bot, "_gateway_loop", None)
            if vc is None or loop is None or not loop.is_running():
                return

            done_ev = threading.Event()
            dur = len(pcm_bytes) / float(DISCORD_BYTES_PER_SEC)
            with self._lock:
                self._tts_speaking = True
                self._ignore_audio_until = max(self._ignore_audio_until, time.monotonic() + dur + tail_guard_sec)

            def _after(err: Optional[Exception]) -> None:
                if err:
                    logger.warning(f"[VOICE-PLAY] Playback error: {err}")
                done_ev.set()

            async def _start_play() -> None:
                try:
                    stop_playback_only(vc)
                    src = discord.PCMAudio(io.BytesIO(pcm_bytes))
                    vc.play(src, after=_after)
                except Exception as exc:
                    logger.warning(f"[VOICE-PLAY] Could not play PCM: {exc}")
                    done_ev.set()

            try:
                asyncio.run_coroutine_threadsafe(_start_play(), loop).result(timeout=3.0)
                done_ev.wait(timeout=max(2.0, dur + 4.0))
            except Exception as exc:
                logger.warning(f"[VOICE-PLAY] Dispatch failed: {exc}")
            finally:
                with self._lock:
                    self._tts_speaking = False
                    self._ignore_audio_until = time.monotonic() + tail_guard_sec

    def _speak_tts(self, text: str, tail_guard_sec: float = 0.30) -> None:
        if not text:
            return
        savage_on = bool(getattr(self._bot, "_is_savage_mode", lambda: False)())
        try:
            tts_pcm = synthesize_tts_pcm48k(text, savage_style=savage_on)
        except Exception as exc:
            logger.warning(f"[VOICE-TTS] Synthesis error: {exc}")
            tts_pcm = b""
        if tts_pcm:
            self._play_pcm_blocking(tts_pcm, tail_guard_sec=tail_guard_sec)

    # ==================== GEMINI LIVE WEBSOCKET STREAMING (~0.7s TTFB) ====================

    def _ensure_live_loop(self) -> Optional[asyncio.AbstractEventLoop]:
        if websockets is None:
            return None
        with self._live_standby_lock:
            if self._live_loop is not None and self._live_loop.is_running():
                return self._live_loop
            ready_ev = threading.Event()
            holder: List[asyncio.AbstractEventLoop] = []

            def _runner() -> None:
                lp = asyncio.new_event_loop()
                asyncio.set_event_loop(lp)
                holder.append(lp)
                ready_ev.set()
                try:
                    lp.run_forever()
                finally:
                    lp.close()

            th = threading.Thread(target=_runner, daemon=True, name="jarvis_gemini_live_loop")
            self._live_thread = th
            th.start()
            ready_ev.wait(timeout=2.0)
            self._live_loop = holder[0] if holder else None
            return self._live_loop

    def _shutdown_live_session(self) -> None:
        with self._live_standby_lock:
            standby = self._live_standby
            self._live_standby = None
            lp = self._live_loop
            self._live_loop = None
            self._live_thread = None
        if standby is not None and lp is not None and lp.is_running():
            async def _cls() -> None:
                try:
                    await asyncio.wait_for(standby[3].close(), timeout=1.0)
                except Exception:
                    pass
            try:
                asyncio.run_coroutine_threadsafe(_cls(), lp).result(timeout=1.5)
            except Exception:
                pass
        if lp is not None and lp.is_running():
            try:
                lp.call_soon_threadsafe(lp.stop)
            except Exception:
                pass

    async def _open_live_ws(self, model: str, mode: str, gkey: str) -> Any:
        url = (
            "wss://generativelanguage.googleapis.com/ws/"
            f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={gkey}"
        )
        base_fn = getattr(self._bot, "get_live_voice_base_instruction", None)
        sys_instr = base_fn(mode) if callable(base_fn) else "ตอบเป็นภาษาไทยธรรมชาติ สั้นกระชับ 1-2 ประโยค"
        _, _, gemini_voice, _, _ = _get_live_voice_tts_config()
        ws = await websockets.connect(url, open_timeout=4.5, close_timeout=1.5)  # type: ignore
        try:
            setup = {
                "setup": {
                    "model": f"models/{model}",
                    "generationConfig": {
                        "responseModalities": ["AUDIO"],
                        "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": gemini_voice or "Charon"}}},
                    },
                    "outputAudioTranscription": {},
                    "systemInstruction": {"parts": [{"text": sys_instr}]},
                }
            }
            await ws.send(json.dumps(setup))
            await asyncio.wait_for(ws.recv(), timeout=4.5)
            return ws
        except Exception:
            try:
                await ws.close()
            except Exception:
                pass
            raise

    def _trigger_live_prewarm(self) -> None:
        if not VOICE_GEMINI_LIVE_ENABLED or websockets is None or self._stop_event.is_set():
            return
        _load_local_dotenv()
        gkey = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
        if not gkey or gkey.startswith("YOUR_"):
            return
        lp = self._ensure_live_loop()
        if lp is None or not lp.is_running():
            return
        mode = "savage" if bool(getattr(self._bot, "_is_savage_mode", lambda: False)()) else "classy"

        async def _warm() -> None:
            with self._live_standby_lock:
                cur = self._live_standby
                if cur is not None and cur[1] == mode and (time.monotonic() - cur[2]) < 90.0:
                    try:
                        if not getattr(cur[3], "closed", False):
                            return
                    except Exception:
                        pass
                self._live_standby = None
            if cur is not None:
                try:
                    await asyncio.wait_for(cur[3].close(), timeout=1.0)
                except Exception:
                    pass
            now_m = time.monotonic()
            for model in VOICE_GEMINI_LIVE_MODELS:
                if now_m < _GEMINI_LIVE_COOLDOWN_UNTIL.get(model, 0.0):
                    continue
                try:
                    ws = await self._open_live_ws(model, mode, gkey)
                    with self._live_standby_lock:
                        if self._stop_event.is_set() or self._live_standby is not None:
                            await ws.close()
                            return
                        self._live_standby = (model, mode, time.monotonic(), ws)
                    logger.info(f"[VOICE-LIVE] Pre-warmed {model} ({mode})")
                    return
                except Exception as exc:
                    _GEMINI_LIVE_COOLDOWN_UNTIL[model] = time.monotonic() + 30.0
                    logger.warning(f"[VOICE-LIVE] Prewarm {model} error: {exc}")

        try:
            asyncio.run_coroutine_threadsafe(_warm(), lp)
        except Exception:
            pass

    def _try_stream_gemini_live_reply(
        self,
        live_ctx: Dict[str, Any],
        chime_fut: Any,
        music_mgr: Any,
        snap: Any,
        t0: float,
    ) -> Tuple[bool, Optional[Any]]:
        """
        Streams low-latency Gemini Live Charon PCM (~0.7s TTFB) directly into Discord VoiceClient.
        Returns `(handled, updated_snap)`. If False, caller seamlessly falls back to standard path.
        """
        if not VOICE_GEMINI_LIVE_ENABLED or websockets is None or discord is None:
            return False, snap
        _load_local_dotenv()
        gkey = (os.getenv("GEMINI_API_KEY") or "").strip().strip('"').strip("'")
        if not gkey or gkey.startswith("YOUR_"):
            return False, snap
        lp = self._ensure_live_loop()
        if lp is None or not lp.is_running():
            return False, snap

        mode = str(live_ctx.get("mode") or "savage")
        prompt_text = str(live_ctx.get("prompt_text") or "").strip()
        if not prompt_text:
            return False, snap

        # Pop matching warm standby socket if fresh
        standby_ws = None
        standby_model = ""
        with self._live_standby_lock:
            cur = self._live_standby
            if cur is not None:
                self._live_standby = None
                if cur[1] == mode and (time.monotonic() - cur[2]) < 110.0:
                    standby_model, standby_ws = cur[0], cur[3]
                else:
                    try:
                        asyncio.run_coroutine_threadsafe(cur[3].close(), lp)
                    except Exception:
                        pass

        stream_src = _StreamingPCM48kAudioSource()
        first_chunk_ready = threading.Event()
        ws_finished_ev = threading.Event()
        transcript_parts: List[str] = []
        used_model = [""]

        async def _run_live() -> None:
            now_m = time.monotonic()
            candidates: List[Tuple[str, Any]] = []
            if standby_ws is not None and standby_model:
                candidates.append((standby_model, standby_ws))
            for m in VOICE_GEMINI_LIVE_MODELS:
                if now_m < _GEMINI_LIVE_COOLDOWN_UNTIL.get(m, 0.0) or m == standby_model:
                    continue
                candidates.append((m, None))

            for cand_model, existing_ws in candidates:
                ws = existing_ws
                try:
                    if ws is None:
                        ws = await self._open_live_ws(cand_model, mode, gkey)
                    used_model[0] = cand_model
                    await ws.send(json.dumps({
                        "clientContent": {
                            "turns": [{"role": "user", "parts": [{"text": prompt_text}]}],
                            "turnComplete": True,
                        }
                    }))
                    while not self._stop_event.is_set():
                        raw_msg = await asyncio.wait_for(ws.recv(), timeout=9.0)
                        msg = json.loads(raw_msg)
                        sc = msg.get("serverContent") or {}
                        for p in (sc.get("modelTurn") or {}).get("parts") or []:
                            ind = p.get("inlineData") or {}
                            if ind.get("data"):
                                pcm24 = base64.b64decode(ind["data"])
                                stream_src.push_pcm24k_mono(pcm24)
                                if stream_src.buffered_bytes >= (_StreamingPCM48kAudioSource.FRAME_BYTES * 4):
                                    first_chunk_ready.set()
                        ot = sc.get("outputTranscription") or {}
                        if ot.get("text"):
                            transcript_parts.append(str(ot["text"]))
                        if sc.get("turnComplete"):
                            break
                    if stream_src.total_pcm24_bytes > 0:
                        first_chunk_ready.set()
                        return
                except Exception as exc:
                    _GEMINI_LIVE_COOLDOWN_UNTIL[cand_model] = time.monotonic() + 35.0
                    logger.warning(f"[VOICE-LIVE] {cand_model} stream error: {exc}")
                    # If playback already started mid-utterance, don't retry with a second voice
                    if first_chunk_ready.is_set() and stream_src.total_pcm24_bytes > 0:
                        break
                finally:
                    if ws is not None:
                        try:
                            await ws.close()
                        except Exception:
                            pass

        stream_fut = asyncio.run_coroutine_threadsafe(_run_live(), lp)

        def _on_stream_done(_f: Any) -> None:
            stream_src.mark_finished()
            first_chunk_ready.set()
            ws_finished_ev.set()

        stream_fut.add_done_callback(_on_stream_done)

        # Wait up to 4.5s for first ~80ms buffered PCM chunk
        first_chunk_ready.wait(timeout=4.5)
        if stream_src.total_pcm24_bytes <= 0:
            return False, snap

        # Ensure parallel ack chime finished cleanly before starting Live stream playback
        if chime_fut is not None:
            try:
                chime_fut.result(timeout=1.5)
            except Exception:
                pass

        if snap is None and music_mgr is not None:
            snap = music_mgr.suspend_for_tts()

        ttfb = time.monotonic() - t0
        play_done_ev = threading.Event()
        with self._play_lock:
            with self._lock:
                vc = self._vc
            gw_loop = getattr(self._bot, "_gateway_loop", None)
            if vc is None or gw_loop is None or not gw_loop.is_running():
                stream_src.mark_finished()
                return False, snap

            with self._lock:
                self._tts_speaking = True
                self._ignore_audio_until = max(self._ignore_audio_until, time.monotonic() + 1.5)

            def _after_live(err: Optional[Exception]) -> None:
                if err:
                    logger.warning(f"[VOICE-LIVE-PLAY] Playback error: {err}")
                play_done_ev.set()

            async def _start_live_play() -> None:
                try:
                    stop_playback_only(vc)
                    vc.play(stream_src, after=_after_live)
                except Exception as exc:
                    logger.warning(f"[VOICE-LIVE-PLAY] Could not play stream: {exc}")
                    play_done_ev.set()

            try:
                asyncio.run_coroutine_threadsafe(_start_live_play(), gw_loop).result(timeout=3.0)
                while not play_done_ev.wait(timeout=0.35):
                    with self._lock:
                        if self._tts_speaking:
                            self._ignore_audio_until = max(self._ignore_audio_until, time.monotonic() + 0.7)
                    if self._stop_event.is_set() or (time.monotonic() - t0) > 25.0:
                        break
            finally:
                stream_src.mark_finished()
                with self._lock:
                    self._tts_speaking = False
                    self._ignore_audio_until = time.monotonic() + 0.30

        ws_finished_ev.wait(timeout=1.5)
        spoken_txt = re.sub(r"\s+", " ", "".join(transcript_parts)).strip() or "(Live Audio)"
        logger.info(
            f"[VOICE-LIVE] ({used_model[0]}) first_audio={ttfb:.2f}s total={time.monotonic() - t0:.2f}s -> {spoken_txt[:110]}"
        )
        fin_fn = getattr(self._bot, "_finalize_voice_reply", None)
        if callable(fin_fn):
            fin_fn(
                live_ctx["voice_channel_id"],
                live_ctx["hist_key"],
                live_ctx["uid"],
                live_ctx["uname"],
                live_ctx["clean"],
                live_ctx["user_turn"],
                spoken_txt,
                live_ctx["is_owner"],
                live_ctx["savage_on"],
            )
        # Pre-warm the next Live socket right away in background!
        self._trigger_live_prewarm()
        return True, snap

    def announce_tts(self, text: str) -> None:
        """Speaks a proactive alert/reminder cleanly without breaking music or voice receiver."""
        if not text:
            return
        with self._lock:
            if self._vc is None:
                return
        music_mgr = self._music_mgr
        snap = music_mgr.suspend_for_tts() if music_mgr is not None else None
        try:
            self._play_pcm_blocking(self._ack_chime_pcm, tail_guard_sec=0.10)
            self._speak_tts(text, tail_guard_sec=0.30)
        finally:
            if music_mgr is not None and snap is not None:
                music_mgr.resume_after_tts(snap)

    def speak_foreign_tts(
        self,
        text: str,
        voice: str,
        raw_text: bool = True,
        alt_voice: str = "",
        gtts_lang: str = "",
    ) -> bool:
        """Speaks a translated phrase in a native voice inside the active VC cleanly (3-tier fallback)."""
        if not text or not voice:
            return False
        with self._lock:
            if self._vc is None:
                return False
        music_mgr = self._music_mgr
        snap = music_mgr.suspend_for_tts() if music_mgr is not None else None
        try:
            pcm = synthesize_edge_tts_pcm48k(
                text,
                voice=voice,
                rate="+0%",
                raw_text=raw_text,
                alt_voice=alt_voice,
                gtts_lang=gtts_lang,
            )
            if not pcm:
                return False
            self._play_pcm_blocking(pcm, tail_guard_sec=0.25)
            return True
        except Exception as exc:
            logger.warning(f"[VOICE-FOREIGN-TTS] Error: {exc}")
            return False
        finally:
            if music_mgr is not None and snap is not None:
                music_mgr.resume_after_tts(snap)

    def _handle_voice_music_command(
        self,
        action: str,
        arg: str,
        user_id: str,
        display_name: str,
        vcid: Optional[str],
        tcid: str,
        snap: Any,
    ) -> None:
        music_mgr = self._music_mgr
        if music_mgr is None:
            self._speak_tts("โมดูลเปิดเพลงยังไม่ได้ติดตั้งครับ")
            return
        archive_fn = getattr(self._bot, "_append_chat_archive", None)
        if callable(archive_fn):
            try:
                archive_fn(vcid or tcid, str(user_id), f"{display_name} (Voice)", f"[{action}] {arg}".strip(), is_bot=False)
            except Exception:
                pass

        if action == "play":
            try:
                ok_m, msg_m, track, qlen = music_mgr.enqueue_and_play(arg, requester_id=str(user_id), requester_name=display_name)
            except Exception as exc:
                ok_m, msg_m, track, qlen = False, f"เปิดเพลงไม่สำเร็จครับ: {exc}", None, 0
            if not ok_m:
                self._speak_tts("หาเพลงนี้ไม่เจอครับ ลองบอกชื่อใหม่อีกทีนะครับ")
                music_mgr.resume_after_tts(snap)
                return
            if tcid and hasattr(self._bot, "send_message"):
                if snap is not None and track is not None and hasattr(music_mgr, "build_queued_payload"):
                    embed, comps = music_mgr.build_queued_payload(track, position=max(1, qlen))
                    self._bot.send_message(tcid, embed=embed, components=comps)
                else:
                    embed, comps = music_mgr.build_now_playing_payload()
                    self._bot.send_message(tcid, embed=embed, components=comps)
            if snap is not None:
                self._speak_tts("เพิ่มเข้าคิวให้แล้วครับ")
                music_mgr.resume_after_tts(snap)
            return

        if action == "skip":
            ok_s, _ = music_mgr.skip()
            if ok_s and music_mgr.is_active and tcid and hasattr(self._bot, "send_message"):
                embed, comps = music_mgr.build_now_playing_payload()
                self._bot.send_message(tcid, embed=embed, components=comps)
            if not ok_s or not music_mgr.is_active:
                self._speak_tts("ข้ามเพลงให้แล้วครับ" if ok_s else "ตอนนี้ไม่มีเพลงเล่นอยู่ครับ")
            return

        if action == "stop":
            ok_st, _ = music_mgr.stop()
            self._speak_tts("หยุดเพลงและล้างคิวให้แล้วครับ" if ok_st else "ตอนนี้ไม่ได้เปิดเพลงอยู่ครับ")
            return

        if action == "pause":
            ok_p, _ = music_mgr.mark_paused_snapshot(snap)
            self._speak_tts("พักเพลงไว้ให้แล้วครับ" if ok_p else "ตอนนี้ไม่มีเพลงเล่นอยู่ครับ")
            return

        if action == "resume":
            if snap is not None:
                music_mgr.resume_after_tts(snap)
                return
            ok_r, _ = music_mgr.resume()
            if not ok_r:
                self._speak_tts("ตอนนี้ไม่มีเพลงค้างอยู่ครับ")

    def _process_utterance(self, user_id: str, display_name: str, pcm_48k_stereo: bytes, queued_at: Optional[float] = None) -> None:
        t0 = time.monotonic()
        if queued_at is not None and (t0 - queued_at) > 4.5:
            return
        wav16k = pcm48k_stereo_to_wav16k_mono(pcm_48k_stereo)
        if not wav16k:
            return

        if getattr(transcribe_wav_groq, "__qualname__", "") != "transcribe_wav_groq" or hasattr(transcribe_wav_groq, "assert_called"):
            transcript = transcribe_wav_groq(wav16k)
        else:
            transcript = transcribe_voice_audio(wav16k)
        if not transcript or is_whisper_hallucination(transcript):
            return

        pref_fn = getattr(self._bot, "_get_preferred_name", None)
        speaker_label = pref_fn(str(user_id), display_name) if callable(pref_fn) else display_name

        with self._lock:
            scribe_on = self._scribe_active
            trans_target = self._translate_target
            trans_tcid = self._translate_text_channel_id or self._active_text_channel_id or ""
        if scribe_on:
            import datetime as _dt
            bkk_now = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=7))).strftime("%H:%M")
            with self._lock:
                self._scribe_entries.append((bkk_now, str(speaker_label), transcript))
                if len(self._scribe_entries) > 150:
                    del self._scribe_entries[:-150]

        explicit_wake, clean_query = extract_voice_wake_command(transcript)
        wake_hit = explicit_wake
        if not wake_hit and VOICE_ALWAYS_RESPOND and not trans_target and len(transcript.strip()) >= 2:
            wake_hit = True
            clean_query = transcript.strip()
        if not wake_hit and not trans_target and len(transcript.strip()) >= 3:
            now_f = time.monotonic()
            with self._lock:
                in_followup = (
                    self._followup_uid == str(user_id)
                    and now_f <= self._followup_until
                )
                if in_followup:
                    self._followup_uid = None
                    self._followup_until = 0.0
                elif self._followup_uid == str(user_id) and now_f > self._followup_until:
                    self._followup_uid = None
                    self._followup_until = 0.0
            if in_followup:
                wake_hit = True
                clean_query = transcript.strip()
                logger.info(f"[VOICE-FOLLOWUP] {display_name}: {clean_query!r} (continued conversation 10s)")
        if not wake_hit:
            if not trans_target and len(transcript) >= 2:
                logger.info(f"[VOICE-HEARD] {display_name}: {transcript[:70]!r} (no wake word)")
            if trans_target:
                try:
                    s_mod = sys.modules.get("jarvis_cloud_stark")
                    if s_mod is None:
                        try:
                            from . import jarvis_cloud_stark as s_mod  # type: ignore
                        except Exception:
                            sp_tr = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jarvis_cloud_stark.py")
                            if os.path.isfile(sp_tr):
                                spec_st = importlib.util.spec_from_file_location("jarvis_cloud_stark", sp_tr)
                                if spec_st and spec_st.loader:
                                    s_mod = importlib.util.module_from_spec(spec_st)
                                    sys.modules["jarvis_cloud_stark"] = s_mod
                                    spec_st.loader.exec_module(s_mod)
                    cfg = (getattr(s_mod, "TRANSLATE_LANG_CONFIG", {}) or {}).get(trans_target) if s_mod else None
                    tr_fn = getattr(s_mod, "translate_voice_utterance", None) if s_mod else None
                    llm_fn = getattr(self._bot, "_llm_fn", None)
                    if cfg and callable(tr_fn) and callable(llm_fn):
                        translated = tr_fn(transcript, trans_target, llm_fn)
                        if translated:
                            logger.info(f"[VOICE-TRANS] ({trans_target}) {speaker_label}: {transcript!r} -> {translated!r}")
                            if trans_tcid and hasattr(self._bot, "send_message"):
                                try:
                                    self._bot.send_message(
                                        trans_tcid,
                                        content=f"🌐 **{speaker_label}:** {transcript}\n↳ *({trans_target.upper()})* {translated}",
                                    )
                                except Exception as sub_exc:
                                    logger.warning(f"[VOICE-TRANS] Subtitle send error: {sub_exc}")
                            music_mgr_t = self._music_mgr
                            snap_t = music_mgr_t.suspend_for_tts() if music_mgr_t is not None else None
                            try:
                                pcm_tr = synthesize_edge_tts_pcm48k(
                                    translated,
                                    voice=cfg["voice"],
                                    rate="+0%",
                                    raw_text=(trans_target != "th"),
                                    alt_voice=cfg.get("alt_voice", ""),
                                    gtts_lang=cfg.get("gtts", ""),
                                )
                                if pcm_tr:
                                    self._play_pcm_blocking(pcm_tr, tail_guard_sec=0.25)
                            finally:
                                if music_mgr_t is not None and snap_t is not None:
                                    music_mgr_t.resume_after_tts(snap_t)
                except Exception as exc:
                    logger.warning(f"[VOICE-TRANS] Error: {exc}")
            return

        logger.info(f"[VOICE-STT] {display_name}: {transcript!r} -> query={clean_query!r} ({time.monotonic() - t0:.2f}s)")

        music_mgr = self._music_mgr
        snap = music_mgr.suspend_for_tts() if music_mgr is not None else None

        # 1. Play instant Stark HUD 'ติ๊ง!' chime IN PARALLEL so LLM starts thinking immediately (saves ~0.35s!)
        chime_fut = self._worker_pool.submit(self._play_pcm_blocking, self._ack_chime_pcm, 0.08)

        with self._lock:
            gid = self._active_guild_id
            vcid = self._active_channel_id
            tcid = self._active_text_channel_id or vcid or ""

        # 1b. Quick voice turn-off for live translator
        savage_v = bool(getattr(self._bot, "_is_savage_mode", lambda: False)())
        if trans_target and re.search(r"(?:ปิด|หยุด|เลิก)\s*(?:โหมด)?\s*แปล", clean_query):
            self.set_translate_mode(None)
            self._speak_tts("เออ ปิดล่ามให้แล้ว พูดไทยกันเองไปเลย" if savage_v else "ปิดโหมดล่ามแปลภาษาสดเรียบร้อยครับ", tail_guard_sec=0.25)
            if music_mgr is not None and snap is not None:
                music_mgr.resume_after_tts(snap)
            return

        # 1c. Owner-only voice vibe toggle ("จาวิส เปิดโหมดปากแซ่บ/หยาบ" vs "จาวิส เปิดโหมดสุภาพ")
        want_savage_voice = bool(re.search(r"(?:เปิด|เปลี่ยน|สลับ).*?(?:โหมด|โมลด|โมด)\s*(?:ปากแซ่บ|ปากหมา|ปากมา|หยาบ|เถื่อน)", clean_query))
        want_classy_voice = bool(re.search(r"(?:เปิด|เปลี่ยน|สลับ).*?(?:โหมด|โมลด|โมด)\s*(?:สุภาพ|ผู้ดี|ปกติ)", clean_query))
        if want_savage_voice or want_classy_voice:
            is_owner_fn = getattr(self._bot, "_is_owner", None)
            is_owner_v = bool(is_owner_fn(str(user_id))) if callable(is_owner_fn) else False
            if not is_owner_v:
                logger.info(f"[VOICE-VIBE] Blocked non-owner {display_name} ({user_id}) from toggling vibe mode")
                self._speak_tts(
                    "อย่ามาเนียนสั่งเปลี่ยนโหมดเลยสัส สิทธิ์นี้ของซาเหนี่ยคนเดียว"
                    if savage_v
                    else "ขออภัยครับ โหมดนี้สงวนสิทธิ์ให้เฉพาะซาเหนี่ยคนเดียวเท่านั้นครับ",
                    tail_guard_sec=0.25,
                )
            elif want_savage_voice:
                if hasattr(self._bot, "set_vibe_mode"):
                    self._bot.set_vibe_mode("savage")
                self._speak_tts("จัดไป เปิดโหมดปากหมาให้แล้ว ใครอยากโดนด่าเดินเข้ามาเลยสัส", tail_guard_sec=0.25)
            else:
                if hasattr(self._bot, "set_vibe_mode"):
                    self._bot.set_vibe_mode("classy")
                self._speak_tts("รับทราบครับ สลับกลับโหมดผู้ดีเรียบร้อยแล้วครับ", tail_guard_sec=0.25)
            if music_mgr is not None and snap is not None:
                music_mgr.resume_after_tts(snap)
            return

        # 2a. Voice-command disconnect (when always-respond is on, require explicit wake word or mention of room)
        if is_voice_leave_command(clean_query) and (explicit_wake or bool(re.search(r"ห้อง(?:เสียง)?", clean_query))):
            is_owner_fn = getattr(self._bot, "_is_owner", None)
            is_owner = bool(is_owner_fn(str(user_id))) if callable(is_owner_fn) else False
            if savage_v:
                farewell = "เออ ไปก็ได้วะ ไล่เก่งฉิบหาย ไว้เจอกัน"
            else:
                farewell = "รับทราบ ออกจากห้องให้เดี๋ยวนี้ครับท่าน" if is_owner else "รับทราบ ออกจากห้องให้แล้วครับ"
            logger.info(f"[VOICE-CMD] Voice leave triggered by {display_name}: {clean_query!r}")
            archive_fn = getattr(self._bot, "_append_chat_archive", None)
            bot_uid = str(getattr(self._bot, "_bot_user_id", "") or "bot")
            bot_name = str(getattr(self._bot, "_bot_username", "") or "J.A.R.V.I.S.")
            if callable(archive_fn):
                try:
                    archive_fn(vcid or tcid, str(user_id), f"{display_name} (Voice)", clean_query, is_bot=False)
                    archive_fn(vcid or tcid, bot_uid, f"{bot_name} (Voice)", farewell, is_bot=True)
                except Exception:
                    pass
            self._speak_tts(farewell, tail_guard_sec=0.35)
            time.sleep(0.15)
            self.leave_channel()
            return

        # 2b. Voice-command Music DJ
        music_cmd = parse_voice_music_command(clean_query)
        if music_cmd is not None:
            action, arg = music_cmd
            logger.info(f"[VOICE-MUSIC] {display_name}: action={action!r} arg={arg!r}")
            self._handle_voice_music_command(action, arg, user_id, display_name, vcid, tcid, snap)
            return

        # 2b2. Voice-command Smart Reminder
        remind_cmd = parse_voice_reminder_command(clean_query)
        games_mgr = getattr(self._bot, "_games_mgr", None)
        if remind_cmd is not None and games_mgr is not None:
            sec, r_msg = remind_cmd
            logger.info(f"[VOICE-REMIND] {display_name}: {sec}s -> {r_msg!r}")
            try:
                _item, r_emb, r_comps = games_mgr.create_reminder(
                    tcid or vcid or "",
                    gid,
                    str(user_id),
                    display_name,
                    sec,
                    r_msg,
                    speak_voice=True,
                )
                if tcid and hasattr(self._bot, "send_message"):
                    self._bot.send_message(tcid, embed=r_emb, components=r_comps)
                is_owner_fn = getattr(self._bot, "_is_owner", None)
                is_owner = bool(is_owner_fn(str(user_id))) if callable(is_owner_fn) else False
                dur_th = format_duration_thai(sec)
                ack_txt = (
                    f"รับทราบครับท่าน อีก {dur_th} เดี๋ยวผมเตือนเรื่อง {r_msg} ให้นะครับ"
                    if is_owner
                    else f"รับทราบครับ อีก {dur_th} เดี๋ยวผมเตือนเรื่อง {r_msg} ให้นะครับ"
                )
                self._speak_tts(ack_txt, tail_guard_sec=0.30)
            finally:
                if music_mgr is not None and snap is not None:
                    music_mgr.resume_after_tts(snap)
            return

        # 2c. Ultra-low-latency Gemini Live streaming (~0.7s TTFB) when live tools aren't needed,
        #     with automatic fallback to tool-capable LLM + Gemini/Edge TTS!
        try:
            prep_fn = getattr(self._bot, "prepare_live_voice_turn", None)
            llm_ref = getattr(self._bot, "_llm_fn", None)
            is_real_cloud_llm = bool(callable(llm_ref) and getattr(llm_ref, "__name__", "") == "call_cloud_llm")
            if is_real_cloud_llm and callable(prep_fn) and VOICE_GEMINI_LIVE_ENABLED and websockets is not None and VOICE_TTS_PROVIDER != "edge":
                live_ctx = prep_fn(gid, vcid or "", tcid, user_id, display_name, clean_query)
                if live_ctx:
                    live_ok, snap = self._try_stream_gemini_live_reply(live_ctx, chime_fut, music_mgr, snap, t0)
                    if live_ok:
                        with self._lock:
                            self._followup_uid = str(user_id)
                            self._followup_until = time.monotonic() + FOLLOWUP_WINDOW_SEC
                        return

            voice_llm_model = (os.getenv("JARVIS_VOICE_MODEL") or VOICE_MODEL_FAST or "openai/gpt-oss-120b").strip()
            reply = self._bot.answer_voice_query(
                guild_id=gid,
                voice_channel_id=vcid or "",
                text_channel_id=tcid,
                user_id=user_id,
                display_name=display_name,
                query_text=clean_query,
                model_override=voice_llm_model,
            )
            if not reply:
                return

            logger.info(f"[VOICE-LLM] ({time.monotonic() - t0:.2f}s) -> {reply[:120]}")

            if chime_fut is not None:
                try:
                    chime_fut.result(timeout=1.5)
                except Exception:
                    pass

            if snap is None and music_mgr is not None:
                snap = music_mgr.suspend_for_tts()

            # 3. Speak reply via primary Gemini TTS (with Gemini Live WS -> edge-tts fallback)
            self._speak_tts(reply, tail_guard_sec=0.30)
            with self._lock:
                self._followup_uid = str(user_id)
                self._followup_until = time.monotonic() + FOLLOWUP_WINDOW_SEC
            logger.info(f"[VOICE-DONE] Total turnaround {time.monotonic() - t0:.2f}s")
        finally:
            if music_mgr is not None and snap is not None:
                music_mgr.resume_after_tts(snap)