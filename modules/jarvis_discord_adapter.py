"""
Module: modules/jarvis_discord_adapter.py
Author: J.A.R.V.I.S. Systems Engineering
Description:
  Modular Discord Bot Adapter (Gateway v10 + REST API v10) for J.A.R.V.I.S.
  - Zero extra pip dependencies (uses `websockets` + `requests` already in C:\\JARVIS\\venv)
  - Implements J.A.R.V.I.S. Lifecycle Protocol (initialize, execute_intent, get_telemetry, shutdown)
  - Concurrency-safe: dedicated daemon thread + ThreadPoolExecutor + Event teardown + Lock telemetry
  - Gateway v10 RESUME (OP 6), Dynamic Telemetry Presence (OP 3), and HTTP 429 retry handling
  - Multimodal attachments (inbound Images -> Vision, Audio -> STT, PDF/DOCX/Code -> text; outbound file uploads & !screenshot)
  - Native Slash Commands (/status, /brief, /clear, /pc, /sandbox, /devlog) & Interactive Buttons (INTERACTION_CREATE)
  - Channel-Aware Intelligence via JarvisDiscordAutomation (system-alerts, daily-brief, ideas-grill, dev-logs, sandbox-lab)
"""

from __future__ import annotations

import asyncio
import base64
from collections import deque
import ctypes
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Deque, Dict, List, Optional, Set, Tuple

import requests

try:
    import websockets
except ImportError:
    websockets = None  # type: ignore

try:
    from jarvis_text_utils import normalize_thai_text
except (ImportError, ModuleNotFoundError):
    try:
        from modules.jarvis_text_utils import normalize_thai_text
    except (ImportError, ModuleNotFoundError):
        def normalize_thai_text(text: str, preserve_newlines: bool = False) -> str:
            if not text:
                return ""
            text = text.replace("เเ", "แ").replace("ะา", "ำ").replace("ํา", "ำ").replace("ํ้า", "้ำ")
            text = text.replace("\u200b", "").replace("\u200c", "").replace("\u200d", "").replace("\ufeff", "")
            text = re.sub(r"([่้๊๋ิีึืุูัํ])\1+", r"\1", text)
            if preserve_newlines:
                return re.sub(r"\n{3,}", "\n\n", text.replace("\r\n", "\n")).strip()
            return text

try:
    from modules.jarvis_discord_automation import (
        COLOR_AMBER,
        COLOR_CYAN,
        COLOR_EMERALD,
        COLOR_ROSE,
        PUBLIC_HANGOUT_ROLES,
        JarvisDiscordAutomation,
        build_dev_log_embed,
        build_pc_confirm_components,
        build_status_components,
        derive_idea_thread_name,
        extract_python_code,
        format_ideas_grill_prompt,
        run_isolated_python_sandbox,
    )
    from modules.jarvis_discord_friends import JarvisDiscordFriends, build_sorting_hat_prompt
except (ImportError, ModuleNotFoundError):
    from jarvis_discord_automation import (  # type: ignore
        COLOR_AMBER,
        COLOR_CYAN,
        COLOR_EMERALD,
        COLOR_ROSE,
        PUBLIC_HANGOUT_ROLES,
        JarvisDiscordAutomation,
        build_dev_log_embed,
        build_pc_confirm_components,
        build_status_components,
        derive_idea_thread_name,
        extract_python_code,
        format_ideas_grill_prompt,
        run_isolated_python_sandbox,
    )
    from jarvis_discord_friends import JarvisDiscordFriends, build_sorting_hat_prompt  # type: ignore

logger = logging.getLogger("JARVIS.DiscordAdapter")

DISCORD_API_BASE = "https://discord.com/api/v10"
DISCORD_GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
DISCORD_USER_AGENT = "DiscordBot (https://nachapol.industries/jarvis, 1.1)"

# Discord Gateway Intents bitmasks
INTENT_GUILDS = 1 << 0
INTENT_GUILD_MEMBERS = 1 << 1
INTENT_GUILD_MESSAGES = 1 << 9
INTENT_DIRECT_MESSAGES = 1 << 12
INTENT_MESSAGE_CONTENT = 1 << 15

INTENTS_FULL = (
    INTENT_GUILDS
    | INTENT_GUILD_MEMBERS
    | INTENT_GUILD_MESSAGES
    | INTENT_DIRECT_MESSAGES
    | INTENT_MESSAGE_CONTENT
)  # 37379
INTENTS_BASIC = INTENT_GUILDS | INTENT_GUILD_MESSAGES | INTENT_DIRECT_MESSAGES  # 4609

# Fallback .env path shared with the Antigravity Discord plugin
ANTIGRAVITY_DISCORD_ENV = Path.home() / ".gemini" / "config" / "plugins" / "discord" / ".env"

MAX_INBOUND_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MiB safe download cap
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
AUDIO_EXTS = {".ogg", ".wav", ".mp3", ".m4a", ".webm", ".flac"}
DOC_EXTS = {".pdf", ".docx", ".xlsx"}
TEXT_CODE_EXTS = {
    ".txt", ".md", ".py", ".json", ".csv", ".log", ".yaml", ".yml",
    ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".sql", ".ini", ".toml", ".sh", ".ps1",
}

LEVEL_COLORS = {
    "info": 0x38BDF8,      # Electric Cyan
    "success": 0x34D399,   # Emerald
    "warning": 0xFBBF24,   # Amber
    "error": 0xF43F5E,     # Rose Red
}

SLASH_COMMAND_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "name": "status",
        "description": "แสดงการ์ด Live Telemetry ของเครื่องและบอท J.A.R.V.I.S. พร้อมปุ่มควบคุม",
        "type": 1,
    },
    {
        "name": "brief",
        "description": "สรุปรายงานประจำวัน (สุขภาพเครื่อง, โควต้า AI, อีเมล, สถิติบอท)",
        "type": 1,
    },
    {
        "name": "clear",
        "description": "เคลียร์แชทในห้องนี้ (เก็บป้าย Welcome Embed และข้อความปักหมุดไว้)",
        "type": 1,
        "options": [
            {
                "name": "amount",
                "description": "จำนวนข้อความที่ต้องการล้าง (1-100, ค่าเริ่มต้น 100)",
                "type": 4,
                "required": False,
                "min_value": 1,
                "max_value": 100,
            }
        ],
    },
    {
        "name": "devlog",
        "description": "แสดงประวัติ Git Commits ล่าสุดและสถานะ Working Tree ของโปรเจกต์ J.A.R.V.I.S.",
        "type": 1,
        "options": [
            {
                "name": "count",
                "description": "จำนวน Commit ที่ต้องการแสดง (1-15, ค่าเริ่มต้น 5)",
                "type": 4,
                "required": False,
                "min_value": 1,
                "max_value": 15,
            }
        ],
    },
    {
        "name": "sandbox",
        "description": "รันโค้ด Python แบบแยกสภาพแวดล้อมปลอดภัย (Sandbox timeout 5s)",
        "type": 1,
        "options": [
            {
                "name": "code",
                "description": "โค้ด Python ที่ต้องการทดสอบรัน",
                "type": 3,
                "required": True,
            }
        ],
    },
    {
        "name": "pc",
        "description": "ควบคุมเครื่องคอมพิวเตอร์หลักของท่าน (เฉพาะเจ้าของในห้องส่วนตัว)",
        "type": 1,
        "options": [
            {
                "name": "action",
                "description": "คำสั่งที่ต้องการดำเนินการ",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "status — ดูสถานะเครื่อง", "value": "status"},
                    {"name": "screenshot — แคปภาพหน้าจอส่งกลับมา", "value": "screenshot"},
                    {"name": "lock — ล็อกหน้าจอ Windows (ต้องกดยืนยัน)", "value": "lock"},
                    {"name": "sleep — พักเครื่อง Sleep (ต้องกดยืนยัน)", "value": "sleep"},
                ],
            }
        ],
    },
    {
        "name": "party",
        "description": "สร้างการ์ดนัดตี้เล่นเกมพร้อมปุ่มลงชื่อ ไปด้วย / ตามไป / ติดธุระ",
        "type": 1,
        "options": [
            {
                "name": "game",
                "description": "ชื่อเกมที่นัดเล่น (เช่น Valorant, LoL, Minecraft)",
                "type": 3,
                "required": True,
            },
            {
                "name": "time",
                "description": "เวลานัด (เช่น 21:00, คืนนี้)",
                "type": 3,
                "required": False,
            },
            {
                "name": "note",
                "description": "หมายเหตุเพิ่มเติม (เช่น ขอครบ 5 คน)",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "pick",
        "description": "สุ่มเลือกเกม/ตัวเลือก หรือสุ่มแบ่งทีม A/B แบบยุติธรรม",
        "type": 1,
        "options": [
            {
                "name": "items",
                "description": "รายการที่ต้องการสุ่ม คั่นด้วยจุลภาค , (เช่น Valorant, Apex, LoL)",
                "type": 3,
                "required": True,
            },
            {
                "name": "mode",
                "description": "โหมดการสุ่ม (ค่าเริ่มต้น: สุ่ม 1 อย่าง)",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "one — สุ่มเลือก 1 อย่าง", "value": "one"},
                    {"name": "teams — สุ่มแบ่ง 2 ทีม (A / B)", "value": "teams"},
                ],
            },
        ],
    },
    {
        "name": "poll",
        "description": "สร้างโพลโหวตด่วนแบบกดปุ่มพร้อมแถบเปอร์เซ็นต์สดๆ",
        "type": 1,
        "options": [
            {
                "name": "question",
                "description": "คำถามที่ต้องการโหวต",
                "type": 3,
                "required": True,
            },
            {
                "name": "options",
                "description": "ตัวเลือก 2-5 ข้อ คั่นด้วย , หรือ | (เช่น ชาบู, หมูกระทะ, ส้มตำ)",
                "type": 3,
                "required": True,
            },
        ],
    },
    {
        "name": "sort",
        "description": "🪄 สวมหมวกคัดสรรบ้านฮอกวอตส์ (🦁 Gryffindor / 🐍 Slytherin / 🦅 Ravenclaw / 🦡 Hufflepuff)",
        "type": 1,
    },
    {
        "name": "trivia",
        "description": "🧠 เล่นเกมทายคำถาม Harry Potter / Marvel / Death Note ชิงแต้ม Leaderboard!",
        "type": 1,
        "options": [
            {
                "name": "category",
                "description": "เลือกหมวดคำถาม (ค่าเริ่มต้น: รวมทุกจักรวาล)",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🌌 รวมทุกจักรวาล (HP × Marvel × Death Note)", "value": "all"},
                    {"name": "🪄 Harry Potter", "value": "hp"},
                    {"name": "🦾 Marvel / Iron Man", "value": "marvel"},
                    {"name": "🍎 Death Note", "value": "dn"},
                ],
            }
        ],
    },
    {
        "name": "leaderboard",
        "description": "🏆 ดูตารางคะแนนเกม Trivia ประจำเซิร์ฟเวอร์ S̷A̷N̷I̷O̷R",
        "type": 1,
    },
    {
        "name": "announce",
        "description": "🗞️ ออกประกาศลงหนังสือพิมพ์เดลี่พรอเฟ็ต (เฉพาะ 👑 Founder)",
        "type": 1,
        "options": [
            {
                "name": "title",
                "description": "พาดหัวข่าว / หัวข้อประกาศ",
                "type": 3,
                "required": True,
            },
            {
                "name": "message",
                "description": "รายละเอียดประกาศ",
                "type": 3,
                "required": True,
            },
            {
                "name": "ping_friends",
                "description": "แท็กแจ้งเตือนยศ 🛡️ เพื่อนซี้ ด้วยหรือไม่",
                "type": 5,
                "required": False,
            },
        ],
    },
]

FRIEND_PUBLIC_COMMANDS = {"party", "pick", "poll", "sort", "trivia", "leaderboard"}


def load_discord_token(explicit_token: Optional[str] = None) -> str:
    """
    Loads DISCORD_TOKEN from:
      1. Explicit parameter
      2. Environment variable DISCORD_TOKEN (loaded from C:\\JARVIS\\.env)
      3. Fallback Antigravity Discord plugin .env
    Never logs or reveals the token value.
    """
    candidates = [explicit_token, os.getenv("DISCORD_TOKEN")]

    if ANTIGRAVITY_DISCORD_ENV.exists():
        try:
            for raw_line in ANTIGRAVITY_DISCORD_ENV.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                if key.strip() == "DISCORD_TOKEN":
                    candidates.append(val.strip().strip('"').strip("'"))
                    break
        except Exception as exc:
            logger.debug(f"[DISCORD] Could not read fallback plugin .env: {exc}")

    for cand in candidates:
        if not cand:
            continue
        token = cand.strip().strip('"').strip("'")
        if token.lower().startswith("bot "):
            token = token[4:].strip()
        if token and token != "YOUR_DISCORD_BOT_TOKEN_HERE":
            return token

    return ""


def format_reply_for_discord(text: str) -> str:
    """
    Sanitizes J.A.R.V.I.S. AI responses for Discord while preserving Discord Markdown
    (bold, italic, code blocks, lists).
    """
    if not text:
        return "ดำเนินการเรียบร้อยครับเจ้านาย"

    s = text

    if "[SILENT_EXECUTION]" in s:
        s = s.replace("[SILENT_EXECUTION]", "").strip()
        if not s:
            return "ดำเนินการเรียบร้อยแล้วครับเจ้านาย"

    # Strip internal HUD / system directive tags
    s = re.sub(r"\[WINDOW:[^\]]*\]", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\[END_WINDOW\]", "", s, flags=re.IGNORECASE)
    s = re.sub(
        r"\[(?:ANTICIPATORY|DEEP THOUGHT|INTERNAL|PROTOCOL|SENTINEL|SYSTEM|VOICE MODE|LINE [A-Z]+|TASK QUEUE|IMAGE CACHE)[^\]]*\]",
        "",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"\[[A-Z0-9_\s]{5,}\]", "", s)

    # Strip HTML tags while keeping line breaks and Discord native mentions (<@...>, <@&...>, <#...>, <t:...>)
    s = re.sub(r"<img[^>]*>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</?(?:div|span|p|hr)[^>]*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"</?(?!(?:a?:[A-Za-z0-9_]+:\d+>|t:\d+|[a-z0-9_-]+:\d+>))[a-zA-Z][^>]*>", "", s)

    # Clean zero-width artifacts and normalize Thai typography while keeping line breaks
    s = s.replace("\xa0", " ")
    s = normalize_thai_text(s, preserve_newlines=True)

    # Restore clean line breaks before inline Markdown headings (outside fenced code blocks)
    parts = re.split(r"(```[\s\S]*?```)", s)
    for idx in range(0, len(parts), 2):
        parts[idx] = re.sub(r"([^\n])[ \t]+(#{1,6}[ \t]+)", r"\1\n\n\2", parts[idx])
    s = "".join(parts)

    s = re.sub(r"\n{3,}", "\n\n", s).strip()

    return s or "ดำเนินการเรียบร้อยแล้วครับเจ้านาย"


def split_discord_message(text: str, max_len: int = 1950) -> List[str]:
    """Splits text safely into Discord-sized chunks (<= 2000 chars per message)."""
    if not text:
        return []
    if len(text) <= max_len:
        return [text]

    chunks: List[str] = []
    remaining = text
    while len(remaining) > max_len:
        split_at = remaining.rfind("\n", 0, max_len)
        if split_at < max_len // 3:
            split_at = remaining.rfind(" ", 0, max_len)
        if split_at < max_len // 3:
            split_at = max_len
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return chunks


def _parse_id_set(raw: Optional[str]) -> Set[str]:
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _format_sandbox_result_embed(code: str, result: Dict[str, Any]) -> Dict[str, Any]:
    """Formats isolated Python sandbox execution result as a clean Discord Embed."""
    ok = bool(result.get("ok"))
    blocked = bool(result.get("blocked"))
    stdout = (result.get("stdout") or "").strip()
    stderr = (result.get("stderr") or "").strip()
    ms = int(result.get("duration_ms", 0))

    if blocked:
        title = "🛡️ Sandbox Blocked — คำสั่งถูกระงับเพื่อความปลอดภัย"
        color = COLOR_AMBER
    elif ok:
        title = f"🧪 Sandbox Execution Success ({ms} ms)"
        color = COLOR_EMERALD
    else:
        title = f"❌ Sandbox Execution Failed (exit={result.get('returncode')}, {ms} ms)"
        color = COLOR_ROSE

    fields: List[Dict[str, Any]] = []
    if stdout:
        fields.append({"name": "📤 Stdout", "value": f"```\n{stdout[:950]}\n```", "inline": False})
    if stderr:
        fields.append({"name": "⚠️ Stderr / Guard", "value": f"```\n{stderr[:950]}\n```", "inline": False})
    if not stdout and not stderr:
        fields.append({"name": "📤 Output", "value": "_(ไม่มีข้อความแสดงผลทาง stdout)_", "inline": False})

    return {
        "title": title,
        "description": f"```python\n{code[:600]}\n```",
        "color": color,
        "fields": fields,
        "footer": {"text": "J.A.R.V.I.S. Isolated Sandbox • AST Guarded"},
    }


class JarvisDiscordAdapter:
    """
    Encapsulated Discord Gateway + REST subsystem for J.A.R.V.I.S.
    Follows the J.A.R.V.I.S. Modular Subsystem Lifecycle Protocol.
    """

    def __init__(
        self,
        core_ref: Optional[Any] = None,
        chat_handler: Optional[Callable[[str, Dict[str, Any]], str]] = None,
        token: Optional[str] = None,
        command_prefix: str = "!jarvis",
        max_workers: int = 3,
    ):
        self.core = core_ref
        self._chat_handler = chat_handler
        self._explicit_token = token
        self._token = ""
        self._command_prefix = command_prefix.lower()
        self._allowed_channels: Set[str] = set()
        self._owner_ids: Set[str] = set()
        self._notify_channel_id: str = ""
        self._auto_role_id: str = ""
        self._welcome_channel_id: str = ""
        self._clear_toast_delay: float = 4.0
        self._enable_slash_sync: bool = True
        self._bot_mode: str = "all"  # "all" or "private_only" (when paired with Cloud F.R.I.D.A.Y. bot)

        self.is_active = False
        self._connected = False
        self._bot_user_id: Optional[str] = None
        self._application_id: Optional[str] = None
        self._bot_username: Optional[str] = None
        self._intents_mode: str = "full"

        # Gateway RESUME & Presence state
        self._session_id: Optional[str] = None
        self._resume_gateway_url: Optional[str] = None
        self._last_seq: Optional[int] = None
        self._active_ws: Optional[Any] = None

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._gateway_thread: Optional[threading.Thread] = None
        self._async_loop: Optional[asyncio.AbstractEventLoop] = None
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="jarvis_discord_worker")

        # Per-channel rolling conversation history (isolated per channel/thread)
        self._channel_history: Dict[str, Deque[Dict[str, str]]] = {}
        self._max_channel_history: int = 6

        # Companion Channel-Aware Automation & Public Friends subsystems
        self.automation = JarvisDiscordAutomation(adapter=self, core_ref=core_ref)
        self.friends = JarvisDiscordFriends(adapter=self)

        self._metrics: Dict[str, Any] = {
            "messages_received": 0,
            "messages_replied": 0,
            "notifications_sent": 0,
            "auto_roles_assigned": 0,
            "interactions_handled": 0,
            "attachments_processed": 0,
            "rate_limits": 0,
            "resumes": 0,
            "errors": 0,
            "reconnects": 0,
            "last_heartbeat_ts": 0.0,
        }

    # ==================== LIFECYCLE PROTOCOL ====================

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        """Initializes credentials, validates bot identity, automation, and starts Gateway thread."""
        cfg = config or {}
        try:
            self._token = load_discord_token(cfg.get("token") or self._explicit_token)
            if not self._token:
                logger.warning("[DISCORD] DISCORD_TOKEN not configured; adapter remains inactive.")
                self.is_active = False
                return False

            self._allowed_channels = _parse_id_set(
                cfg["allowed_channels"] if "allowed_channels" in cfg else os.getenv("DISCORD_ALLOWED_CHANNELS", "")
            )
            self._owner_ids = _parse_id_set(
                cfg["owner_ids"] if "owner_ids" in cfg else os.getenv("DISCORD_OWNER_USER_ID", "")
            )
            self._notify_channel_id = (
                cfg["notify_channel_id"] if "notify_channel_id" in cfg else os.getenv("DISCORD_NOTIFY_CHANNEL_ID", "")
            ).strip()
            self._auto_role_id = (
                cfg["auto_role_id"] if "auto_role_id" in cfg else os.getenv("DISCORD_AUTO_ROLE_ID", "")
            ).strip()
            self._welcome_channel_id = (
                cfg["welcome_channel_id"] if "welcome_channel_id" in cfg else os.getenv("DISCORD_WELCOME_CHANNEL_ID", "")
            ).strip()
            self._enable_slash_sync = bool(
                cfg.get(
                    "enable_slash_sync",
                    os.getenv("DISCORD_ENABLE_SLASH_SYNC", "true").lower() != "false",
                )
            )
            raw_mode = str(cfg["bot_mode"] if "bot_mode" in cfg else os.getenv("DISCORD_BOT_MODE", "all")).strip().lower()
            if raw_mode in ("private_only", "private", "owner_only"):
                self._bot_mode = "private_only"
            elif raw_mode in ("jarvis_core", "core", "chat_and_system"):
                self._bot_mode = "jarvis_core"
            else:
                self._bot_mode = "all"

            if not cfg.get("skip_verify", False):
                me = self._rest_request("GET", "/users/@me")
                if not me or not me.get("id"):
                    logger.error("[DISCORD] Failed to verify bot identity via /users/@me.")
                    self.is_active = False
                    return False
                with self._lock:
                    self._bot_user_id = str(me["id"])
                    self._application_id = str(me["id"])
                    self._bot_username = str(me.get("username", "J.A.R.V.I.S."))

            self.is_active = True
            self._stop_event.clear()

            # Initialize Channel-Aware Automation subsystem
            default_gw = os.getenv("DISCORD_ENABLE_GATEWAY", "true").strip().lower() != "false"
            start_gateway = bool(cfg["start_gateway"] if "start_gateway" in cfg else default_gw)
            auto_cfg = dict(cfg.get("automation_config") or {})
            auto_cfg.setdefault("start_worker", bool(cfg.get("start_automation", start_gateway)))
            if self._notify_channel_id:
                auto_cfg.setdefault("channels", {})
                auto_cfg["channels"].setdefault("system_alerts", self._notify_channel_id)
            if self._welcome_channel_id:
                auto_cfg.setdefault("channels", {})
                auto_cfg["channels"].setdefault("welcome", self._welcome_channel_id)
            self.automation.initialize(config=auto_cfg)
            self.friends.initialize(config=cfg.get("friends_config"))

            if start_gateway:
                if websockets is None:
                    logger.warning("[DISCORD] `websockets` not available; REST-only mode active.")
                else:
                    self._gateway_thread = threading.Thread(
                        target=self._gateway_thread_main,
                        daemon=True,
                        name="JARVIS-Discord-Gateway",
                    )
                    self._gateway_thread.start()

            logger.info(
                f"[DISCORD] Initialized successfully as '{self._bot_username or 'Bot'}' "
                f"(Gateway={'ON' if self._gateway_thread else 'REST-ONLY'})."
            )
            return True
        except Exception as exc:
            logger.error(f"[DISCORD] Initialization error: {exc}", exc_info=True)
            self.is_active = False
            return False

    def execute_intent(self, intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handles dispatched actions from ai_router, voice commands, or agent_office."""
        if not self.is_active:
            return {"status": "error", "message": "Discord adapter is inactive"}

        action = (intent or "").lower().strip()
        try:
            if action == "send_message":
                channel_id = str(params.get("channel_id") or self._notify_channel_id)
                content = str(params.get("content") or "")
                if not channel_id or not content:
                    return {"status": "error", "message": "channel_id and content are required"}
                res = self.send_message(channel_id, content, reply_to_message_id=params.get("reply_to"))
                return {"status": "success" if res else "error", "result": res}

            if action == "send_embed":
                channel_id = str(params.get("channel_id") or self._notify_channel_id)
                if not channel_id:
                    return {"status": "error", "message": "channel_id is required"}
                res = self.send_embed(
                    channel_id=channel_id,
                    title=str(params.get("title", "J.A.R.V.I.S.")),
                    description=str(params.get("description", "")),
                    color=int(params.get("color", LEVEL_COLORS["info"])),
                    fields=params.get("fields"),
                )
                return {"status": "success" if res else "error", "result": res}

            if action == "send_file":
                channel_id = str(params.get("channel_id") or self._notify_channel_id)
                file_path = str(params.get("file_path") or "")
                if not channel_id or not file_path:
                    return {"status": "error", "message": "channel_id and file_path are required"}
                p = Path(file_path)
                if not p.is_file():
                    return {"status": "error", "message": f"File not found: {file_path}"}
                res = self.send_file(
                    channel_id=channel_id,
                    file_bytes=p.read_bytes(),
                    filename=str(params.get("filename") or p.name),
                    content=str(params.get("content") or ""),
                )
                return {"status": "success" if res else "error", "result": res}

            if action == "notify":
                ok = self.send_notification(
                    message=str(params.get("message", "")),
                    title=str(params.get("title", "J.A.R.V.I.S. Notification")),
                    level=str(params.get("level", "info")),
                    channel_id=params.get("channel_id"),
                )
                return {"status": "success" if ok else "error"}

            if action == "status":
                return {"status": "success", "result": self.get_telemetry()}

            if action == "clear_channel":
                channel_id = str(params.get("channel_id") or "")
                if not channel_id:
                    return {"status": "error", "message": "channel_id is required"}
                deleted = self.clear_channel_messages(
                    channel_id=channel_id,
                    limit=int(params.get("limit", 100)),
                    keep_welcome_embeds=bool(params.get("keep_welcome_embeds", True)),
                )
                return {"status": "success", "deleted": deleted}

            if action in ("daily_brief", "dev_log", "approval_card", "sandbox_run"):
                return self.automation.execute_intent(action, params)

            return {"status": "error", "message": f"Unsupported intent: {intent}"}
        except Exception as exc:
            logger.error(f"[DISCORD] execute_intent({intent}) failed: {exc}", exc_info=True)
            return {"status": "error", "message": str(exc)}

    def get_telemetry(self) -> Dict[str, Any]:
        """Returns thread-safe status snapshot for HUD / Web dashboard."""
        with self._lock:
            return {
                "name": "JarvisDiscordAdapter",
                "active": self.is_active,
                "connected": self._connected,
                "bot_username": self._bot_username,
                "bot_user_id": self._bot_user_id,
                "intents_mode": self._intents_mode,
                "bot_mode": self._bot_mode,
                "session_resumable": bool(self._session_id),
                "channels_mapped": self.automation.registry.snapshot(),
                "metrics": dict(self._metrics),
            }

    def shutdown(self, timeout: float = 5.0) -> None:
        """Signals background Gateway & automation loops to stop and cleans up threads."""
        self.is_active = False
        self._stop_event.set()

        try:
            self.automation.shutdown(timeout=min(timeout, 3.0))
        except Exception as exc:
            logger.debug(f"[DISCORD] Automation shutdown warning: {exc}")
        try:
            self.friends.shutdown()
        except Exception as exc:
            logger.debug(f"[DISCORD] Friends subsystem shutdown warning: {exc}")

        loop = self._async_loop
        if loop and loop.is_running():
            try:
                for task in asyncio.all_tasks(loop):
                    loop.call_soon_threadsafe(task.cancel)
            except Exception:
                pass

        if self._gateway_thread and self._gateway_thread.is_alive():
            self._gateway_thread.join(timeout=timeout)
            if self._gateway_thread.is_alive():
                logger.warning(f"[DISCORD] Gateway thread did not stop within {timeout}s.")

        self._executor.shutdown(wait=False)
        with self._lock:
            self._connected = False
            self._active_ws = None
        logger.info("[DISCORD] Shut down cleanly.")

    # ==================== REST API HELPERS ====================

    def _headers(self, include_content_type: bool = True) -> Dict[str, str]:
        hdrs = {
            "Authorization": f"Bot {self._token}",
            "User-Agent": DISCORD_USER_AGENT,
        }
        if include_content_type:
            hdrs["Content-Type"] = "application/json"
        return hdrs

    def _rest_request(
        self,
        method: str,
        endpoint: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: float = 15.0,
        max_retries: int = 2,
    ) -> Optional[Any]:
        if not self._token:
            return None
        url = f"{DISCORD_API_BASE}{endpoint}"

        for attempt in range(max_retries + 1):
            try:
                resp = requests.request(
                    method=method.upper(),
                    url=url,
                    headers=self._headers(),
                    json=payload,
                    timeout=timeout,
                )
                if resp.status_code == 429:
                    with self._lock:
                        self._metrics["rate_limits"] += 1
                    if attempt < max_retries and not self._stop_event.is_set():
                        retry_after = 1.0
                        try:
                            data = resp.json()
                            retry_after = float(data.get("retry_after", retry_after))
                        except Exception:
                            hdr = getattr(resp, "headers", None) or {}
                            if "Retry-After" in hdr:
                                try:
                                    retry_after = float(hdr["Retry-After"])
                                except ValueError:
                                    pass
                        delay = max(0.1, min(retry_after, 5.0))
                        logger.warning(f"[DISCORD REST] HTTP 429 on {method} {endpoint}; retrying in {delay:.2f}s.")
                        self._stop_event.wait(timeout=delay)
                        continue
                if resp.status_code == 204:
                    return {"ok": True}
                if 200 <= resp.status_code < 300:
                    return resp.json() if resp.content else {"ok": True}
                logger.error(f"[DISCORD REST] HTTP {resp.status_code} on {method} {endpoint}: {resp.text[:200]}")
                with self._lock:
                    self._metrics["errors"] += 1
                return None
            except Exception as exc:
                logger.error(f"[DISCORD REST] Request failed ({method} {endpoint}): {exc}")
                with self._lock:
                    self._metrics["errors"] += 1
                return None
        return None

    def send_file(
        self,
        channel_id: str,
        file_bytes: bytes,
        filename: str,
        content: str = "",
        reply_to_message_id: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        timeout: float = 25.0,
    ) -> Optional[Dict[str, Any]]:
        """Uploads a binary file (image, screenshot, report) to a Discord channel via multipart/form-data."""
        if not self._token or not channel_id or not file_bytes:
            return None

        payload: Dict[str, Any] = {}
        if content:
            payload["content"] = format_reply_for_discord(content)[:1950]
        if reply_to_message_id:
            payload["message_reference"] = {"message_id": str(reply_to_message_id)}
        if embed:
            payload["embeds"] = [embed]

        url = f"{DISCORD_API_BASE}/channels/{channel_id}/messages"
        try:
            resp = requests.request(
                method="POST",
                url=url,
                headers=self._headers(include_content_type=False),
                data={"payload_json": json.dumps(payload, ensure_ascii=False)} if payload else None,
                files={"files[0]": (filename, file_bytes)},
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                return resp.json() if resp.content else {"ok": True}
            logger.error(f"[DISCORD REST] File upload failed HTTP {resp.status_code}: {resp.text[:200]}")
            with self._lock:
                self._metrics["errors"] += 1
            return None
        except Exception as exc:
            logger.error(f"[DISCORD REST] File upload exception: {exc}")
            with self._lock:
                self._metrics["errors"] += 1
            return None

    def trigger_typing(self, channel_id: str) -> None:
        self._rest_request("POST", f"/channels/{channel_id}/typing", timeout=5.0)

    def send_message(
        self,
        channel_id: str,
        content: str,
        reply_to_message_id: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        formatted = format_reply_for_discord(content) if content else ""
        chunks = split_discord_message(formatted) if formatted else [""]

        last_res: Optional[Dict[str, Any]] = None
        for idx, chunk in enumerate(chunks):
            payload: Dict[str, Any] = {}
            if chunk:
                payload["content"] = chunk
            if idx == 0 and reply_to_message_id:
                payload["message_reference"] = {"message_id": str(reply_to_message_id)}
            if idx == len(chunks) - 1 and embed:
                payload["embeds"] = [embed]
            if not payload:
                continue
            last_res = self._rest_request("POST", f"/channels/{channel_id}/messages", payload=payload)
        return last_res

    def send_components_message(
        self,
        channel_id: str,
        content: str = "",
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
        reply_to_message_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Sends a message containing Discord interactive components (Action Rows / Buttons)."""
        payload: Dict[str, Any] = {}
        if content:
            payload["content"] = format_reply_for_discord(content)[:1950]
        if embed:
            payload["embeds"] = [embed]
        if components is not None:
            payload["components"] = components
        if reply_to_message_id:
            payload["message_reference"] = {"message_id": str(reply_to_message_id)}
        if not payload:
            return None
        return self._rest_request("POST", f"/channels/{channel_id}/messages", payload=payload)

    def edit_message(
        self,
        channel_id: str,
        message_id: str,
        content: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {}
        if content is not None:
            payload["content"] = format_reply_for_discord(content)[:1950] if content else ""
        if embed is not None:
            payload["embeds"] = [embed]
        if components is not None:
            payload["components"] = components
        if not payload:
            return None
        return self._rest_request("PATCH", f"/channels/{channel_id}/messages/{message_id}", payload=payload)

    def pin_message(self, channel_id: str, message_id: str) -> bool:
        return self._rest_request("PUT", f"/channels/{channel_id}/pins/{message_id}") is not None

    def create_thread(
        self,
        channel_id: str,
        name: str,
        message_id: Optional[str] = None,
        auto_archive_duration: int = 1440,
    ) -> Optional[Dict[str, Any]]:
        payload: Dict[str, Any] = {
            "name": (name or "Thread")[:100],
            "auto_archive_duration": int(auto_archive_duration),
        }
        if message_id:
            endpoint = f"/channels/{channel_id}/messages/{message_id}/threads"
        else:
            endpoint = f"/channels/{channel_id}/threads"
            payload["type"] = 11
        return self._rest_request("POST", endpoint, payload=payload)

    def list_guild_channels(self, guild_id: str) -> List[Dict[str, Any]]:
        res = self._rest_request("GET", f"/guilds/{guild_id}/channels")
        return res if isinstance(res, list) else []

    def send_embed(
        self,
        channel_id: str,
        title: str,
        description: str,
        color: int = 0x38BDF8,
        fields: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        embed: Dict[str, Any] = {
            "title": title[:256],
            "description": format_reply_for_discord(description)[:4000],
            "color": color,
            "footer": {"text": "J.A.R.V.I.S. • Nachapol Industries"},
        }
        if fields:
            embed["fields"] = fields[:25]
        return self._rest_request("POST", f"/channels/{channel_id}/messages", payload={"embeds": [embed]})

    def send_notification(
        self,
        message: str,
        title: str = "J.A.R.V.I.S. Alert",
        level: str = "info",
        channel_id: Optional[str] = None,
    ) -> bool:
        target = (
            channel_id
            or self.automation.registry.get_channel_id("system_alerts")
            or self._notify_channel_id
            or ""
        ).strip()
        if not target:
            logger.debug("[DISCORD] Notification skipped: DISCORD_NOTIFY_CHANNEL_ID not set.")
            return False
        color = LEVEL_COLORS.get(level.lower(), LEVEL_COLORS["info"])
        res = self.send_embed(target, title=title, description=message, color=color)
        if res:
            with self._lock:
                self._metrics["notifications_sent"] += 1
            return True
        return False

    def send_security_approval_request(
        self,
        req_id: str,
        action: str,
        detail: str,
        channel_id: Optional[str] = None,
    ) -> bool:
        """Public hook called by security_approval_gate.request_approval() for remote Discord approval."""
        if not self.is_active:
            return False
        return self.automation.send_security_approval_card(
            req_id=req_id,
            action=action,
            detail=detail,
            channel_id=channel_id,
        )

    def assign_role(self, guild_id: str, user_id: str, role_id: str) -> bool:
        """Assigns a role to a guild member via Discord REST API v10."""
        res = self._rest_request("PUT", f"/guilds/{guild_id}/members/{user_id}/roles/{role_id}")
        return res is not None

    def remove_role(self, guild_id: str, user_id: str, role_id: str) -> bool:
        """Removes a role from a guild member via Discord REST API v10."""
        res = self._rest_request("DELETE", f"/guilds/{guild_id}/members/{user_id}/roles/{role_id}")
        return res is not None

    def list_guild_roles(self, guild_id: str) -> List[Dict[str, Any]]:
        """Lists all roles in a guild via Discord REST API v10."""
        res = self._rest_request("GET", f"/guilds/{guild_id}/roles")
        return res if isinstance(res, list) else []

    def sync_guild_slash_commands(
        self,
        guild_id: str,
        commands: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        """Bulk-registers Slash Commands on a specific guild (instant availability)."""
        app_id = self._application_id or self._bot_user_id
        if not app_id or not guild_id:
            return False
        if commands is not None:
            cmds = commands
        elif self._bot_mode in ("private_only", "jarvis_core"):
            cmds = [c for c in SLASH_COMMAND_DEFINITIONS if c["name"] not in FRIEND_PUBLIC_COMMANDS]
        else:
            cmds = SLASH_COMMAND_DEFINITIONS
        res = self._rest_request("PUT", f"/applications/{app_id}/guilds/{guild_id}/commands", payload=cmds)  # type: ignore[arg-type]
        if res is not None:
            logger.info(f"[DISCORD] Synced {len(cmds)} Slash Commands to guild {guild_id}.")
            return True
        return False

    def respond_interaction(
        self,
        interaction_id: str,
        interaction_token: str,
        response_type: int = 4,
        content: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
        ephemeral: bool = False,
    ) -> bool:
        data: Dict[str, Any] = {}
        if content is not None:
            data["content"] = format_reply_for_discord(content)[:1950] if content else ""
        if embed is not None:
            data["embeds"] = [embed]
        if components is not None:
            data["components"] = components
        if ephemeral:
            data["flags"] = 64
        payload: Dict[str, Any] = {"type": response_type}
        if data or response_type in (4, 7):
            payload["data"] = data
        res = self._rest_request("POST", f"/interactions/{interaction_id}/{interaction_token}/callback", payload=payload)
        return res is not None

    def clear_channel_messages(
        self,
        channel_id: str,
        limit: int = 100,
        keep_welcome_embeds: bool = True,
    ) -> int:
        """
        Deletes recent chat messages in a channel while preserving pinned messages
        and bot Welcome/Command Center Embed cards.
        Uses Discord bulk-delete for messages < 14 days old and single-delete fallback otherwise.
        """
        fetch_limit = max(1, min(int(limit), 100))
        msgs = self._rest_request("GET", f"/channels/{channel_id}/messages?limit={fetch_limit}")
        if not isinstance(msgs, list):
            return 0

        now_sec = time.time()
        fourteen_days_sec = 14 * 86400 - 60
        recent_ids: List[str] = []
        older_ids: List[str] = []

        for m in msgs:
            mid = str(m.get("id") or "")
            if not mid:
                continue
            if m.get("pinned"):
                continue
            if keep_welcome_embeds:
                embeds = m.get("embeds") or []
                is_bot_msg = bool((m.get("author") or {}).get("bot"))
                if is_bot_msg and embeds:
                    continue

            # Determine age from Discord snowflake ID
            is_recent = True
            try:
                created_sec = ((int(mid) >> 22) + 1420070400000) / 1000.0
                if (now_sec - created_sec) >= fourteen_days_sec:
                    is_recent = False
            except (ValueError, TypeError):
                is_recent = True

            if is_recent:
                recent_ids.append(mid)
            else:
                older_ids.append(mid)

        deleted = 0
        if len(recent_ids) >= 2:
            res = self._rest_request(
                "POST",
                f"/channels/{channel_id}/messages/bulk-delete",
                payload={"messages": recent_ids[:100]},
            )
            if res is not None:
                deleted += len(recent_ids[:100])
        elif len(recent_ids) == 1:
            res = self._rest_request("DELETE", f"/channels/{channel_id}/messages/{recent_ids[0]}")
            if res is not None:
                deleted += 1

        for oid in older_ids:
            if self._stop_event.is_set():
                break
            res = self._rest_request("DELETE", f"/channels/{channel_id}/messages/{oid}")
            if res is not None:
                deleted += 1
            self._stop_event.wait(timeout=0.35)

        return deleted

    def _parse_clear_command(self, text: str) -> Optional[int]:
        """Returns message limit (1-100) if text is a !clear / ลบแชท command, else None."""
        cleaned = text.strip().lower()
        m = re.match(r"^(?:!clear|!ลบแชท|!ล้างแชท|ลบแชท|เคลียร์แชท|ล้างแชท)(?:\s+(\d+))?$", cleaned)
        if not m:
            return None
        if m.group(1):
            return max(1, min(int(m.group(1)), 100))
        return 100

    def _is_owner(self, user_id: str) -> bool:
        if not self._owner_ids:
            return True
        return str(user_id) in self._owner_ids

    def _is_public_hangout_channel(self, channel_id: str, guild_id: Optional[str]) -> bool:
        """Returns True only for public guild hangout channels (never DMs or private command/office channels)."""
        if guild_id is None:
            return False
        if self.automation.registry.is_private_channel(channel_id, guild_id=guild_id):
            return False
        role = self.automation.registry.get_channel_role(channel_id)
        return role in PUBLIC_HANGOUT_ROLES

    def _match_wake_prefix(self, content: str) -> Tuple[bool, str]:
        """
        Matches English and Thai wake-word prefixes at the start of a message:
        - !jarvis / jarvis / j.a.r.v.i.s (requires word boundary)
        - จาร์วิส / จราวิส / จาวิส / จารวิส / จาวิด (works standalone, with space, or attached to Thai text)
        Returns (matched, remaining_text).
        """
        if not content:
            return False, ""

        cmd_pat = rf"^{re.escape(self._command_prefix)}(?:[\s,:!?]+|$)"
        m = re.match(cmd_pat, content, flags=re.IGNORECASE)
        if m:
            return True, content[m.end():].strip()

        en_pat = r"^(?:jarvis|j\.?a\.?r\.?v\.?i\.?s\.?)(?:[\s,:!?]+|$)"
        m = re.match(en_pat, content, flags=re.IGNORECASE)
        if m:
            return True, content[m.end():].strip()

        th_pat = r"^(?:จาร์วิส|จราวิส|จาวิส|จารวิส|จาวิด)[\s,:!?]*"
        m = re.match(th_pat, content)
        if m:
            return True, content[m.end():].strip()

        return False, content

    # ==================== MULTIMODAL ATTACHMENTS & SCREENSHOT ====================

    def _extract_attachments(self, msg: Dict[str, Any]) -> Tuple[Optional[str], List[str], List[str]]:
        """
        Downloads and extracts Discord message attachments safely:
        - Images -> first image returned as raw base64 string (for Vision model)
        - Voice/Audio -> transcribed via modules.jarvis_stt_local.transcribe_audio
        - Documents/Code -> extracted text snippets appended to prompt context
        Returns: (image_b64, voice_transcripts, doc_snippets)
        """
        attachments = msg.get("attachments") or []
        if not attachments:
            return None, [], []

        image_b64: Optional[str] = None
        voice_transcripts: List[str] = []
        doc_snippets: List[str] = []

        for att in attachments[:3]:
            url = str(att.get("url") or "").strip()
            filename = str(att.get("filename") or "attachment").strip()
            ctype = str(att.get("content_type") or "").lower()
            size = int(att.get("size") or 0)
            ext = Path(filename).suffix.lower()

            if not url or size > MAX_INBOUND_ATTACHMENT_BYTES:
                continue

            is_image = ctype.startswith("image/") or ext in IMAGE_EXTS
            is_audio = ctype.startswith("audio/") or ext in AUDIO_EXTS
            is_doc = ext in DOC_EXTS
            is_text = ctype.startswith("text/") or ext in TEXT_CODE_EXTS
            if not (is_image or is_audio or is_doc or is_text):
                continue

            try:
                resp = requests.get(url, timeout=15.0)
                if resp.status_code != 200 or not resp.content:
                    continue
                raw = resp.content
                if len(raw) > MAX_INBOUND_ATTACHMENT_BYTES:
                    continue
            except Exception as exc:
                logger.warning(f"[DISCORD] Failed downloading attachment '{filename}': {exc}")
                continue

            with self._lock:
                self._metrics["attachments_processed"] += 1

            if is_image and image_b64 is None:
                image_b64 = base64.b64encode(raw).decode("ascii")
            elif is_audio:
                tmp_path = ""
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=ext or ".ogg") as tf:
                        tf.write(raw)
                        tmp_path = tf.name
                    from modules.jarvis_stt_local import transcribe_audio

                    transcript = (transcribe_audio(tmp_path) or "").strip()
                    if transcript:
                        voice_transcripts.append(transcript)
                except Exception as exc:
                    logger.warning(f"[DISCORD] Voice attachment STT failed ({filename}): {exc}")
                finally:
                    if tmp_path and os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
            elif is_doc:
                tmp_path = ""
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tf:
                        tf.write(raw)
                        tmp_path = tf.name
                    from modules import jarvis_doc_parser

                    extracted = ""
                    if ext == ".pdf":
                        extracted = jarvis_doc_parser.parse_pdf(tmp_path)
                    elif ext == ".docx":
                        extracted = jarvis_doc_parser.parse_docx(tmp_path)
                    elif ext == ".xlsx":
                        extracted = jarvis_doc_parser.parse_xlsx(tmp_path)
                    if extracted and extracted.strip():
                        doc_snippets.append(f"[ไฟล์แนบ: {filename}]\n{extracted.strip()[:6000]}")
                except Exception as exc:
                    logger.warning(f"[DISCORD] Document parse failed ({filename}): {exc}")
                finally:
                    if tmp_path and os.path.exists(tmp_path):
                        try:
                            os.remove(tmp_path)
                        except OSError:
                            pass
            elif is_text:
                decoded = raw.decode("utf-8", errors="replace").strip()
                if decoded:
                    doc_snippets.append(f"[ไฟล์แนบ: {filename}]\n```\n{decoded[:6000]}\n```")

        return image_b64, voice_transcripts, doc_snippets

    def _capture_and_send_screenshot(
        self,
        channel_id: str,
        guild_id: Optional[str],
        reply_to_message_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Captures PC screenshot and uploads to Discord ONLY in private/DM channels."""
        if not self.automation.registry.is_private_channel(channel_id, guild_id=guild_id):
            return False, "🛡️ ปฏิเสธการส่งภาพหน้าจอในห้องสาธารณะครับท่าน กรุณาใช้คำสั่งนี้ในโซนส่วนตัวหรือ DM เท่านั้น"

        try:
            from modules.jarvis_screen_context import get_active_window_title, get_screen_context_image_b64

            b64_img = get_screen_context_image_b64()
            if not b64_img:
                return False, "ไม่สามารถจับภาพหน้าจอได้ในขณะนี้ครับท่าน"
            img_bytes = base64.b64decode(b64_img)
            win_title = get_active_window_title()
            ts = time.strftime("%Y%m%d_%H%M%S")
            res = self.send_file(
                channel_id=channel_id,
                file_bytes=img_bytes,
                filename=f"jarvis_screen_{ts}.jpg",
                content=f"📸 ภาพหน้าจอปัจจุบันครับท่าน • Active Window: `{win_title}`",
                reply_to_message_id=reply_to_message_id,
            )
            return (True, "ส่งภาพหน้าจอเรียบร้อยครับท่าน") if res else (False, "อัปโหลดภาพหน้าจอไม่สำเร็จครับท่าน")
        except Exception as exc:
            logger.error(f"[DISCORD] Screenshot failed: {exc}", exc_info=True)
            return False, f"จับภาพหน้าจอขัดข้อง: {str(exc)[:150]}"

    def _record_channel_turn(self, channel_id: str, user_text: str, bot_reply: str) -> None:
        with self._lock:
            hist = self._channel_history.setdefault(channel_id, deque(maxlen=self._max_channel_history))
            hist.append({"user": user_text[:500], "assistant": bot_reply[:500]})

    def get_channel_history(self, channel_id: str) -> List[Dict[str, str]]:
        with self._lock:
            hist = self._channel_history.get(channel_id)
            return list(hist) if hist else []

    # ==================== MEMBER JOIN & AUTO-ROLE ====================

    def _process_member_join(self, event_data: Dict[str, Any]) -> None:
        """Automatically assigns DISCORD_AUTO_ROLE_ID to newly joined non-bot members."""
        if self._bot_mode in ("private_only", "jarvis_core"):
            return
        user = event_data.get("user") or {}
        if user.get("bot"):
            return

        guild_id = str(event_data.get("guild_id") or "")
        user_id = str(user.get("id") or "")
        username = str(user.get("global_name") or user.get("username") or "เพื่อนใหม่")

        if not guild_id or not user_id:
            return

        assigned = False
        if self._auto_role_id:
            assigned = self.assign_role(guild_id, user_id, self._auto_role_id)
            if assigned:
                with self._lock:
                    self._metrics["auto_roles_assigned"] += 1
                logger.info(f"[DISCORD] Auto-assigned role {self._auto_role_id} to new member '{username}' ({user_id}).")
            else:
                logger.warning(f"[DISCORD] Failed to auto-assign role {self._auto_role_id} to '{username}' ({user_id}).")

        welcome_chan = self._welcome_channel_id or self.automation.registry.get_channel_id("welcome")
        if welcome_chan:
            hangout_id = self.automation.registry.get_channel_id("hangout_general")
            games_id = self.automation.registry.get_channel_id("hangout_games")
            desc = (
                f"จดหมายนกฮูกส่งตรงถึงคุณ <@{user_id}> — ยินดีต้อนรับสู่ชานชาลา 9¾ × Stark Tower ของเซิร์ฟเวอร์ **`S̷A̷N̷I̷O̷R`** ครับ!"
            )
            if assigned:
                desc += f"\nระบบได้มอบยศ <@&{self._auto_role_id}> ให้เรียบร้อยแล้วครับ"

            warp_parts: List[str] = []
            if hangout_id:
                warp_parts.append(f"<#{hangout_id}>")
            if games_id:
                warp_parts.append(f"<#{games_id}>")
            if warp_parts:
                desc += f"\n\n⚡ แวะทักทายเพื่อนๆ ได้ที่ {' • '.join(warp_parts)}"
            desc += "\n🪄 ลองใช้ `/sort` สวมหมวกคัดสรรบ้านฮอกวอตส์ หรือ `/trivia` แข่งตอบคำถามชิงแต้มได้เลยครับ!"

            self.send_embed(
                channel_id=welcome_chan,
                title="🦉 จดหมายตอบรับเข้าสู่ชานชาลา 9¾ × Stark Tower",
                description=desc,
                color=0x818CF8,
            )

    # ==================== MESSAGE ROUTING ====================

    def should_respond_to_message(self, msg: Dict[str, Any]) -> tuple[bool, str]:
        """
        Determines whether J.A.R.V.I.S. should respond to an incoming MESSAGE_CREATE payload,
        and returns (should_respond, cleaned_user_text).
        """
        author = msg.get("author") or {}
        if author.get("bot"):
            return False, ""

        author_id = str(author.get("id", ""))
        if self._bot_user_id and author_id == self._bot_user_id:
            return False, ""

        content = (msg.get("content") or "").strip()
        attachments = msg.get("attachments") or []
        guild_id = msg.get("guild_id")
        is_dm = guild_id is None
        channel_id = str(msg.get("channel_id", ""))
        channel_role = self.automation.registry.get_channel_role(channel_id)

        # Tier 2 (Friends / Non-owners): strictly limited to explicit @mention / prefix in public hangout channels
        if not self._is_owner(author_id):
            if self._bot_mode == "private_only":
                return False, ""
            if not content or not self._is_public_hangout_channel(channel_id, guild_id):
                return False, ""

            mention_hit = False
            if self._bot_user_id:
                mention_pat = rf"<@!?{re.escape(self._bot_user_id)}>"
                if re.search(mention_pat, content):
                    mention_hit = True
                    content = re.sub(mention_pat, "", content).strip()

            prefix_hit, content = self._match_wake_prefix(content)

            if not (mention_hit or prefix_hit):
                return False, ""
            return True, content

        # Tier 1 (Owner): full private/DM/channel access
        in_allowed_channel = (channel_id in self._allowed_channels) or (
            channel_role in ("command_center", "ideas_grill", "sandbox_lab")
        )

        if not content:
            if attachments and (is_dm or in_allowed_channel):
                return True, ""
            return False, ""

        mention_hit = False
        if self._bot_user_id:
            mention_pat = rf"<@!?{re.escape(self._bot_user_id)}>"
            if re.search(mention_pat, content):
                mention_hit = True
                content = re.sub(mention_pat, "", content).strip()

        prefix_hit, content = self._match_wake_prefix(content)
        lower = content.lower()

        is_builtin_cmd = (
            self._parse_clear_command(content) is not None
            or lower in ("!status", "!brief", "!screenshot", "!devlog")
            or lower.startswith(("!devlog ", "!run ", "!py ", "!sandbox "))
        )

        if not (is_dm or in_allowed_channel or mention_hit or prefix_hit or is_builtin_cmd):
            return False, ""

        if not content:
            return True, "สวัสดีครับ มีอะไรให้ช่วยไหม"

        return True, content

    def _process_incoming_message(self, msg: Dict[str, Any]) -> None:
        """Runs inside ThreadPoolExecutor so LLM latency never blocks Gateway heartbeats."""
        should_reply, clean_text = self.should_respond_to_message(msg)
        if not should_reply:
            return

        channel_id = str(msg.get("channel_id", ""))
        guild_id = msg.get("guild_id")
        message_id = str(msg.get("id", ""))
        author = msg.get("author") or {}
        author_id = str(author.get("id", ""))
        author_name = str(author.get("global_name") or author.get("username") or "เพื่อน")
        channel_role = self.automation.registry.get_channel_role(channel_id)

        with self._lock:
            self._metrics["messages_received"] += 1

        # HARD SECURITY ISOLATION: Non-owners NEVER reach owner commands, attachments, or _chat_handler!
        if not self._is_owner(author_id):
            if not self._is_public_hangout_channel(channel_id, guild_id):
                return
            try:
                self.trigger_typing(channel_id)
                reply_text, _ = self.friends.generate_friend_reply(
                    channel_id=channel_id,
                    user_id=author_id,
                    username=author_name,
                    user_text=clean_text,
                )
                self.send_message(channel_id, reply_text, reply_to_message_id=message_id)
                with self._lock:
                    self._metrics["messages_replied"] += 1
            except Exception as exc:
                logger.error(f"[DISCORD-FRIENDS] Safe chat failed: {exc}", exc_info=True)
                with self._lock:
                    self._metrics["errors"] += 1
            return

        meta: Dict[str, Any] = {
            "channel": "discord",
            "channel_id": channel_id,
            "channel_role": channel_role,
            "guild_id": guild_id,
            "message_id": message_id,
            "author_id": author_id,
            "author_name": str(author.get("username", "User")),
            "image_b64": None,
            "channel_history": self.get_channel_history(channel_id),
        }

        lower_text = clean_text.strip().lower()

        # 1. Built-in !clear command (intercepted before LLM)
        clear_limit = self._parse_clear_command(clean_text)
        if clear_limit is not None:
            try:
                deleted = self.clear_channel_messages(
                    channel_id=channel_id,
                    limit=clear_limit,
                    keep_welcome_embeds=True,
                )
                toast = self.send_message(
                    channel_id,
                    f"🧹 เคลียร์แชทเรียบร้อยแล้วครับเจ้านาย (ลบไป {deleted} ข้อความ • เก็บป้าย Welcome Embed ไว้ให้แล้ว)",
                )
                with self._lock:
                    self._metrics["messages_replied"] += 1
                if toast and toast.get("id") and self._clear_toast_delay > 0:
                    self._stop_event.wait(timeout=self._clear_toast_delay)
                    self._rest_request("DELETE", f"/channels/{channel_id}/messages/{toast['id']}")
            except Exception as exc:
                logger.error(f"[DISCORD] !clear failed in channel {channel_id}: {exc}", exc_info=True)
                with self._lock:
                    self._metrics["errors"] += 1
            return

        # 2. Built-in !status (Live Telemetry + Buttons)
        if lower_text == "!status":
            embed = self.automation.build_telemetry_embed()
            self.send_components_message(
                channel_id=channel_id,
                embed=embed,
                components=build_status_components(),
                reply_to_message_id=message_id,
            )
            with self._lock:
                self._metrics["messages_replied"] += 1
            return

        # 3. Built-in !brief (Immediate Daily Brief)
        if lower_text == "!brief":
            embed = self.automation.build_daily_brief_embed()
            self.send_message(channel_id, "", reply_to_message_id=message_id, embed=embed)
            with self._lock:
                self._metrics["messages_replied"] += 1
            return

        # 4. Built-in !devlog [N]
        if lower_text == "!devlog" or lower_text.startswith("!devlog "):
            parts = clean_text.split()
            limit = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 5
            embed = build_dev_log_embed(limit=limit)
            self.send_message(channel_id, "", reply_to_message_id=message_id, embed=embed)
            with self._lock:
                self._metrics["messages_replied"] += 1
            return

        # 5. Built-in !screenshot (Private / DM only)
        if lower_text == "!screenshot":
            ok, note = self._capture_and_send_screenshot(channel_id, guild_id, reply_to_message_id=message_id)
            if not ok:
                self.send_message(channel_id, note, reply_to_message_id=message_id)
            with self._lock:
                self._metrics["messages_replied"] += 1
            return

        # 6. Isolated Python Sandbox (!run / !py / fenced code in sandbox-lab)
        sandbox_code = extract_python_code(clean_text)
        if sandbox_code and (
            channel_role == "sandbox_lab"
            or lower_text.startswith(("!run ", "!py ", "!sandbox "))
        ):
            res = run_isolated_python_sandbox(sandbox_code, timeout_sec=5.0)
            embed = _format_sandbox_result_embed(sandbox_code, res)
            self.send_message(channel_id, "", reply_to_message_id=message_id, embed=embed)
            with self._lock:
                self._metrics["messages_replied"] += 1
            return

        # 7. Extract Multimodal Attachments (Image -> Vision, Audio -> STT, Doc -> Context)
        image_b64, voice_transcripts, doc_snippets = self._extract_attachments(msg)
        if image_b64:
            meta["image_b64"] = image_b64

        effective_text = clean_text
        if voice_transcripts:
            voice_block = "\n".join(voice_transcripts)
            effective_text = f"{effective_text}\n[ข้อความเสียงที่ถอดความ]: {voice_block}".strip()
        if doc_snippets:
            doc_block = "\n\n".join(doc_snippets)
            effective_text = f"{effective_text}\n\n{doc_block}".strip()
        if not effective_text and image_b64:
            effective_text = "ช่วยวิเคราะห์ภาพที่ส่งมานี้ให้หน่อยครับ"

        # 8. Ideas-Grill Channel-Aware Auto-Thread + Critic Prompt
        target_reply_channel = channel_id
        reply_ref_id: Optional[str] = message_id
        if channel_role == "ideas_grill" and effective_text:
            effective_text = format_ideas_grill_prompt(effective_text)
            thread = self.create_thread(
                channel_id=channel_id,
                name=derive_idea_thread_name(clean_text or "New Idea"),
                message_id=message_id,
            )
            if thread and thread.get("id"):
                target_reply_channel = str(thread["id"])
                reply_ref_id = None

        try:
            self.trigger_typing(target_reply_channel)
            if self._chat_handler:
                reply_text = self._chat_handler(effective_text, meta)
            else:
                reply_text = f"รับทราบข้อความจากคุณ {meta['author_name']} ครับท่าน: {effective_text}"

            self.send_message(target_reply_channel, reply_text, reply_to_message_id=reply_ref_id)
            self._record_channel_turn(target_reply_channel, clean_text or effective_text, reply_text)
            with self._lock:
                self._metrics["messages_replied"] += 1
        except Exception as exc:
            logger.error(f"[DISCORD] Failed handling message {message_id}: {exc}", exc_info=True)
            with self._lock:
                self._metrics["errors"] += 1
            self.send_message(
                target_reply_channel,
                f"ขออภัยครับท่าน ระบบประมวลผลขัดข้องชั่วคราว: {str(exc)[:180]}",
                reply_to_message_id=reply_ref_id,
            )

    # ==================== INTERACTIONS (SLASH COMMANDS & BUTTONS) ====================

    def _execute_pc_power_action(self, action: str) -> Tuple[bool, str]:
        """Executes confirmed local Windows lock or sleep safely."""
        if os.name != "nt":
            return False, "คำสั่งนี้รองรับเฉพาะ Windows ครับท่าน"
        try:
            if action == "lock":
                ctypes.windll.user32.LockWorkStation()  # type: ignore[attr-defined]
                return True, "🔒 ล็อกหน้าจอ Windows เรียบร้อยแล้วครับท่าน"
            if action == "sleep":
                subprocess.Popen(
                    ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return True, "💤 สั่งพักเครื่อง (Sleep) เรียบร้อยแล้วครับท่าน"
            return False, f"ไม่รองรับคำสั่ง PC: {action}"
        except Exception as exc:
            return False, f"ไม่สามารถดำเนินการ `{action}` ได้: {exc}"

    def _process_interaction(self, interaction: Dict[str, Any]) -> None:
        """Handles Discord Slash Commands (type=2) and Interactive Buttons (type=3)."""
        int_id = str(interaction.get("id") or "")
        int_token = str(interaction.get("token") or "")
        int_type = int(interaction.get("type") or 0)
        channel_id = str(interaction.get("channel_id") or "")
        guild_id = interaction.get("guild_id")

        member = interaction.get("member") or {}
        user = member.get("user") or interaction.get("user") or {}
        user_id = str(user.get("id") or "")

        if not int_id or not int_token:
            return

        data = interaction.get("data") or {}
        is_owner = self._is_owner(user_id)

        # ---- Public / Friend-Accessible Event Interactions (delegated to Cloud F.R.I.D.A.Y. in private_only / jarvis_core modes) ----
        if int_type == 2 and self._bot_mode == "all":
            cmd_name = str(data.get("name") or "").lower()
            if cmd_name in FRIEND_PUBLIC_COMMANDS:
                if not is_owner and (
                    guild_id is None
                    or self.automation.registry.is_private_channel(channel_id, guild_id=guild_id)
                ):
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        content="🛡️ คำสั่งนี้ใช้งานได้เฉพาะในโซนสาธารณะของเซิร์ฟเวอร์ครับ",
                        ephemeral=True,
                    )
                    return

                with self._lock:
                    self._metrics["interactions_handled"] += 1
                options = {opt.get("name"): opt.get("value") for opt in (data.get("options") or [])}

                if cmd_name == "party":
                    embed, components = self.friends.create_party(
                        game=str(options.get("game") or "เล่นเกม"),
                        host_id=user_id,
                        time_str=str(options.get("time") or "คืนนี้"),
                        note=str(options.get("note") or ""),
                    )
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed=embed,
                        components=components,
                    )
                    return

                if cmd_name == "pick":
                    embed = self.friends.run_pick(
                        items_raw=str(options.get("items") or ""),
                        mode=str(options.get("mode") or "one"),
                    )
                    self.respond_interaction(int_id, int_token, response_type=4, embed=embed)
                    return

                if cmd_name == "poll":
                    embed, components, err_msg = self.friends.create_poll(
                        question=str(options.get("question") or "โหวตด่วน"),
                        options_raw=str(options.get("options") or ""),
                        author_id=user_id,
                    )
                    if err_msg or embed is None:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=4,
                            content=err_msg or "ไม่สามารถสร้างโพลได้ครับ",
                            ephemeral=True,
                        )
                        return
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed=embed,
                        components=components,
                    )
                    return

                if cmd_name == "sort":
                    embed, components = build_sorting_hat_prompt()
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed=embed,
                        components=components,
                    )
                    return

                if cmd_name == "trivia":
                    cat = str(options.get("category") or "all")
                    embed, components = self.friends.create_trivia(category=cat)
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed=embed,
                        components=components,
                    )
                    return

                if cmd_name == "leaderboard":
                    embed = self.friends.build_leaderboard_embed()
                    self.respond_interaction(int_id, int_token, response_type=4, embed=embed)
                    return

        if int_type == 3 and self._bot_mode == "all":
            custom_id = str(data.get("custom_id") or "")
            username = str(user.get("global_name") or user.get("username") or "เพื่อน")
            if custom_id.startswith("jarvis:party:"):
                parts = custom_id.split(":", 3)
                if len(parts) == 4:
                    with self._lock:
                        self._metrics["interactions_handled"] += 1
                    res = self.friends.handle_party_rsvp(party_id=parts[2], user_id=user_id, bucket=parts[3])
                    if res is None:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=4,
                            content="⏳ การ์ดนัดตี้นี้หมดอายุแล้วครับ ลองสร้างใหม่ด้วย `/party` นะครับ",
                            ephemeral=True,
                        )
                        return
                    embed, components = res
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=7,
                        embed=embed,
                        components=components,
                    )
                    return

            if custom_id.startswith("jarvis:poll:"):
                parts = custom_id.split(":", 3)
                if len(parts) == 4 and parts[3].isdigit():
                    with self._lock:
                        self._metrics["interactions_handled"] += 1
                    res = self.friends.handle_poll_vote(
                        poll_id=parts[2],
                        user_id=user_id,
                        option_idx=int(parts[3]),
                    )
                    if res is None:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=4,
                            content="⏳ โพลนี้หมดอายุแล้วครับ ลองสร้างใหม่ด้วย `/poll` นะครับ",
                            ephemeral=True,
                        )
                        return
                    embed, components = res
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=7,
                        embed=embed,
                        components=components,
                    )
                    return

            if custom_id.startswith("jarvis:sort:"):
                choice = custom_id.split(":", 2)[2]
                with self._lock:
                    self._metrics["interactions_handled"] += 1
                embed = self.friends.sort_user_into_house(
                    guild_id=str(guild_id) if guild_id else None,
                    user_id=user_id,
                    choice=choice,
                )
                self.respond_interaction(int_id, int_token, response_type=4, embed=embed)
                return

            if custom_id.startswith("jarvis:trivia:"):
                parts = custom_id.split(":", 3)
                if len(parts) == 4 and parts[3].isdigit():
                    with self._lock:
                        self._metrics["interactions_handled"] += 1
                    res = self.friends.handle_trivia_answer(
                        trivia_id=parts[2],
                        user_id=user_id,
                        username=username,
                        choice_idx=int(parts[3]),
                    )
                    if res["status"] == "correct":
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=7,
                            embed=res["embed"],
                            components=res["components"],
                        )
                    else:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=4,
                            content=res.get("message", "ลองใหม่อีกครั้งนะครับ"),
                            ephemeral=True,
                        )
                    return

            if custom_id.startswith("jarvis:trivia_next:"):
                cat = custom_id.split(":", 2)[2]
                with self._lock:
                    self._metrics["interactions_handled"] += 1
                embed, components = self.friends.create_trivia(category=cat)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=embed,
                    components=components,
                )
                return

            if custom_id == "jarvis:leaderboard":
                with self._lock:
                    self._metrics["interactions_handled"] += 1
                embed = self.friends.build_leaderboard_embed()
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=embed,
                    ephemeral=True,
                )
                return

        # ---- Tier 1 Owner-Only Gate (ALL system, PC, clear, sandbox, approval controls) ----
        if not is_owner:
            self.respond_interaction(
                int_id,
                int_token,
                response_type=4,
                content="🛡️ ขออภัยครับ คำสั่งควบคุม J.A.R.V.I.S. สงวนสิทธิ์เฉพาะเจ้าของระบบเท่านั้นครับ",
                ephemeral=True,
            )
            return

        with self._lock:
            self._metrics["interactions_handled"] += 1

        # Type 2: APPLICATION_COMMAND (Slash Command)
        if int_type == 2:
            cmd_name = str(data.get("name") or "").lower()
            options = {opt.get("name"): opt.get("value") for opt in (data.get("options") or [])}

            if cmd_name == "status":
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=self.automation.build_telemetry_embed(),
                    components=build_status_components(),
                )
                return

            if cmd_name == "brief":
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=self.automation.build_daily_brief_embed(),
                )
                return

            if cmd_name == "clear":
                limit = int(options.get("amount") or 100)
                deleted = self.clear_channel_messages(channel_id=channel_id, limit=limit, keep_welcome_embeds=True)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    content=f"🧹 เคลียร์แชทเรียบร้อยแล้วครับเจ้านาย (ลบไป {deleted} ข้อความ • เก็บป้าย Welcome Embed และข้อความปักหมุดไว้แล้ว)",
                    ephemeral=True,
                )
                return

            if cmd_name == "devlog":
                count = int(options.get("count") or 5)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=build_dev_log_embed(limit=count),
                )
                return

            if cmd_name == "announce":
                target_chan = self.automation.registry.get_channel_id("announce") or channel_id
                title = str(options.get("title") or "ประกาศจาก S̷A̷N̷I̷O̷R").strip()[:200]
                body = str(options.get("message") or "").strip()[:3500]
                ping_friends = bool(options.get("ping_friends", False))
                ping_text = f"<@&{self._auto_role_id}>" if (ping_friends and self._auto_role_id) else ""
                now_str = time.strftime("%d %b %Y • %H:%M")
                sent = self.send_message(
                    target_chan,
                    ping_text,
                    embed={
                        "title": f"🗞️ THE DAILY PROPHET — {title}",
                        "description": format_reply_for_discord(body),
                        "color": 0xF59E0B,
                        "footer": {"text": f"ประกาศโดย 👑 Founder • ผ่าน J.A.R.V.I.S. • {now_str}"},
                    },
                )
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    content=f"✅ ตีพิมพ์ประกาศลงห้อง <#{target_chan}> เรียบร้อยแล้วครับท่าน!" if sent else "❌ ส่งประกาศไม่สำเร็จครับท่าน",
                    ephemeral=True,
                )
                return

            if cmd_name == "sandbox":
                code = str(options.get("code") or "")
                res = run_isolated_python_sandbox(code, timeout_sec=5.0)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    embed=_format_sandbox_result_embed(code, res),
                )
                return

            if cmd_name == "pc":
                pc_action = str(options.get("action") or "status").lower()
                if pc_action == "status":
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed=self.automation.build_telemetry_embed(),
                        components=build_status_components(),
                    )
                    return
                if pc_action == "screenshot":
                    ok, note = self._capture_and_send_screenshot(channel_id, guild_id)
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        content=note,
                        ephemeral=True,
                    )
                    return
                if pc_action in ("lock", "sleep"):
                    if not self.automation.registry.is_private_channel(channel_id, guild_id=guild_id):
                        self.respond_interaction(
                            int_id,
                            int_token,
                            response_type=4,
                            content="🛡️ คำสั่งควบคุมเครื่องต้องใช้งานในโซนส่วนตัวหรือ DM เท่านั้นครับท่าน",
                            ephemeral=True,
                        )
                        return
                    self.respond_interaction(
                        int_id,
                        int_token,
                        response_type=4,
                        embed={
                            "title": f"⚠️ ยืนยันคำสั่ง PC: {pc_action.upper()}",
                            "description": f"ท่านต้องการดำเนินการ **`{pc_action}`** บนเครื่องคอมพิวเตอร์หลักใช่หรือไม่ครับ?",
                            "color": COLOR_AMBER,
                        },
                        components=build_pc_confirm_components(pc_action),
                        ephemeral=True,
                    )
                    return

        # Type 3: MESSAGE_COMPONENT (Interactive Button Click)
        if int_type == 3:
            custom_id = str(data.get("custom_id") or "")

            if custom_id == "jarvis:refresh_status":
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,  # UPDATE_MESSAGE in place
                    embed=self.automation.build_telemetry_embed(),
                    components=build_status_components(),
                )
                return

            if custom_id == "jarvis:clear_chat":
                deleted = self.clear_channel_messages(channel_id=channel_id, limit=100, keep_welcome_embeds=True)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=4,
                    content=f"🧹 เคลียร์แชทเรียบร้อย (ลบ {deleted} ข้อความ • รักษาป้าย Welcome Embed และหมุดไว้แล้วครับ)",
                    ephemeral=True,
                )
                return

            if custom_id == "jarvis:screenshot":
                _, note = self._capture_and_send_screenshot(channel_id, guild_id)
                self.respond_interaction(int_id, int_token, response_type=4, content=note, ephemeral=True)
                return

            if custom_id in ("jarvis:pc_confirm:lock", "jarvis:pc_confirm:sleep"):
                pc_action = custom_id.split(":")[-1]
                ok, note = self._execute_pc_power_action(pc_action)
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,
                    embed={
                        "title": "🖥️ ดำเนินการคำสั่ง PC แล้ว" if ok else "❌ ดำเนินการไม่สำเร็จ",
                        "description": note,
                        "color": COLOR_EMERALD if ok else COLOR_ROSE,
                    },
                    components=[],
                )
                return

            if custom_id == "jarvis:pc_cancel":
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,
                    embed={
                        "title": "❎ ยกเลิกคำสั่ง PC แล้ว",
                        "description": "ไม่มีการเปลี่ยนแปลงใดๆ กับเครื่องคอมพิวเตอร์ครับท่าน",
                        "color": COLOR_CYAN,
                    },
                    components=[],
                )
                return

            if custom_id.startswith(("jarvis:approve:", "jarvis:deny:")):
                parts = custom_id.split(":", 2)
                allowed = parts[1] == "approve"
                req_id = parts[2] if len(parts) > 2 else ""
                try:
                    from modules.security_approval_gate import resolve_approval

                    resolve_approval(allowed=allowed, request_id=req_id or None)
                except Exception as exc:
                    logger.error(f"[DISCORD] Failed resolving security approval '{req_id}': {exc}")

                status_title = "✅ อนุมัติคำสั่งแล้ว (Approved via Discord)" if allowed else "❌ ปฏิเสธคำสั่งแล้ว (Denied via Discord)"
                self.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,
                    embed={
                        "title": status_title,
                        "description": f"Request ID: `{req_id}` • ดำเนินการยืนยันโดย <@{user_id}> เรียบร้อยครับท่าน",
                        "color": COLOR_EMERALD if allowed else COLOR_ROSE,
                    },
                    components=[],
                )
                return

    # ==================== GATEWAY V10 LOOP (RESUME + PRESENCE) ====================

    def update_presence(
        self,
        activity_name: str,
        status: str = "online",
        activity_type: int = 3,
    ) -> bool:
        """Thread-safely pushes an OP 3 Gateway Presence update onto the active WebSocket."""
        with self._lock:
            ws = self._active_ws
            loop = self._async_loop
            connected = self._connected

        if not connected or ws is None or loop is None or not loop.is_running():
            return False

        payload = {
            "op": 3,
            "d": {
                "since": None,
                "activities": [{"name": str(activity_name)[:128], "type": int(activity_type)}],
                "status": status,
                "afk": False,
            },
        }
        try:
            asyncio.run_coroutine_threadsafe(ws.send(json.dumps(payload)), loop)
            return True
        except Exception as exc:
            logger.debug(f"[DISCORD] Presence send failed: {exc}")
            return False

    def _on_gateway_ready(self, guild_ids: List[str]) -> None:
        """Syncs ChannelRegistry and Slash Commands for connected guilds off the event loop."""
        for gid in guild_ids:
            if self._stop_event.is_set() or not gid:
                continue
            try:
                channels = self.list_guild_channels(gid)
                if channels:
                    mapped = self.automation.registry.sync_from_guild_channels(channels)
                    logger.info(f"[DISCORD] Auto-mapped channels for guild {gid}: {list(mapped.keys())}")
                roles = self.list_guild_roles(gid)
                if roles:
                    house_map = self.friends.sync_house_roles(roles)
                    if house_map:
                        logger.info(f"[DISCORD] Synced Hogwarts House roles for guild {gid}: {list(house_map.keys())}")
                if self._enable_slash_sync:
                    self.sync_guild_slash_commands(gid)
            except Exception as exc:
                logger.warning(f"[DISCORD] Guild post-READY setup warning ({gid}): {exc}")

    def _gateway_thread_main(self) -> None:
        """Dedicated background daemon thread hosting the asyncio Gateway loop."""
        logger.info("[DISCORD] Starting Gateway v10 background thread...")
        loop = asyncio.new_event_loop()
        self._async_loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._gateway_reconnect_loop())
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error(f"[DISCORD] Unhandled Gateway loop error: {exc}", exc_info=True)
        finally:
            try:
                loop.close()
            except Exception:
                pass
            self._async_loop = None
            logger.info("[DISCORD] Gateway thread terminated cleanly.")

    async def _gateway_reconnect_loop(self) -> None:
        backoff = 2.0
        use_full_intents = True

        while self.is_active and not self._stop_event.is_set():
            try:
                await self._run_gateway_session(use_full_intents=use_full_intents)
                backoff = 2.0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                # Detect Discord Close Code 4014 (Disallowed Intents) -> downgrade cleanly
                close_code = getattr(exc, "code", None)
                if close_code == 4014 and use_full_intents:
                    logger.warning(
                        "[DISCORD] Privileged MESSAGE_CONTENT intent is not enabled in Discord Developer Portal "
                        "(close 4014). Falling back to basic intents (DMs & @mentions)."
                    )
                    use_full_intents = False
                    with self._lock:
                        self._intents_mode = "basic_fallback"
                        self._session_id = None
                        self._last_seq = None
                    backoff = 2.0
                else:
                    logger.error(f"[DISCORD] Gateway session error: {exc}")
                    with self._lock:
                        self._metrics["errors"] += 1
                        self._metrics["reconnects"] += 1

            with self._lock:
                self._connected = False
                self._active_ws = None

            if self._stop_event.is_set() or not self.is_active:
                break

            logger.info(f"[DISCORD] Reconnecting Gateway in {backoff:.1f}s...")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2.0, 30.0)

    async def _run_gateway_session(self, use_full_intents: bool = True) -> None:
        intents = INTENTS_FULL if use_full_intents else INTENTS_BASIC
        heartbeat_task: Optional[asyncio.Task] = None

        with self._lock:
            can_resume = bool(self._session_id and self._last_seq is not None)
            gateway_url = (
                f"{self._resume_gateway_url.rstrip('/')}/?v=10&encoding=json"
                if can_resume and self._resume_gateway_url
                else DISCORD_GATEWAY_URL
            )

        async with websockets.connect(gateway_url, max_size=None) as ws:  # type: ignore
            with self._lock:
                self._active_ws = ws

            # 1. Receive Hello (OP 10)
            hello_raw = await ws.recv()
            hello = json.loads(hello_raw)
            interval_sec = float(hello["d"]["heartbeat_interval"]) / 1000.0

            async def _heartbeat_loop():
                while not self._stop_event.is_set():
                    await asyncio.sleep(interval_sec)
                    await ws.send(json.dumps({"op": 1, "d": self._last_seq}))
                    with self._lock:
                        self._metrics["last_heartbeat_ts"] = time.time()

            heartbeat_task = asyncio.create_task(_heartbeat_loop())

            # 2. Send RESUME (OP 6) if possible, else IDENTIFY (OP 2)
            if can_resume:
                resume_payload = {
                    "op": 6,
                    "d": {
                        "token": self._token,
                        "session_id": self._session_id,
                        "seq": self._last_seq,
                    },
                }
                await ws.send(json.dumps(resume_payload))
                with self._lock:
                    self._metrics["resumes"] += 1
                logger.info("[DISCORD] Sent Gateway OP 6 RESUME.")
            else:
                identify_payload = {
                    "op": 2,
                    "d": {
                        "token": self._token,
                        "intents": intents,
                        "properties": {
                            "os": "windows",
                            "browser": "jarvis_mainframe",
                            "device": "jarvis_mainframe",
                        },
                        "presence": {
                            "status": "online",
                            "activities": [{"name": "J.A.R.V.I.S. Mainframe", "type": 3}],
                            "afk": False,
                        },
                    },
                }
                await ws.send(json.dumps(identify_payload))

            try:
                async for raw_msg in ws:
                    if self._stop_event.is_set():
                        break
                    data = json.loads(raw_msg)
                    op = data.get("op")
                    if data.get("s") is not None:
                        self._last_seq = data["s"]

                    if op == 0:  # Dispatch
                        event_type = data.get("t")
                        event_data = data.get("d") or {}

                        if event_type == "READY":
                            user = event_data.get("user") or {}
                            app_info = event_data.get("application") or {}
                            guilds = event_data.get("guilds") or []
                            guild_ids = [str(g.get("id")) for g in guilds if g.get("id")]
                            with self._lock:
                                self._connected = True
                                self._bot_user_id = str(user.get("id", self._bot_user_id or ""))
                                self._application_id = str(app_info.get("id") or self._bot_user_id or "")
                                self._bot_username = str(user.get("username", self._bot_username or "J.A.R.V.I.S."))
                                self._session_id = str(event_data.get("session_id") or "") or None
                                self._resume_gateway_url = str(event_data.get("resume_gateway_url") or "") or None
                            logger.info(
                                f"[DISCORD] ✅ Gateway READY — Online as '{self._bot_username}' "
                                f"(guilds={len(guild_ids)}, mode={self._intents_mode})"
                            )
                            if guild_ids:
                                self._executor.submit(self._on_gateway_ready, guild_ids)
                        elif event_type == "RESUMED":
                            with self._lock:
                                self._connected = True
                            logger.info("[DISCORD] ✅ Gateway session RESUMED seamlessly.")
                        elif event_type == "MESSAGE_CREATE":
                            self._executor.submit(self._process_incoming_message, event_data)
                        elif event_type == "GUILD_MEMBER_ADD":
                            self._executor.submit(self._process_member_join, event_data)
                        elif event_type == "INTERACTION_CREATE":
                            self._executor.submit(self._process_interaction, event_data)

                    elif op == 1:  # Immediate heartbeat request
                        await ws.send(json.dumps({"op": 1, "d": self._last_seq}))
                    elif op == 7:  # Reconnect requested by Discord (keep session_id for RESUME!)
                        logger.info("[DISCORD] Gateway requested reconnect (OP 7); will attempt RESUME.")
                        break
                    elif op == 9:  # Invalid session
                        resumable = bool(data.get("d", False))
                        if not resumable:
                            with self._lock:
                                self._session_id = None
                                self._resume_gateway_url = None
                                self._last_seq = None
                        logger.warning(f"[DISCORD] Invalid Gateway session (OP 9, resumable={resumable}); re-connecting.")
                        await asyncio.sleep(2.0)
                        break
            finally:
                if heartbeat_task:
                    heartbeat_task.cancel()
                with self._lock:
                    self._active_ws = None


# Module-level singleton helper for easy registration
_discord_adapter_instance: Optional[JarvisDiscordAdapter] = None


def get_discord_adapter() -> Optional[JarvisDiscordAdapter]:
    return _discord_adapter_instance


def start_discord_adapter(
    chat_handler: Optional[Callable[[str, Dict[str, Any]], str]] = None,
    core_ref: Optional[Any] = None,
    config: Optional[Dict[str, Any]] = None,
) -> Optional[JarvisDiscordAdapter]:
    """Creates, initializes, and registers the singleton JarvisDiscordAdapter."""
    global _discord_adapter_instance
    if _discord_adapter_instance and _discord_adapter_instance.is_active:
        return _discord_adapter_instance

    adapter = JarvisDiscordAdapter(core_ref=core_ref, chat_handler=chat_handler)
    if adapter.initialize(config=config):
        _discord_adapter_instance = adapter
        try:
            from jarvis_core.event_bus import get_service_registry as _get_disc_svc_reg

            _get_disc_svc_reg().register("discord_adapter", adapter)
            _get_disc_svc_reg().register("get_discord_adapter", get_discord_adapter)
        except Exception:
            pass
        return adapter
    return None


try:
    from jarvis_core.event_bus import get_service_registry as _get_disc_svc_reg_init

    _get_disc_svc_reg_init().register("get_discord_adapter", get_discord_adapter)
except Exception:
    pass
