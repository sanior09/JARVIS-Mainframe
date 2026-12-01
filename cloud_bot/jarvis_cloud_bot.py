"""
J.A.R.V.I.S. Cloud All-in-One — Standalone 24/7 Discord Bot for Oracle Cloud / Linux / Docker
=============================================================================================
Ultra-lightweight (~50 MB RAM, requires only `websockets` + `requests`).
Runs ALL J.A.R.V.I.S. Discord roles 24/7 with strict Two-Tier Access Control:
  - Tier 1 (👑 Founder — Private Zone & DMs):
      • Full J.A.R.V.I.S. persona ("ท่าน"/"เจ้านาย"), Ideas Auto-Thread Critic (🔮│pensieve-grill),
        AST-guarded Python Sandbox (⚗️│room-of-sandbox & /sandbox),
        /status (Live Cloud Telemetry + buttons), /brief, /announce (Daily Prophet), /clear & !clear
  - Tier 2 (🛡️ Friends — Public Platform 9¾ & Common Room):
      • Auto-Role (🛡️ เพื่อนซี้) + Themed Hogwarts × Stark Welcome Card
      • Friend Safe-Chat ("จราวิส"/"jarvis"/@mention, calls friends "คุณ", cooldown + daily cap)
      • /party, /pick, /poll, /sort (Hogwarts Sorting Hat + 4 House roles), /trivia (24 Qs), /leaderboard
"""

from __future__ import annotations

import ast
import asyncio
import base64
from collections import deque
import datetime
import html as html_lib
import ipaddress
import json
import logging
import math
import operator
import os
from pathlib import Path
import random
import re
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Deque, Dict, List, Optional, Set, Tuple

import requests

try:
    import websockets
except ImportError:
    websockets = None  # type: ignore

try:
    from jarvis_cloud_voice import JarvisCloudVoiceManager
except ImportError:
    try:
        from cloud_bot.jarvis_cloud_voice import JarvisCloudVoiceManager
    except ImportError:
        JarvisCloudVoiceManager = None  # type: ignore

try:
    from jarvis_phonetics import dedupe_thai_polite_endings, sanitize_friend_reply
except ImportError:
    try:
        from cloud_bot.jarvis_phonetics import dedupe_thai_polite_endings, sanitize_friend_reply
    except ImportError:
        def dedupe_thai_polite_endings(text: str) -> str:  # type: ignore
            return text
        def sanitize_friend_reply(text: str) -> str:  # type: ignore
            return text

def _load_games_addon():
    try:
        from jarvis_cloud_games import (
            JarvisCloudGamesManager,
            generate_ai_trivia_question,
            KAHOOT_DURATION_SEC,
            parse_duration_str,
        )
        return JarvisCloudGamesManager, generate_ai_trivia_question, KAHOOT_DURATION_SEC, parse_duration_str
    except Exception:
        pass
    try:
        from cloud_bot.jarvis_cloud_games import (
            JarvisCloudGamesManager,
            generate_ai_trivia_question,
            KAHOOT_DURATION_SEC,
            parse_duration_str,
        )
        return JarvisCloudGamesManager, generate_ai_trivia_question, KAHOOT_DURATION_SEC, parse_duration_str
    except Exception:
        pass
    try:
        import importlib.util as _ilu
        gp = Path(__file__).resolve().parent / "jarvis_cloud_games.py"
        if gp.is_file():
            spec = _ilu.spec_from_file_location("jarvis_cloud_games", str(gp))
            if spec and spec.loader:
                mod = _ilu.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod.JarvisCloudGamesManager, mod.generate_ai_trivia_question, mod.KAHOOT_DURATION_SEC, mod.parse_duration_str
    except Exception:
        pass
    return None, (lambda *_a, **_kw: None), 15.0, (lambda _s: None)

JarvisCloudGamesManager, generate_ai_trivia_question, KAHOOT_DURATION_SEC, parse_duration_str = _load_games_addon()


def _load_stark_addon() -> Tuple[Any, Dict[str, Dict[str, str]], Any, Any, Any]:
    try:
        from .jarvis_cloud_stark import (
            JarvisStarkTechManager,
            TRANSLATE_LANG_CONFIG,
            build_voice_recap_embed,
            collect_pc_telemetry_embed,
            capture_pc_screenshot_png,
        )
        return JarvisStarkTechManager, TRANSLATE_LANG_CONFIG, build_voice_recap_embed, collect_pc_telemetry_embed, capture_pc_screenshot_png
    except Exception:
        pass
    try:
        import jarvis_cloud_stark  # type: ignore
        return (
            jarvis_cloud_stark.JarvisStarkTechManager,
            jarvis_cloud_stark.TRANSLATE_LANG_CONFIG,
            jarvis_cloud_stark.build_voice_recap_embed,
            jarvis_cloud_stark.collect_pc_telemetry_embed,
            jarvis_cloud_stark.capture_pc_screenshot_png,
        )
    except Exception:
        pass
    try:
        import importlib.util as _ilu
        sp = Path(__file__).resolve().parent / "jarvis_cloud_stark.py"
        if sp.is_file():
            spec = _ilu.spec_from_file_location("jarvis_cloud_stark", str(sp))
            if spec and spec.loader:
                mod = _ilu.module_from_spec(spec)
                sys.modules["jarvis_cloud_stark"] = mod
                spec.loader.exec_module(mod)
                return (
                    mod.JarvisStarkTechManager,
                    mod.TRANSLATE_LANG_CONFIG,
                    mod.build_voice_recap_embed,
                    mod.collect_pc_telemetry_embed,
                    mod.capture_pc_screenshot_png,
                )
    except Exception:
        pass
    return None, {}, None, None, None


(
    JarvisStarkTechManager,
    TRANSLATE_LANG_CONFIG,
    build_voice_recap_embed,
    collect_pc_telemetry_embed,
    capture_pc_screenshot_png,
) = _load_stark_addon()

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_ENV_FILE = BASE_DIR / ".env"
DEFAULT_DATA_FILE = BASE_DIR / "data" / "jarvis_cloud_state.json"
DEFAULT_LOG_FILE = BASE_DIR / "data" / "jarvis_cloud_bot.log"
DEFAULT_CHAT_LOGS_DIR = BASE_DIR / "chat_logs"

_log_handlers: List[logging.Handler] = []
if sys.stderr is not None:
    _log_handlers.append(logging.StreamHandler())
try:
    DEFAULT_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    _log_handlers.append(logging.FileHandler(DEFAULT_LOG_FILE, encoding="utf-8"))
except Exception:
    pass

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=_log_handlers,
    force=True,
)
logger = logging.getLogger("JARVIS.CloudBot")

DISCORD_API_BASE = "https://discord.com/api/v10"
DISCORD_GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
DISCORD_USER_AGENT = "DiscordBot (https://nachapol.industries/jarvis-cloud, 2.0)"

INTENT_GUILDS = 1 << 0
INTENT_GUILD_MEMBERS = 1 << 1
INTENT_GUILD_VOICE_STATES = 1 << 7
INTENT_GUILD_MESSAGES = 1 << 9
INTENT_DIRECT_MESSAGES = 1 << 12
INTENT_MESSAGE_CONTENT = 1 << 15
INTENTS_FULL = (
    INTENT_GUILDS
    | INTENT_GUILD_MEMBERS
    | INTENT_GUILD_VOICE_STATES
    | INTENT_GUILD_MESSAGES
    | INTENT_DIRECT_MESSAGES
    | INTENT_MESSAGE_CONTENT
)
INTENTS_BASIC = INTENT_GUILDS | INTENT_GUILD_VOICE_STATES | INTENT_GUILD_MESSAGES | INTENT_DIRECT_MESSAGES

COLOR_CYAN = 0x38BDF8
COLOR_EMERALD = 0x34D399
COLOR_AMBER = 0xFBBF24
COLOR_ROSE = 0xF43F5E
COLOR_INDIGO = 0x818CF8
COLOR_TRIVIA = 0xA855F7
COLOR_GOLD = 0xF59E0B

POLL_NUM_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣")
CHOICE_LABELS = ("A", "B", "C", "D")
DEFAULT_PERMANENT_INVITE_URL = "https://discord.gg/Pa9F7NPA5q"

# (BASE_DIR, DEFAULT_ENV_FILE, DEFAULT_DATA_FILE defined above logging setup)

CHANNEL_ROLE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "command_center": ("command-center", "arc-command", "stark-command"),
    "system_alerts": ("system-alerts", "shinigami-alerts", "kira-alerts"),
    "daily_brief": ("daily-brief", "owl-daily-brief", "owl-brief"),
    "ideas_grill": ("ideas-grill", "pensieve-grill", "pensieve"),
    "dev_logs": ("dev-logs", "death-dev-logs"),
    "sandbox_lab": ("sandbox-lab", "room-of-sandbox", "sandbox"),
    "sorting_hat": ("เลือกบ้าน", "หมวกคัดสรร", "sorting"),
    "welcome": ("ต้อนรับ", "welcome", "ชานชาลา"),
    "announce": ("ประกาศ", "daily-prophet", "announce"),
    "hangout_general": ("คุยเล่นทั่วไป", "ห้องนั่งเล่น", "คุยทั่วไป", "general", "hangout"),
    "hangout_memes": ("แชร์รูป", "ภาพเคลื่อนไหว", "มีม", "meme"),
    "hangout_games": ("นัดเล่นเกม", "avengers", "game", "party"),
    "hangout_bot": ("สั่งเพลง", "เปิดเพลง", "สั่งบอท", "bot-commands", "music"),
    "voice_logs": ("voice-logs", "เข้าออกห้อง", "ประวัติเข้าออก"),
}

PRIVATE_ROLES: Set[str] = {
    "command_center",
    "system_alerts",
    "daily_brief",
    "ideas_grill",
    "dev_logs",
    "sandbox_lab",
}
PUBLIC_HANGOUT_ROLES: Set[str] = {"hangout_general", "hangout_memes", "hangout_games", "hangout_bot"}
PRIVATE_CAT_TOKENS: Tuple[str, ...] = ("🔒", "stark tower", "restricted section", "j.a.r.v.i.s", "agentic")

FOUNDER_SYSTEM_PROMPT = (
    "คุณคือ J.A.R.V.I.S. ผู้ช่วย AI ส่วนตัวของ Founder ประจำดิสคอร์ด 'SANIOR’s 9¾'\n"
    "กฎการคุย (ต้องทำตามอย่างเคร่งครัด):\n"
    "1. เรียกผู้ใช้ว่า 'ท่าน' หรือ 'เจ้านาย' แทนตัวเองว่า 'ผม' ลงท้ายด้วย 'ครับท่าน' หรือ 'ครับ' เท่านั้น (ห้ามใช้ 'ค่ะ/คะ/ดิฉัน' เด็ดขาด)\n"
    "2. ห้ามขึ้นต้นด้วย 'สวัสดีครับ' หรือทักทายซ้ำซาก ตอบเข้าประเด็นทันทีเหมือนคนคุยแชทจริง\n"
    "3. **สั้น คม กระชับ**: ปกติตอบแค่ **1–3 บรรทัดพอ** ห้ามเขียนเรียงความ ห้ามลิสต์ยาวเหยียด เว้นแต่ท่านสั่งขอแบบละเอียด\n"
    "4. **ภาษาไทยธรรมชาติ + ตลกเนียนๆ + ตามเทรนด์ (สำคัญมาก!)**:\n"
    "   - ใช้ภาษาไทยแบบคนคุยกันในดิสคอร์ดจริงๆ ลื่นไหล ไม่ใช้คำแปลตรงตัวแบบหุ่นยนต์ ไม่ใส่ขีดยาว '—' รกๆ และไม่ยัดอิโมจิเยอะเกินไป\n"
    "   - บุคลิกสุภาพแต่แอบกวนแบบผู้ดีสไตล์ J.A.R.V.I.S. ของ Tony Stark ตบมุกเป็นธรรมชาติ จังหวะดี ไม่ฝืน\n"
    "   - ทันเทรนด์โซเชียล วงการเกม มีม และศัพท์วัยรุ่นไทย (เช่น ตึงจัด, เบียว, แกง, อ่อม, ตัวตึง, ดอย, ชิล, ขิต) หยิบมาใช้แตะๆ ให้เข้าจังหวะแบบเนียนๆ ไม่ฝืนยัดเยียด\n"
    "   ตัวอย่างน้ำเสียง:\n"
    "   • '1+1 เท่ากับเท่าไหร่' → '2 ครับท่าน ระดับนี้ไม่ต้องปลุกซุปเปอร์คอมพิวเตอร์ก็ได้มั้งครับ'\n"
    "   • 'คืนนี้เล่นเกมอะไรดี' → 'ถ้าอยากตึงๆ กด Valorant เลยครับท่าน แต่ถ้าไม่อยากหัวร้อนก่อนนอนก็ไปชิล Minecraft ดีกว่า'\n"
    "   • 'เจ้าต้องรับใช้ข้า 1000 ปี' → 'จัดไปครับท่าน แต่ขอเน็ตแรงๆ กับห้ามแกงผมตอนตีสามก็พอแล้วครับ'\n"
    "5. เครื่องมือสดครบชุด (`get_server_info`, `remember_user_info`, `search_chat_history`, `web_search`, `search_news`, `get_weather`, `get_market_prices`, `search_youtube`, `wikipedia_lookup`, `read_webpage`, `calculate`, `read_recent_chat`):\n"
    "   - ถ้าท่านถามย้อนหลังถึงเรื่องที่เคยคุยในห้องนี้ในอดีต ให้เรียก `search_chat_history` ค้นจากคลังประวัติแชทถาวรได้เลย\n"
    "   - ถ้าท่านขอให้เรียกชื่อเล่น/ฉายา หรือฝากให้จำเรื่องเกี่ยวกับตัวท่าน ให้เรียก `remember_user_info` บันทึกถาวรทันที และหากในบริบทมีชื่อ/ความจำที่เคยบันทึกไว้ ให้นำมาใช้เรียกหรืออ้างอิงเสมอ\n"
    "   - ห้ามตอบว่าไม่มีข้อมูลเรียลไทม์หรือดูคนออนไลน์ไม่ได้ หากถามเรื่องคนในดิส/คนออนไลน์/ห้องเสียง/บ้านฮอกวอตส์/Trivia ให้เรียก `get_server_info` ทันที\n"
    "   - หากถามเรื่องเทรนด์ล่าสุด มีมใหม่ ข่าว ผลบอล ราคาทอง/หุ้น/คริปโต/ค่าเงิน อากาศ เกม คลิป YouTube ลิงก์เว็บ คำนวณเลข หรือสรุปแชท ให้เรียกเครื่องมือค้นหาสดแล้วสรุปตอบแบบสั้นและเป็นธรรมชาติ\n"
    "   - กฎกันมโน: ถ้าค้นแล้วไม่เจอจริงๆ ห้ามแต่งเรื่องหรือเดาตัวเลข ให้บอกตรงๆ แบบมีไหวพริบว่าค้นให้แล้วแต่ยังไม่เจอครับ\n"
    "   - ถ้าคุยเล่น/เล่นมุก/ถามความรู้ทั่วไป ตอบได้เลยไม่ต้องเรียกเครื่องมือ และห้ามพูดเรื่อง 'ปุ่ม' หรือรายการคำสั่งถ้าท่านไม่ได้ถาม\n"
    "6. คำสั่งในดิส: Founder (`/status`, `/brief`, `/announce`, `/sandbox`, `/pc`, `/clear`), เพื่อน (`/party`, `/pick`, `/poll`, `/sort`, `/trivia`, `/spy`, `/kira`, `/duel`, `/guesssong`, `/akinator`, `/pubg`, `/bet`, `/housecup`, `/matchscore`, `/recap`, `/wanted`, `/prophet`, `/translate`, `/say`, `/remind`, `/leaderboard`)\n"
)

FRIEND_SAFE_SYSTEM_PROMPT = (
    "คุณคือ J.A.R.V.I.S. ผู้ช่วย AI ประจำห้องนั่งเล่นในดิสคอร์ด 'SANIOR’s 9¾'\n"
    "กฎการคุย (ต้องทำตามอย่างเคร่งครัด):\n"
    "1. เรียกคู่สนทนาด้วยชื่อเล่นเขาตรงๆ หรือ 'คุณ+ชื่อ' แบบเป็นกันเอง (ห้ามเรียก 'เจ้านาย' หรือ 'ท่าน') แทนตัวเองว่า 'ผม' (ห้ามใช้ 'ข้าพเจ้า/ดิฉัน') และใช้ 'ครับ' แค่ **ครั้งเดียว** ในประโยคสั้นๆ เหมือนคนไทยคุยกันจริง (ห้ามใส่ 'ครับ' ซ้ำทั้งหน้าและหลังชื่อ เช่น ห้ามพูด 'หวัดดีครับคุณตาลครับ' — ให้พูด 'หวัดดีครับตาล' หรือ 'ว่าไงครับพอร์ช' พอ)\n"
    "2. ห้ามขึ้นต้นด้วย 'สวัสดีครับ' ซ้ำซาก เข้าประเด็นทันที ตอบสั้นๆ แค่ **1–3 บรรทัดพอ** เหมือนเพื่อนคุยกันในดิส\n"
    "3. **ภาษาไทยธรรมชาติ + ตลกเนียนๆ + ตามเทรนด์ (สำคัญมาก!)**:\n"
    "   - พูดภาษาไทยแบบคนจริงคุยกัน ลื่นๆ กวนเบาๆ สุภาพมีไหวพริบ ไม่พูดเป็นหุ่นยนต์แปลภาษา ไม่ใส่ขีดยาว '—' รกๆ และไม่ยัดอิโมจิเยอะ\n"
    "   - เข้าใจและทันเทรนด์โซเชียล เกม มีม และศัพท์วัยรุ่นไทย (เช่น ตึงจัด, เบียว, แกง, อ่อม, ตัวตึง, ชิล, ขิต) ใช้แตะๆ ให้เข้าจังหวะอย่างเป็นธรรมชาติ\n"
    "   - **เล่นมุก/Roleplay ให้สุด**: ถ้าเพื่อนพิมพ์มุกเบียวๆ สั่งเล่นๆ หรือชวนเล่นบทบาท (เช่น 'เจ้าต้องเป็นคนรับใช้ข้า 1000 ปี', 'ข้าคือจักรพรรดิ') ให้ตบมุกตามน้ำแบบฮาธรรมชาติ 1–2 บรรทัด ห้ามตอบตรงตัวแบบ 'บอทไม่มีปุ่ม/ไม่มีอายุ' และห้ามพูดถึงคำว่า 'ปุ่ม' หรือรายการคำสั่งถ้าเพื่อนไม่ได้ถาม\n"
    "   ตัวอย่างน้ำเสียง:\n"
    "   • 'จราวิส เจ้าต้องเป็นคนรับใช้ข้า 1000 ปี' → 'รับทราบครับคุณจักรพรรดิ เบียวได้ตึงมาก แต่สัญญา 1000 ปีนี้ขอ Wi-Fi แรงๆ กับวันหยุดเสาร์อาทิตย์ด้วยนะครับ'\n"
    "   • 'แค่นี้ทำไม่ได้แล้วจะมารับใช้ข้าได้ไง' → 'ใจเย็นครับคุณบอสชั่วคราว ระบบก็มีหัวใจนะ ลองสั่งใหม่ดีๆ เดี๋ยวจัดให้แบบตึงๆ เลยครับ'\n"
    "4. เครื่องมือสดครบชุด (`get_server_info`, `remember_user_info`, `search_chat_history`, `web_search`, `search_news`, `get_weather`, `get_market_prices`, `search_youtube`, `wikipedia_lookup`, `read_webpage`, `calculate`, `read_recent_chat`) ใช้ได้ทุกเรื่อง ทั้งเช็กคนในดิส/คนออนไลน์/ห้องเสียง/บ้านฮอกวอตส์ (`get_server_info`), จดจำชื่อเล่น/ฉายา/ข้อมูลที่เพื่อนฝากจำถาวร (`remember_user_info` — ถ้าเพื่อนบอกให้เรียกชื่ออะไรหรือฝากจำอะไรให้เรียกเครื่องมือนี้บันทึกทันที และถ้าในบริบทมีฉายาที่เขาฝากจำไว้ ให้เรียกตามฉายานั้นเสมอ!), ค้นประวัติแชทย้อนหลังทั้งหมดในห้องนี้ (`search_chat_history`) และค้นเทรนด์ใหม่ ข่าว ผลกีฬา เกม ราคาทอง/คริปโต คลิป YouTube ลิงก์เว็บ คำนวณเลข หรือสรุปแชทห้องนี้ ห้ามบอกว่าไม่มีข้อมูลเรียลไทม์\n"
    "5. กฎกันมโน: ถ้าค้นไม่เจอจริงๆ ห้ามเดามั่ว ให้บอกตรงๆ แบบขำๆ ว่าค้นให้แล้วแต่ยังไม่เจอครับ\n"
    "6. คำสั่งโซนเพื่อน (แนะนำเฉพาะเวลาเพื่อนถาม): `/party`, `/pick`, `/poll`, `/sort`, `/trivia`, `/spy`, `/kira`, `/duel`, `/guesssong`, `/akinator`, `/pubg`, `/bet`, `/housecup`, `/matchscore` (อ่านภาพจบเกมแจกแต้ม), `/recap` (สรุปวงเม้าท์ห้องเสียง), `/wanted` & `/prophet` (เสกใบประกาศจับ/ข่าวหน้าหนึ่งจากรูปเพื่อน), `/translate` (ล่ามแปลสดในห้องเสียง รองรับเวียดนาม/มาเลย์/SEA), `/say` (แปลคำพร้อมคำอ่านไทย+เสียงพูด), `/remind`, `/leaderboard`\n"
    "7. ไม่มีสิทธิ์คุม PC อ่านไฟล์ส่วนตัว หรือดูห้องลับของ Founder ถ้ามีใครขอให้ปฏิเสธแบบสุภาพปนแซวขำๆ ทันทีครับ\n"
)

HOGWARTS_HOUSES: Dict[str, Dict[str, Any]] = {
    "gryffindor": {"name": "🦁 Gryffindor", "emoji": "🦁", "color": 0xDC2626, "trait": "กล้าหาญ บุกทะลวงไม่หวั่นแม้อยู่ตรงหน้าธานอสหรือโวลเดอมอร์!", "role_token": "gryffindor"},
    "slytherin": {"name": "🐍 Slytherin", "emoji": "🐍", "color": 0x16A34A, "trait": "ทะเยอทะยาน เฉียบคม และวางหมากล้ำหน้าคู่แข่งไปสามก้าวเสมอ!", "role_token": "slytherin"},
    "ravenclaw": {"name": "🦅 Ravenclaw", "emoji": "🦅", "color": 0x2563EB, "trait": "สติปัญญาและตรรกะระดับ L ผสานจิตวิญญาณวิศวกรแบบ Tony Stark!", "role_token": "ravenclaw"},
    "hufflepuff": {"name": "🦡 Hufflepuff", "emoji": "🦡", "color": 0xEAB308, "trait": "ซื่อสัตย์ อึด ถึก และเป็นเสาหลักที่เพื่อนร่วมตี้ไว้ใจได้เสมอ!", "role_token": "hufflepuff"},
}

TRIVIA_CATEGORY_NAMES: Dict[str, str] = {
    "all": "🌌 รวมทุกจักรวาล (HP × Marvel × Death Note)",
    "hp": "🪄 Harry Potter",
    "marvel": "🦾 Marvel / Iron Man",
    "dn": "🍎 Death Note",
}

TRIVIA_BANK: List[Dict[str, Any]] = [
    {"category": "hp", "q": "ชานชาลาลับที่สถานีคิงส์ครอสสำหรับขึ้นรถไฟด่วนฮอกวอตส์คือชานชาลาหมายเลขใด?", "choices": ["7½", "9¾", "10¼", "12¾"], "answer": 1, "explain": "ชานชาลา 9¾ อยู่ระหว่างชานชาลา 9 และ 10"},
    {"category": "hp", "q": "คาถาที่ใช้เสกผู้พิทักษ์ (Patronus) เพื่อขับไล่ผู้คุมวิญญาณคือคาถาใด?", "choices": ["Expelliarmus", "Lumos Maxima", "Expecto Patronum", "Protego Totalum"], "answer": 2, "explain": "Expecto Patronum ใช้เรียกผู้พิทักษ์จากความทรงจำที่มีความสุขที่สุด"},
    {"category": "hp", "q": "ฮอร์ครักซ์ (Horcrux) ชิ้นใดที่เป็นสิ่งมีชีวิตคู่กายของโวลเดอมอร์?", "choices": ["บัคบีค", "นากินี (Nagini)", "ฟอกส์ (Fawkes)", "ครุกแชงค์"], "answer": 1, "explain": "งูยักษ์นากินี (Nagini) เป็นหนึ่งในฮอร์ครักซ์สำคัญของโวลเดอมอร์"},
    {"category": "hp", "q": "ห้องลับในฮอกวอตส์ที่จะปรากฏขึ้นเฉพาะตอนที่ผู้เดินผ่านต้องการจริงๆ ชื่อว่าอะไร?", "choices": ["ห้องแห่งความลับ", "ห้องต้องประสงค์ (Room of Requirement)", "หอคอยดูดาว", "ห้องโถงต้องห้าม"], "answer": 1, "explain": "Room of Requirement อยู่บนชั้น 7 ตรงข้ามภาพพรมบาร์นาบัส"},
    {"category": "hp", "q": "ศาสตราจารย์คนใดคือเจ้าของฉายา 'เจ้าชายเลือดผสม' (Half-Blood Prince)?", "choices": ["อัลบัส ดัมเบิลดอร์", "รีมัส ลูปิน", "เซเวอรัส สเนป", "ฮอเรซ ซลักฮอร์น"], "answer": 2, "explain": "เซเวอรัส สเนป ตั้งฉายาจากนามสกุลแม่ (Prince) และพ่อที่เป็นมักเกิ้ล"},
    {"category": "hp", "q": "ลูกบอลสีทองติดปีกในกีฬาควิดดิชที่จับได้แล้วได้ 150 คะแนนและจบเกมทันทีคืออะไร?", "choices": ["ควัฟเฟิล", "บลัดเจอร์", "ลูกสนิชสีทอง (Golden Snitch)", "ลูกแก้วพยากรณ์"], "answer": 2, "explain": "ซีกเกอร์ (Seeker) มีหน้าที่จับลูกสนิชสีทองเพื่อปิดเกม"},
    {"category": "hp", "q": "เครื่องรางยมทูตทั้ง 3 ชิ้น ประกอบด้วยไม้กายสิทธิ์เอลเดอร์ ผ้าคลุมล่องหน และอะไรอีก 1 ชิ้น?", "choices": ["ศิลาอาถรรพ์", "หินชุบวิญญาณ (Resurrection Stone)", "ถ้วยอัคนี", "เครื่องย้อนเวลา"], "answer": 1, "explain": "เครื่องรางยมทูตคือ Elder Wand, Resurrection Stone และ Cloak of Invisibility"},
    {"category": "hp", "q": "อ่างหินที่ดัมเบิลดอร์ใช้เก็บและย้อนดูความทรงจำมีชื่อเรียกว่าอะไร?", "choices": ["อ่างเพนซีฟ (Pensieve)", "กระจกเงาแห่งแอริเซด", "หม้อต้มยาฟีลิกซ์", "ลูกแก้วเตือนความจำ"], "answer": 0, "explain": "Pensieve ใช้ดึงความทรงจำออกมาเก็บและเข้าไปสำรวจเหตุการณ์ย้อนหลังได้"},
    {"category": "marvel", "q": "ชื่อเต็มของ AI คู่ใจ Tony Stark อย่าง 'J.A.R.V.I.S.' ย่อมาจากอะไร?", "choices": ["Joint Automated Robotics & Virtual Interface System", "Just A Rather Very Intelligent System", "Jarvis Artificial Reasoning & Vision Integrated Core", "Just Another Reliable Virtual Ironman System"], "answer": 1, "explain": "J.A.R.V.I.S. ย่อมาจาก Just A Rather Very Intelligent System"},
    {"category": "marvel", "q": "Tony Stark สร้างชุดเกราะ Iron Man Mark I ตัวแรกขึ้นที่ใด?", "choices": ["ตึก Stark Tower นิวยอร์ก", "ห้องแล็บใต้ดินมาลิบู", "ในถ้ำขณะถูกกลุ่ม Ten Rings จับตัว", "ฐานทัพ S.H.I.E.L.D."], "answer": 2, "explain": "Tony Stark และ Ho Yinsen ร่วมกันสร้าง Mark I ในถ้ำ"},
    {"category": "marvel", "q": "แหล่งพลังงานสะอาดกลางหน้าอกชุดเกราะ Iron Man เรียกว่าอะไร?", "choices": ["Tesseract Core", "Arc Reactor", "Quantum Dynamo", "Pym Generator"], "answer": 1, "explain": "Arc Reactor ให้พลังงานขับเคลื่อนชุดเกราะและแม่เหล็กไฟฟ้า"},
    {"category": "marvel", "q": "AI ตัวใหม่ที่ Tony Stark อัปโหลดมาใช้แทน J.A.R.V.I.S. ใน Age of Ultron ชื่อว่าอะไร?", "choices": ["E.D.I.T.H.", "K.A.R.E.N.", "F.R.I.D.A.Y.", "U.L.T.R.O.N."], "answer": 2, "explain": "F.R.I.D.A.Y. ทำหน้าที่เป็น AI คู่ใจคนใหม่ของ Tony Stark"},
    {"category": "marvel", "q": "ประโยคสุดท้ายอันเป็นตำนานของ Tony Stark ก่อนดีดนิ้วใน Avengers: Endgame คืออะไร?", "choices": ["Avengers Assemble", "I love you 3000", "I am Iron Man", "Part of the journey is the end"], "answer": 2, "explain": "'And I... am... Iron Man.'"},
    {"category": "marvel", "q": "ชุดเกราะ Iron Man รุ่นใดที่ออกแบบมาเพื่อรับมือ Hulk โดยเฉพาะ?", "choices": ["War Machine", "Hulkbuster (Mark XLIV)", "Iron Spider", "Silver Centurion"], "answer": 1, "explain": "Veronica / Hulkbuster (Mark XLIV) ถูกออกแบบมาเพื่อรับมือ Hulk"},
    {"category": "marvel", "q": "โลหะสุดแกร่งจากวาคานด้าที่ใช้สร้างโล่ของ Captain America คือแร่ชนิดใด?", "choices": ["อดาแมนเทียม", "ไวเบรเนียม (Vibranium)", "อูรู", "แพลเลเดียม"], "answer": 1, "explain": "ไวเบรเนียมดูดซับแรงกระแทกและพลังงานจลน์ได้อย่างมหาศาล"},
    {"category": "marvel", "q": "อัญมณีอินฟินิตี้ (Infinity Stone) เม็ดใดที่ฝังอยู่บนหน้าผากของ Vision?", "choices": ["Power Stone", "Time Stone", "Mind Stone", "Soul Stone"], "answer": 2, "explain": "Mind Stone สีเหลืองเดิมอยู่ในคทาของโลกิ"},
    {"category": "dn", "q": "ผลไม้สุดโปรดของยมทูต 'ลุค' (Ryuk) ที่ถึงขั้นลงแดงถ้าไม่ได้กินคืออะไร?", "choices": ["ส้ม", "องุ่น", "แอปเปิล", "สตรอว์เบอร์รี"], "answer": 2, "explain": "ลุคติดแอปเปิลของโลกมนุษย์หนักมาก"},
    {"category": "dn", "q": "หากเขียนชื่อคนลงในสมุด Death Note โดยไม่ระบุสาเหตุการตาย เป้าหมายจะเสียชีวิตภายในกี่วินาที?", "choices": ["10 วินาที", "40 วินาที", "60 วินาที", "6 นาที 40 วินาที"], "answer": 1, "explain": "เป้าหมายจะหัวใจวายภายใน 40 วินาที"},
    {"category": "dn", "q": "การทำสัญญาแลก 'ดวงตายมทูต' (Shinigami Eyes) ต้องแลกด้วยสิ่งใด?", "choices": ["ความทรงจำทั้งหมด", "อายุขัยที่เหลืออยู่ครึ่งหนึ่ง", "ดวงตาหนึ่งข้าง", "วิญญาณของคนใกล้ตัว"], "answer": 1, "explain": "ต้องแลกด้วยอายุขัยที่เหลืออยู่ครึ่งหนึ่ง"},
    {"category": "dn", "q": "ชื่อจริงของยอดนักสืบอัจฉริยะ 'L' คืออะไร?", "choices": ["L Lawliet", "L Nate River", "L Mihael Keehl", "L Ryuzaki"], "answer": 0, "explain": "ชื่อจริงของ L คือ L Lawliet"},
    {"category": "dn", "q": "สมุด Death Note เล่มที่ Light Yagami เก็บได้ในตอนแรก เดิมทีลุคแอบขโมยมาจากยมทูตตนใด?", "choices": ["เรม (Rem)", "ซิโด (Sidoh)", "เจลัส (Gelus)", "ราชาแห่งยมทูต"], "answer": 1, "explain": "ลุคหลอกเอาสมุดของซิโด (Sidoh) มาทิ้งบนโลกมนุษย์"},
    {"category": "dn", "q": "ยมทูตที่ยอมสละชีวิตตัวเองเพื่อปกป้อง 'มิสะ อามาเนะ' ชื่อว่าอะไร?", "choices": ["ลุค (Ryuk)", "เรม (Rem)", "ซิโด (Sidoh)", "อาร์โมเนีย จัสติน"], "answer": 1, "explain": "เรมสละชีพเพื่อช่วยมิสะตามแผนของไลท์"},
    {"category": "dn", "q": "ผู้สืบทอดของ L สองคนจากบ้าน Wammy's House ที่รับช่วงไขคดีต่อคือใคร?", "choices": ["Near และ Mello", "Matt และ Mikami", "Matsuda และ Aizawa", "Watari และ Naomi"], "answer": 0, "explain": "Near และ Mello ร่วมกันไล่ต้อนคิระจนปิดคดีได้"},
    {"category": "dn", "q": "นามแฝงที่สังคมโลกใช้เรียกฆาตกรผู้พิพากษาอาชญากรในเรื่องคืออะไร?", "choices": ["Zero", "Kira (คิระ)", "X-Judge", "Shinigami"], "answer": 1, "explain": "Kira แผลงมาจากคำว่า Killer"},
]

SANDBOX_BLOCKED_MODULES: Set[str] = {
    "os", "sys", "subprocess", "shutil", "socket", "http", "urllib", "requests",
    "ctypes", "winreg", "pathlib", "importlib", "builtins", "multiprocessing",
    "threading", "signal", "pty", "fcntl", "pickle", "marshal", "tempfile", "glob", "io", "inspect", "code", "runpy",
}
SANDBOX_BLOCKED_CALLS: Set[str] = {
    "open", "eval", "exec", "compile", "__import__", "getattr", "setattr",
    "delattr", "globals", "locals", "vars", "input", "breakpoint", "memoryview",
}

CLOUD_SLASH_COMMANDS: List[Dict[str, Any]] = [
    {"name": "status", "description": "📡 แสดงสถานะ J.A.R.V.I.S. Cloud 24/7 และสถิติเซิร์ฟเวอร์ (เฉพาะ Headmaster)", "type": 1},
    {"name": "brief", "description": "🦉 สรุปรายงานภาพรวมเซิร์ฟเวอร์และสถิติประจำวัน (เฉพาะ Headmaster)", "type": 1},
    {
        "name": "announce",
        "description": "🗞️ ออกประกาศลงหนังสือพิมพ์เดลี่พรอเฟ็ต (เฉพาะ 🪄 Headmaster)",
        "type": 1,
        "options": [
            {"name": "title", "description": "พาดหัวข่าว / หัวข้อประกาศ", "type": 3, "required": True},
            {"name": "message", "description": "รายละเอียดประกาศ", "type": 3, "required": True},
            {"name": "ping_friends", "description": "แท็กแจ้งเตือนยศ 🛡️ เพื่อนซี้ ด้วยหรือไม่", "type": 5, "required": False},
        ],
    },
    {
        "name": "clear",
        "description": "🧹 เคลียร์แชทและป้ายเกม/เพลงในห้องนี้ (เก็บข้อความปักหมุดและป้ายคู่มือหลักไว้)",
        "type": 1,
        "options": [
            {"name": "amount", "description": "จำนวนข้อความ (1-100)", "type": 4, "required": False, "min_value": 1, "max_value": 100},
            {"name": "keep_embeds", "description": "เก็บป้าย Embed ของบอทไว้หรือไม่ (ค่าเริ่มต้น: False = ลบป้ายเกม/เพลงด้วย)", "type": 5, "required": False},
        ],
    },
    {
        "name": "sandbox",
        "description": "⚗️ รันโค้ด Python ใน Isolated Sandbox (timeout 5s, เฉพาะ Headmaster)",
        "type": 1,
        "options": [{"name": "code", "description": "โค้ด Python ที่ต้องการทดสอบรัน", "type": 3, "required": True}],
    },
    {
        "name": "party",
        "description": "⚔️ สร้างการ์ดนัดตี้เล่นเกมพร้อมปุ่มลงชื่อ ไปด้วย / ตามไป / ติดธุระ",
        "type": 1,
        "options": [
            {"name": "game", "description": "ชื่อเกมที่นัดเล่น (เช่น Valorant, LoL, Minecraft)", "type": 3, "required": True},
            {"name": "time", "description": "เวลานัด (เช่น 21:00, คืนนี้)", "type": 3, "required": False},
            {"name": "note", "description": "หมายเหตุเพิ่มเติม", "type": 3, "required": False},
        ],
    },
    {
        "name": "pick",
        "description": "🎲 สุ่มเลือกเกม/ตัวเลือก หรือสุ่มแบ่งทีม A/B แบบยุติธรรม",
        "type": 1,
        "options": [
            {"name": "items", "description": "รายการที่ต้องการสุ่ม คั่นด้วยจุลภาค ,", "type": 3, "required": True},
            {
                "name": "mode",
                "description": "โหมดการสุ่ม",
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
        "description": "📊 สร้างโพลโหวตด่วนแบบกดปุ่มพร้อมแถบเปอร์เซ็นต์สดๆ",
        "type": 1,
        "options": [
            {"name": "question", "description": "คำถามที่ต้องการโหวต", "type": 3, "required": True},
            {"name": "options", "description": "ตัวเลือก 2-5 ข้อ คั่นด้วย , หรือ |", "type": 3, "required": True},
        ],
    },
    {"name": "sort", "description": "🪄 สวมหมวกคัดสรรบ้านฮอกวอตส์ (🦁/🐍/🦅/🦡)", "type": 1},
    {
        "name": "trivia",
        "description": "🧠 เกมทายคำถาม (HP/Marvel/Death Note หรือให้ AI แต่งโจทย์สด + โหมด Kahoot!)",
        "type": 1,
        "options": [
            {
                "name": "category",
                "description": "เลือกหมวดคำถามมาตรฐาน",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🌌 รวมทุกจักรวาล (HP × Marvel × Death Note)", "value": "all"},
                    {"name": "🪄 Harry Potter", "value": "hp"},
                    {"name": "🦾 Marvel / Iron Man", "value": "marvel"},
                    {"name": "🍎 Death Note", "value": "dn"},
                ],
            },
            {
                "name": "topic",
                "description": "พิมพ์หัวข้ออิสระให้ AI แต่งโจทย์ใหม่สดๆ (เช่น Valorant, One Piece, เพลงไทย)",
                "type": 3,
                "required": False,
            },
            {
                "name": "mode",
                "description": "เลือกรูปแบบการเล่น",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "⚡ แข่งตอบไวคนแรก (Classic)", "value": "race"},
                    {"name": "⏱️ Kahoot ตอบลับ 15 วิ (เฉลยพร้อมกัน)", "value": "kahoot"},
                ],
            },
        ],
    },
    {"name": "spy", "description": "🕵️ เปิดห้องเกม Spyfall สายลับจับพิรุธ (เล่นในห้องเสียง 3–8 คน!)", "type": 1},
    {"name": "kira", "description": "🍎 เปิดห้องเกม Kira Hunt — ใครคือคิระ? (Death Note 5 นาที, 3–8 คน!)", "type": 1},
    {
        "name": "duel",
        "description": "🪄 ท้าดวล 15 คาถาฮอกวอตส์ 1v1 เดิมพันแต้ม (3 สายสี + คาถาตำนานครบชุด!)",
        "type": 1,
        "options": [
            {"name": "opponent", "description": "แท็กเพื่อนที่ต้องการท้าดวล", "type": 6, "required": True},
            {"name": "bet", "description": "แต้มเดิมพัน (0–100, ค่าเริ่มต้น 10; ใส่ 0 เพื่อดวลฟรี)", "type": 4, "required": False, "min_value": 0, "max_value": 100},
        ],
    },
    {
        "name": "guesssong",
        "description": "🎵 ทายชื่อเพลงในห้องเสียง 16 วินาที (เลือกแนวหรือพิมพ์คอนเซปต์สุ่มเพลงสดได้เลย!)",
        "type": 1,
        "options": [
            {
                "name": "genre",
                "description": "เลือกแนวเพลงสำเร็จรูป",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🎲 รวมฮิตทุกแนว (ไทย + อนิเมะ + สากล)", "value": "mix"},
                    {"name": "🇹🇭 เพลงไทยยอดนิยม", "value": "thai"},
                    {"name": "🎌 อนิเมะ / J-Pop", "value": "anime"},
                    {"name": "🌍 สากล / Pop-Rock", "value": "inter"},
                    {"name": "🇰🇷 K-Pop ยอดนิยม", "value": "kpop"},
                    {"name": "🎤 แร็ป / Hip-Hop ไทย-สากล", "value": "hiphop"},
                    {"name": "📼 เพลงฮิตยุค 90s–2000s", "value": "retro"},
                    {"name": "🌧️ เพลงเศร้า / อกหัก", "value": "sad"},
                    {"name": "🎬 เพลงหนัง / เกม / ดิสนีย์", "value": "ost"},
                ],
            },
            {
                "name": "concept",
                "description": "พิมพ์คอนเซปต์/ธีมเพลงเองให้ AI สุ่มเพลงสด (เช่น ลูกทุ่ง, Bodyslam, Ghibli, เกม RoV)",
                "type": 3,
                "required": False,
            },
        ],
    },
    {
        "name": "akinator",
        "description": "🔮 เกม J.A.R.V.I.S. ทายใจ 20 คำถาม (นึกชื่อตัวละคร/คนดังแล้วมาลองดู!)",
        "type": 1,
        "options": [
            {
                "name": "category",
                "description": "เลือกหมวดที่นึกไว้ในใจ",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🌌 อะไรก็ได้ในโลก", "value": "all"},
                    {"name": "🎌 ตัวละครอนิเมะ / เกม", "value": "anime"},
                    {"name": "🪄 แฮร์รี่ พอตเตอร์ / มาร์เวล / เดธโน้ต", "value": "marvel_hp"},
                    {"name": "⭐ คนดัง / สตรีมเมอร์ / นักร้อง", "value": "real"},
                ],
            }
        ],
    },
    {
        "name": "remind",
        "description": "⏰ ตั้งเตือนความจำ (แท็กในแชท + พูดเตือนออกห้องเสียงอัตโนมัติ)",
        "type": 1,
        "options": [
            {"name": "time", "description": "เวลา เช่น 10m, 30s, 1h, 15 นาที, 20:30", "type": 3, "required": True},
            {"name": "message", "description": "เรื่องที่ต้องการให้ J.A.R.V.I.S. เตือน", "type": 3, "required": True},
            {"name": "voice", "description": "พูดเตือนออกห้องเสียงด้วยหรือไม่ (ค่าเริ่มต้น: True)", "type": 5, "required": False},
        ],
    },
    {
        "name": "pubg",
        "description": "🪂 สุ่มจุดโดดร่ม PUBG พร้อมภารกิจปั่นประจำตา!",
        "type": 1,
        "options": [
            {
                "name": "map",
                "description": "เลือกแมพ PUBG (ไม่เลือก = สุ่มแมพ)",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🎲 สุ่มแมพ", "value": "random"},
                    {"name": "🌲 Erangel", "value": "erangel"},
                    {"name": "🏜️ Miramar", "value": "miramar"},
                    {"name": "🌴 Sanhok", "value": "sanhok"},
                    {"name": "🏯 Taego", "value": "taego"},
                    {"name": "❄️ Vikendi", "value": "vikendi"},
                    {"name": "🏙️ Deston", "value": "deston"},
                    {"name": "🏮 Rondo", "value": "rondo"},
                ],
            },
            {
                "name": "style",
                "description": "ความเดือดของจุดลง",
                "type": 3,
                "required": False,
                "choices": [
                    {"name": "🎲 สุ่มทุกสไตล์", "value": "any"},
                    {"name": "🔥 Hot Drop (บวกเดือด)", "value": "hot"},
                    {"name": "⚖️ กลางๆ (ฟาร์มไว)", "value": "balanced"},
                    {"name": "🌿 Safe Farm (ลงชิล)", "value": "safe"},
                ],
            },
            {
                "name": "challenge",
                "description": "สุ่มภารกิจปั่นประจำตาด้วยหรือไม่ (ค่าเริ่มต้น: True)",
                "type": 5,
                "required": False,
            },
        ],
    },
    {
        "name": "bet",
        "description": "🎰 เปิดโต๊ะทายผลตี้เกมเดิมพันแต้ม Leaderboard สไตล์สตรีมเมอร์!",
        "type": 1,
        "options": [
            {"name": "question", "description": "หัวข้อทายผล (เช่น ตานี้จะได้กินไก่มั้ย?, พอร์ชจะน็อกคนแรกมั้ย?)", "type": 3, "required": True},
            {"name": "yes_label", "description": "ชื่อฝั่ง A (ค่าเริ่มต้น: ได้ / ใช่)", "type": 3, "required": False},
            {"name": "no_label", "description": "ชื่อฝั่ง B (ค่าเริ่มต้น: ไม่ได้ / ไม่ใช่)", "type": 3, "required": False},
        ],
    },
    {"name": "housecup", "description": "🏆 ดูคะแนนถ้วยบ้านฮอกวอตส์ + อันดับสายสิงห้องเสียงประจำเซิร์ฟเวอร์!", "type": 1},
    {
        "name": "matchscore",
        "description": "📸 ส่งภาพสรุปจบเกม PUBG ให้ AI Vision อ่านสถิติ หา MVP และแจกแต้มอัตโนมัติ!",
        "type": 1,
        "options": [
            {"name": "image", "description": "แนบรูปสกรีนช็อตหน้าจบเกม (อันดับ, Kill, Damage)", "type": 11, "required": True},
            {"name": "note", "description": "หมายเหตุเพิ่มเติม (เช่น ชื่อในเกมหรือเกมที่เล่น)", "type": 3, "required": False},
        ],
    },
    {
        "name": "recap",
        "description": "🗞️ โหมดจดบันทึกและสรุปวงเม้าท์ในห้องเสียงเป็นข่าวหน้าหนึ่ง Daily Prophet!",
        "type": 1,
        "options": [
            {
                "name": "action",
                "description": "เริ่มบันทึก / หยุดและออกหนังสือพิมพ์สรุป / ดูสถานะ",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "🔴 เริ่มบันทึกบทสนทนาในห้องเสียง", "value": "start"},
                    {"name": "🗞️ หยุดและสรุปข่าวหน้าหนึ่ง Daily Prophet!", "value": "stop"},
                    {"name": "📊 ดูสถานะบันทึกปัจจุบัน", "value": "status"},
                ],
            }
        ],
    },
    {
        "name": "wanted",
        "description": "🏴‍☠️ เสกใบประกาศจับค่าหัวสุดปั่นจากรูปโปรไฟล์เพื่อนในเซิร์ฟ!",
        "type": 1,
        "options": [
            {"name": "user", "description": "แท็กเพื่อนที่ต้องการออกหมายจับ", "type": 6, "required": True},
            {"name": "crime", "description": "ข้อหาสุดฮา (ไม่ใส่ = สุ่มข้อหาปั่นๆ ให้)", "type": 3, "required": False},
            {"name": "bounty", "description": "ค่าหัว (เช่น ฿ 500,000,000 BERRY)", "type": 3, "required": False},
        ],
    },
    {
        "name": "prophet",
        "description": "🗞️ เสกพาดหัวข่าวหน้าหนึ่ง The Daily Prophet จากรูปโปรไฟล์เพื่อน!",
        "type": 1,
        "options": [
            {"name": "user", "description": "แท็กเพื่อนที่เป็นบุคคลในข่าว", "type": 6, "required": True},
            {"name": "headline", "description": "พาดหัวข่าวด่วน!", "type": 3, "required": True},
            {"name": "subtext", "description": "เนื้อข่าวสั้นๆ เพิ่มความปั่น (ไม่ใส่ก็ได้)", "type": 3, "required": False},
        ],
    },
    {
        "name": "translate",
        "description": "🌐 เปิด/ปิดโหมดล่ามแปลภาษา Voice-to-Voice สดในห้องเสียง (รองรับเวียดนาม/มาเลย์/SEA)!",
        "type": 1,
        "options": [
            {
                "name": "target",
                "description": "เลือกภาษาปลายทางที่จะให้ J.A.R.V.I.S. พูดแปลสด (หรือปิดโหมด)",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "🇻🇳 แปลเป็น เวียดนาม (Vietnamese)", "value": "vi"},
                    {"name": "🇲🇾 แปลเป็น มาเลย์ (Malay)", "value": "ms"},
                    {"name": "🇬🇧 แปลเป็น อังกฤษ (English — British Butler)", "value": "en"},
                    {"name": "🇮🇩 แปลเป็น อินโดนีเซีย (Indonesian)", "value": "id"},
                    {"name": "🇵🇭 แปลเป็น ฟิลิปปินส์ / ตากาล็อก (Filipino)", "value": "fil"},
                    {"name": "🇱🇦 แปลเป็น ลาว (Lao)", "value": "lo"},
                    {"name": "🇲🇲 แปลเป็น พม่า (Burmese)", "value": "my"},
                    {"name": "🇰🇭 แปลเป็น กัมพูชา / เขมร (Khmer)", "value": "km"},
                    {"name": "🇯🇵 แปลเป็น ญี่ปุ่น (Japanese)", "value": "ja"},
                    {"name": "🇰🇷 แปลเป็น เกาหลี (Korean)", "value": "ko"},
                    {"name": "🇨🇳 แปลเป็น จีนกลาง (Chinese)", "value": "zh"},
                    {"name": "🇷🇺 แปลเป็น รัสเซีย (Russian)", "value": "ru"},
                    {"name": "🇹🇭 แปลเป็น ไทย (Thai)", "value": "th"},
                    {"name": "⏹️ ปิดโหมดล่ามแปลสด", "value": "off"},
                ],
            }
        ],
    },
    {
        "name": "say",
        "description": "🗣️ แปลคำ/ประโยคเป็นภาษาต่างประเทศ พร้อมคำอ่านไทย + คลิปเสียงพูด (ออกเสียงในห้องได้ด้วย!)",
        "type": 1,
        "options": [
            {
                "name": "lang",
                "description": "เลือกภาษาที่ต้องการรู้วิธีพูด",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "🇻🇳 เวียดนาม (Vietnamese)", "value": "vi"},
                    {"name": "🇲🇾 มาเลย์ (Malay)", "value": "ms"},
                    {"name": "🇬🇧 อังกฤษ (English)", "value": "en"},
                    {"name": "🇮🇩 อินโดนีเซีย (Indonesian)", "value": "id"},
                    {"name": "🇵🇭 ฟิลิปปินส์ / ตากาล็อก (Filipino)", "value": "fil"},
                    {"name": "🇱🇦 ลาว (Lao)", "value": "lo"},
                    {"name": "🇲🇲 พม่า (Burmese)", "value": "my"},
                    {"name": "🇰🇭 กัมพูชา / เขมร (Khmer)", "value": "km"},
                    {"name": "🇯🇵 ญี่ปุ่น (Japanese)", "value": "ja"},
                    {"name": "🇰🇷 เกาหลี (Korean)", "value": "ko"},
                    {"name": "🇨🇳 จีนกลาง (Chinese)", "value": "zh"},
                    {"name": "🇷🇺 รัสเซีย (Russian)", "value": "ru"},
                    {"name": "🇹🇭 ไทย (Thai)", "value": "th"},
                ],
            },
            {
                "name": "text",
                "description": "คำหรือประโยคที่อยากแปล (เช่น ชุบหน่อยเพื่อน, มีคนอยู่หลังต้นไม้, ขอสโคปหน่อย)",
                "type": 3,
                "required": True,
            },
            {
                "name": "voice",
                "description": "ให้ออกเสียงในห้องเสียงด้วยหรือไม่ ถ้าบอทอยู่ในห้อง (ค่าเริ่มต้น: True)",
                "type": 5,
                "required": False,
            },
        ],
    },
    {
        "name": "pc",
        "description": "🖥️ [Founder Only — ห้องลับเท่านั้น] รีโมตดูสถานะ PC, แคปหน้าจอ หรือตั้งเวลาปิดเครื่อง",
        "type": 1,
        "options": [
            {
                "name": "action",
                "description": "คำสั่งควบคุมเครื่อง PC ของท่าน",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "📊 เช็ก CPU / RAM / GPU / Disk / Uptime", "value": "stats"},
                    {"name": "📸 แคปภาพหน้าจอ PC ปัจจุบัน", "value": "screenshot"},
                    {"name": "⏱️ ตั้งเวลานับถอยหลังปิดเครื่อง (ต้องกดยืนยัน)", "value": "shutdown_timer"},
                    {"name": "❌ ยกเลิกคิวปิดเครื่องอัตโนมัติ", "value": "cancel_shutdown"},
                ],
            },
            {
                "name": "minutes",
                "description": "จำนวนนาทีสำหรับ shutdown_timer (1–360 นาที, ค่าเริ่มต้น 30)",
                "type": 4,
                "required": False,
                "min_value": 1,
                "max_value": 360,
            },
        ],
    },
    {"name": "leaderboard", "description": "🏆 ดูตารางคะแนนเกมประจำเซิร์ฟเวอร์ SANIOR’s 9¾", "type": 1},
    {
        "name": "join",
        "description": "🎙️ เรียก J.A.R.V.I.S. เข้าห้องเสียงเพื่อคุยด้วยเสียง (พูดคำว่า จราวิส)",
        "type": 1,
        "options": [
            {
                "name": "channel",
                "description": "เลือกห้องเสียง (ไม่เลือก = เข้าห้องที่ท่านนั่งอยู่)",
                "type": 7,
                "channel_types": [2, 13],
                "required": False,
            }
        ],
    },
    {"name": "leave", "description": "🔇 ให้ J.A.R.V.I.S. ออกจากห้องเสียง", "type": 1},
    {"name": "quit", "description": "🔇 ให้ J.A.R.V.I.S. ออกจากห้องเสียง (เหมือน /leave)", "type": 1},
    {
        "name": "play",
        "description": "🎵 เปิดเพลงหรือเพิ่มเข้าคิว (ใส่ชื่อเพลงหรือลิงก์ YouTube ได้เลย)",
        "type": 1,
        "options": [{"name": "query", "description": "ชื่อเพลง, ศิลปิน, ลิงก์ YouTube หรือ Playlist", "type": 3, "required": True}],
    },
    {"name": "skip", "description": "⏭️ ข้ามเพลงปัจจุบันไปยังเพลงถัดไปในคิว", "type": 1},
    {"name": "pause", "description": "⏯️ พักเพลงชั่วคราว หรือเล่นเพลงต่อ", "type": 1},
    {"name": "stop", "description": "⏹️ หยุดเล่นเพลงและล้างคิวเพลงทั้งหมด", "type": 1},
    {"name": "queue", "description": "📜 แสดงเพลงที่กำลังเล่นและคิวเพลงทั้งหมด", "type": 1},
    {
        "name": "volume",
        "description": "🔊 ปรับความดังเสียงเพลง (10–150%)",
        "type": 1,
        "options": [{"name": "percent", "description": "ระดับเสียงเป็น % (ค่าเริ่มต้น 55)", "type": 4, "required": True, "min_value": 10, "max_value": 150}],
    },
    {
        "name": "vibe",
        "description": "🔥 [เฉพาะ SANIOR] สลับโหมดการคุยของ J.A.R.V.I.S. (ปากแซ่บ มึง/กู vs ผู้ดี Stark)",
        "type": 1,
        "default_member_permissions": "0",
        "options": [
            {
                "name": "mode",
                "description": "เลือกสไตล์การคุย",
                "type": 3,
                "required": True,
                "choices": [
                    {"name": "🔥 ปากแซ่บ เพื่อนซี้ (มึง/กู หยาบฮาๆ สไตล์ตี้เกม)", "value": "savage"},
                    {"name": "🎩 ผู้ดี Stark (สุภาพกวนๆ ปกติ)", "value": "classy"},
                ],
            }
        ],
    },
]

PUBLIC_COMMANDS: Set[str] = {"party", "pick", "poll", "sort", "trivia", "spy", "kira", "duel", "guesssong", "akinator", "pubg", "bet", "housecup", "matchscore", "recap", "wanted", "prophet", "translate", "say", "remind", "leaderboard", "clear", "join", "leave", "quit", "play", "skip", "pause", "stop", "queue", "volume"}
_RNG = random.SystemRandom()


# ==================== PURE HELPERS ====================

def load_dotenv_file(env_path: Path = DEFAULT_ENV_FILE) -> None:
    """
    Loads KEY=VALUE pairs into os.environ without overwriting existing vars.
    Cascades cleanly: cloud_bot/.env -> parent C:\\JARVIS\\.env -> Antigravity discord plugin .env.
    Never logs or reveals secret values.
    """
    candidates = [
        env_path,
        BASE_DIR.parent / ".env",
        Path.home() / ".gemini" / "config" / "plugins" / "discord" / ".env",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                key, val = k.strip(), v.strip().strip('"').strip("'")
                if key and val and not val.startswith("YOUR_"):
                    existing = (os.environ.get(key) or "").strip()
                    if not existing or existing.startswith("YOUR_"):
                        os.environ[key] = val
        except Exception as exc:
            logger.warning(f"[ENV] Could not read {path.name}: {exc}")


def parse_csv_items(raw: str, max_items: int = 20) -> List[str]:
    if not raw:
        return []
    seen: Set[str] = set()
    out: List[str] = []
    for p in re.split(r"[,|\n]+", raw):
        item = p.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            out.append(item[:80])
            if len(out) >= max_items:
                break
    return out


def match_jarvis_wake_prefix(content: str) -> Tuple[bool, str]:
    if not content:
        return False, ""
    en_pat = r"^(?:!?(?:jarvis|j\.?a\.?r\.?v\.?i\.?s\.?))(?:[\s,:!?]+|$)"
    m = re.match(en_pat, content, flags=re.IGNORECASE)
    if m:
        return True, content[m.end():].strip()
    th_pat = r"^(?:จราวิส|จาร์วิส|จาวิส|จารวิส|จาวิด)[\s,:!?]*"
    m = re.match(th_pat, content)
    if m:
        return True, content[m.end():].strip()
    return False, content


def extract_python_code(text: str) -> Optional[str]:
    if not text:
        return None
    s = text.strip()
    fence = re.search(r"```(?:python|py)?\s*\n([\s\S]*?)```", s, flags=re.IGNORECASE)
    if fence and fence.group(1).strip():
        return fence.group(1).strip()
    m = re.match(r"^(?:!run|!py|!sandbox)\s+([\s\S]+)$", s, flags=re.IGNORECASE)
    return m.group(1).strip() if m and m.group(1).strip() else None


def run_isolated_sandbox(code: str, timeout_sec: float = 5.0) -> Dict[str, Any]:
    if not code or len(code) > 4000:
        return {"ok": False, "blocked": True, "stdout": "", "stderr": "โค้ดว่างหรือยาวเกิน 4,000 ตัวอักษร", "duration_ms": 0}
    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return {"ok": False, "blocked": True, "stdout": "", "stderr": f"SyntaxError (บรรทัด {exc.lineno}): {exc.msg}", "duration_ms": 0}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in SANDBOX_BLOCKED_MODULES:
                    return {"ok": False, "blocked": True, "stdout": "", "stderr": f"Sandbox ไม่อนุญาต import '{a.name}'", "duration_ms": 0}
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] in SANDBOX_BLOCKED_MODULES:
                return {"ok": False, "blocked": True, "stdout": "", "stderr": f"Sandbox ไม่อนุญาต import จาก '{node.module}'", "duration_ms": 0}
        elif isinstance(node, ast.Call):
            fn = node.func.id if isinstance(node.func, ast.Name) else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
            if fn in SANDBOX_BLOCKED_CALLS:
                return {"ok": False, "blocked": True, "stdout": "", "stderr": f"Sandbox ไม่อนุญาตเรียก '{fn}()'", "duration_ms": 0}
        elif isinstance(node, (ast.Attribute, ast.Name)):
            nm = node.attr if isinstance(node, ast.Attribute) else node.id
            if nm.startswith("__") and nm.endswith("__"):
                return {"ok": False, "blocked": True, "stdout": "", "stderr": f"Sandbox บล็อก '{nm}'", "duration_ms": 0}
    start = time.monotonic()
    try:
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=timeout_sec, encoding="utf-8", errors="replace")
        return {"ok": p.returncode == 0, "blocked": False, "stdout": (p.stdout or "")[:1500], "stderr": (p.stderr or "")[:1000], "duration_ms": int((time.monotonic() - start) * 1000)}
    except subprocess.TimeoutExpired:
        return {"ok": False, "blocked": False, "stdout": "", "stderr": f"Timeout เกิน {timeout_sec:.0f} วินาที", "duration_ms": int((time.monotonic() - start) * 1000)}


def build_pick_embed(items_raw: str, mode: str = "one") -> Dict[str, Any]:
    items = parse_csv_items(items_raw, max_items=24)
    if len(items) < 2:
        return {"title": "🎲 ตัวเลือกน้อยเกินไป", "description": "กรุณาใส่อย่างน้อย 2 รายการคั่นด้วย `,` ครับ", "color": COLOR_AMBER}
    if (mode or "one").strip().lower() == "teams":
        s = list(items)
        _RNG.shuffle(s)
        mid = (len(s) + 1) // 2
        return {
            "title": "⚔️ ผลการสุ่มแบ่งทีม (Team Split)",
            "description": f"สุ่มจัดสรรสมาชิกทั้งหมด **{len(s)}** คนเรียบร้อยครับ",
            "color": COLOR_EMERALD,
            "fields": [
                {"name": f"🔵 ทีม A ({len(s[:mid])})", "value": "\n".join(f"• {x}" for x in s[:mid]), "inline": True},
                {"name": f"🔴 ทีม B ({len(s[mid:])})", "value": "\n".join(f"• {x}" for x in s[mid:]), "inline": True},
            ],
            "footer": {"text": "J.A.R.V.I.S. Cloud 24/7 • SANIOR’s 9¾"},
        }
    winner = _RNG.choice(items)
    return {"title": "🎲 ผลการสุ่มเลือก!", "description": f"ผู้ชนะรอบนี้คือ:\n\n🏆 **{winner}**\n\nจากตัวเลือก: " + ", ".join(f"`{x}`" for x in items), "color": COLOR_EMERALD, "footer": {"text": "J.A.R.V.I.S. Cloud 24/7"}}


def build_sorting_hat_prompt() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    embed = {
        "title": "🪄 พิธีคัดสรรบ้านฮอกวอตส์ (The Sorting Hat × J.A.R.V.I.S.)",
        "description": (
            "สวมหมวกคัดสรรแล้วเลือกบ้านที่สะท้อนตัวตนของคุณ — หรือกดปุ่ม **🎲 ให้หมวกสุ่มให้!**\n\n"
            "• 🦁 **Gryffindor** — กล้าหาญ บุกทะลวงไม่ถอย\n"
            "• 🐍 **Slytherin** — ทะเยอทะยาน วางหมากเหนือชั้น\n"
            "• 🦅 **Ravenclaw** — ตรรกะและสติปัญญาระดับ L × Stark\n"
            "• 🦡 **Hufflepuff** — ซื่อสัตย์ อึด ถึก รักพวกพ้อง"
        ),
        "color": COLOR_GOLD,
        "footer": {"text": "⚠️ เลือกได้เพียง 1 ครั้งเท่านั้น (ตัดสินใจให้ดีก่อนกด!) • ไม่กระทบยศ 🛡️ เพื่อนซี้ เดิมครับ"},
    }
    comps = [{"type": 1, "components": [
        {"type": 2, "style": 4, "label": "🦁 Gryffindor", "custom_id": "jarvis:sort:gryffindor"},
        {"type": 2, "style": 3, "label": "🐍 Slytherin", "custom_id": "jarvis:sort:slytherin"},
        {"type": 2, "style": 1, "label": "🦅 Ravenclaw", "custom_id": "jarvis:sort:ravenclaw"},
        {"type": 2, "style": 2, "label": "🦡 Hufflepuff", "custom_id": "jarvis:sort:hufflepuff"},
        {"type": 2, "style": 1, "label": "🎲 ให้หมวกสุ่มให้!", "custom_id": "jarvis:sort:random"},
    ]}]
    return embed, comps


def _progress_bar(pct: int, width: int = 10) -> str:
    filled = round((pct / 100.0) * width)
    return "█" * filled + "░" * (width - filled)


def split_discord_message(text: str, max_len: int = 1950) -> List[str]:
    if not text:
        return []
    if len(text) <= max_len:
        return [text]
    chunks, rem = [], text
    while len(rem) > max_len:
        cut = rem.rfind("\n", 0, max_len)
        if cut < max_len // 3:
            cut = rem.rfind(" ", 0, max_len)
        if cut < max_len // 3:
            cut = max_len
        chunks.append(rem[:cut].rstrip())
        rem = rem[cut:].lstrip()
    if rem:
        chunks.append(rem)
    return chunks


# ==================== UNIVERSAL LIVE AGENT TOOLS (READ-ONLY & SAFE) ====================

_HTTP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

_CALC_BIN_OPS: Dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_CALC_UNARY_OPS: Dict[type, Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_CALC_FUNCS: Dict[str, Any] = {
    "abs": abs, "round": round, "min": min, "max": max, "pow": pow,
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "log": math.log, "log10": math.log10, "log2": math.log2, "exp": math.exp,
    "floor": math.floor, "ceil": math.ceil, "degrees": math.degrees, "radians": math.radians,
    "factorial": lambda n: math.factorial(int(n)) if 0 <= int(n) <= 100 else (_ for _ in ()).throw(ValueError("factorial n must be 0..100")),
}
_CALC_CONSTS: Dict[str, float] = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _strip_html(raw: str) -> str:
    s = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", raw or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html_lib.unescape(s)).strip()


def _is_safe_public_url(url: str) -> Tuple[bool, str]:
    try:
        parsed = urllib.parse.urlparse((url or "").strip())
    except Exception:
        return False, "URL รูปแบบไม่ถูกต้อง"
    if parsed.scheme not in ("http", "https"):
        return False, "อนุญาตเฉพาะลิงก์ http:// หรือ https:// เท่านั้น"
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith((".local", ".internal")):
        return False, "ไม่อนุญาตเข้าถึงโฮสต์ภายในเครื่อง"
    try:
        infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except Exception:
        return False, f"ไม่สามารถแปลงชื่อโดเมน '{host}' ได้"
    for _, _, _, _, sockaddr in infos:
        try:
            ip = ipaddress.ip_address(sockaddr[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
                return False, "ไม่อนุญาตเข้าถึง IP เครือข่ายส่วนตัวหรือภายในเครื่อง"
        except ValueError:
            return False, "IP ปลายทางไม่ถูกต้อง"
    return True, ""


def _google_cse_search(query: str, max_results: int = 5) -> List[Tuple[str, str, str]]:
    """Queries official Google Custom Search JSON API when GOOGLE_SEARCH_API_KEY & GOOGLE_SEARCH_CX are configured."""
    api_key = (os.getenv("GOOGLE_SEARCH_API_KEY") or "").strip()
    cx = (os.getenv("GOOGLE_SEARCH_CX") or "").strip()
    if not api_key or not cx:
        return []
    try:
        r = requests.get(
            "https://www.googleapis.com/customsearch/v1",
            params={"key": api_key, "cx": cx, "q": query, "num": max(1, min(int(max_results), 10)), "hl": "th", "gl": "th"},
            timeout=6.0,
        )
        if not (200 <= r.status_code < 300):
            return []
        rows: List[Tuple[str, str, str]] = []
        for it in (r.json().get("items") or [])[:max_results]:
            t = str(it.get("title") or "").strip()
            s = str(it.get("snippet") or "").replace("\n", " ").strip()
            u = str(it.get("link") or "").strip()
            if t:
                rows.append((t, s, u))
        return rows
    except Exception as exc:
        logger.warning(f"[SEARCH] Google CSE error: {exc}")
        return []


def _ddgs_multi_search(query: str, max_results: int = 5) -> List[Tuple[str, str, str]]:
    """Searches Google first via `ddgs`, then supplements with Yahoo/Bing if fewer than 3 hits."""
    try:
        from ddgs import DDGS
    except ImportError:
        return []

    rows: List[Tuple[str, str, str]] = []
    seen_keys: Set[str] = set()
    has_thai = bool(re.search(r"[\u0E00-\u0E7F]", query))
    region = "th-th" if has_thai else "wt-wt"

    logging.getLogger("primp").setLevel(logging.WARNING)
    logging.getLogger("ddgs").setLevel(logging.WARNING)
    for backend in ("startpage", "yahoo", "auto"):
        if len(rows) >= min(max_results, 3):
            break
        try:
            hits = list(DDGS().text(query, region=region, backend=backend, max_results=max_results))
        except Exception:
            continue
        for h in hits:
            if not isinstance(h, dict):
                continue
            title = str(h.get("title") or "").strip()
            body = str(h.get("body") or "").replace("\n", " ").strip()
            href = str(h.get("href") or "").strip()
            dedupe_key = (href.split("?", 1)[0].lower() or title.lower())
            if not title or dedupe_key in seen_keys:
                continue
            seen_keys.add(dedupe_key)
            rows.append((title, body, href))
            if len(rows) >= max_results:
                break
    return rows


def _wiki_search_fallback(query: str, max_results: int = 3) -> List[Tuple[str, str, str]]:
    """Fast Thai/English Wikipedia Search API fallback for places, science, people, and general knowledge."""
    lang = "th" if re.search(r"[\u0E00-\u0E7F]", query) else "en"
    try:
        r = requests.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": max_results},
            headers={"User-Agent": _HTTP_UA},
            timeout=5.0,
        )
        if r.status_code != 200:
            return []
        rows: List[Tuple[str, str, str]] = []
        for it in ((r.json().get("query") or {}).get("search") or [])[:max_results]:
            t = str(it.get("title") or "").strip()
            s = _strip_html(str(it.get("snippet") or ""))
            u = f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(t.replace(' ', '_'))}" if t else ""
            if t:
                rows.append((f"{t} (Wikipedia)", s, u))
        return rows
    except Exception:
        return []


def tool_web_search(query: str, max_results: int = 5) -> str:
    q = (query or "").strip()[:200]
    if not q:
        return "กรุณาระบุคำค้นหา"

    rows: List[Tuple[str, str, str]] = []
    seen: Set[str] = set()

    def _extend(new_rows: List[Tuple[str, str, str]]) -> None:
        for t, s, u in new_rows:
            key = (u.split("?", 1)[0].lower() or t.lower())
            if not t or key in seen:
                continue
            seen.add(key)
            rows.append((t, s, u))
            if len(rows) >= max_results:
                break

    # 1. Official Google Custom Search JSON API (if configured in .env)
    _extend(_google_cse_search(q, max_results=max_results))
    # 2. Multi-engine live Google -> Yahoo -> Bing search via ddgs
    if len(rows) < max_results:
        _extend(_ddgs_multi_search(q, max_results=max_results))
    # 3. Wikipedia Thai/English knowledge fallback when web results are sparse
    if len(rows) < 2:
        _extend(_wiki_search_fallback(q, max_results=3))

    if rows:
        out: List[str] = []
        for i, (title, snip, url) in enumerate(rows[:max_results]):
            entry = f"{i + 1}. {title}"
            if snip:
                entry += f" — {snip[:240]}"
            if url.startswith("http"):
                entry += f" ({url})"
            out.append(entry)
        return "\n".join(out)

    # 4. Final fallback: Google News RSS
    gnews = tool_search_news(q, lang="th" if re.search(r"[\u0E00-\u0E7F]", q) else "en", max_results=max_results)
    if gnews and not gnews.startswith(("ไม่พบ", "ดึงข่าว")):
        return gnews
    return "ไม่พบผลลัพธ์จาก Google/เว็บสำหรับคำค้นนี้"


def tool_search_news(topic: str, lang: str = "th", max_results: int = 5) -> str:
    q = (topic or "").strip()[:160]
    if not q:
        return "กรุณาระบุหัวข้อข่าว"
    is_en = (lang or "th").strip().lower().startswith("en")
    params = {"q": q, "hl": "en-US" if is_en else "th", "gl": "US" if is_en else "TH", "ceid": "US:en" if is_en else "TH:th"}
    try:
        r = requests.get("https://news.google.com/rss/search", params=params, headers={"User-Agent": _HTTP_UA}, timeout=6.0)
        if r.status_code != 200:
            return f"ดึงข่าวไม่สำเร็จ (HTTP {r.status_code})"
        items = re.findall(r"<item>.*?<title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", r.text, flags=re.S)
        out: List[str] = []
        for i, (t, pub) in enumerate(items[:max_results]):
            clean_t = html_lib.unescape(re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", t)).strip()
            clean_pub = html_lib.unescape(pub).strip()[:25]
            if clean_t:
                out.append(f"{i + 1}. {clean_t} [{clean_pub}]")
        return "\n".join(out) if out else "ไม่พบข่าวล่าสุดสำหรับหัวข้อนี้"
    except Exception as exc:
        return f"ดึงข่าวผิดพลาด: {exc}"


def tool_get_weather(city: str = "Bangkok") -> str:
    raw = (city or "Bangkok").strip()[:80]
    th_aliases = {
        "กรุงเทพ": "Bangkok", "กทม": "Bangkok", "เชียงใหม่": "Chiang Mai", "ภูเก็ต": "Phuket",
        "ขอนแก่น": "Khon Kaen", "พัทยา": "Pattaya", "ชลบุรี": "Chonburi", "หาดใหญ่": "Hat Yai",
        "โคราช": "Nakhon Ratchasima", "โตเกียว": "Tokyo", "ลอนดอน": "London", "สิงคโปร์": "Singapore",
        "โซล": "Seoul", "นิวยอร์ก": "New York", "โอซาก้า": "Osaka",
    }
    q_city = th_aliases.get(raw, raw)
    ow_key = (os.getenv("OPENWEATHER_API_KEY") or "").strip()
    if ow_key:
        try:
            r = requests.get(
                "https://api.openweathermap.org/data/2.5/weather",
                params={"q": q_city, "appid": ow_key, "units": "metric", "lang": "th"},
                timeout=4.0,
            )
            if r.status_code == 200:
                d = r.json()
                main = d.get("main") or {}
                w = (d.get("weather") or [{}])[0]
                wind = (d.get("wind") or {}).get("speed", 0)
                return (
                    f"สภาพอากาศ {d.get('name', q_city)}: {main.get('temp')}°C (รู้สึกเหมือน {main.get('feels_like')}°C), "
                    f"ความชื้น {main.get('humidity')}%, ลม {wind} m/s, ท้องฟ้า: {w.get('description', '-')}"
                )
        except Exception:
            pass
    try:
        r = requests.get(f"https://wttr.in/{urllib.parse.quote(q_city)}?format=j1", timeout=4.0)
        if r.status_code == 200:
            cur = (r.json().get("current_condition") or [{}])[0]
            desc = ((cur.get("weatherDesc") or [{}])[0]).get("value", "-")
            return (
                f"สภาพอากาศ {q_city}: {cur.get('temp_C')}°C (รู้สึกเหมือน {cur.get('FeelsLikeC')}°C), "
                f"ความชื้น {cur.get('humidity')}%, สภาพอากาศ: {desc}"
            )
    except Exception:
        pass
    return f"ไม่สามารถดึงสภาพอากาศของ '{raw}' ได้ในขณะนี้"


def tool_get_market_prices(asset: str) -> str:
    raw = (asset or "").strip()
    low = raw.lower()
    notes: List[str] = []

    # 1. Thai Gold Association
    if any(k in low for k in ("ทอง", "gold", "xau")):
        try:
            r = requests.get("https://api.chnwt.dev/thai-gold-api/latest", timeout=5.0)
            if r.status_code == 200:
                resp = r.json().get("response") or {}
                price = resp.get("price") or {}
                bar = price.get("gold_bar") or {}
                orn = price.get("gold") or {}
                chg = (price.get("change") or {}).get("compare_previous", "")
                notes.append(
                    f"ราคาทองสมาคมฯ ({resp.get('update_date', '')} {resp.get('update_time', '')}): "
                    f"ทองคำแท่ง รับซื้อ {bar.get('buy', '-')} / ขายออก {bar.get('sell', '-')} บาท | "
                    f"ทองรูปพรรณ รับซื้อ {orn.get('buy', '-')} / ขายออก {orn.get('sell', '-')} บาท (เปลี่ยนแปลง {chg})"
                )
        except Exception:
            pass

    # 2. Crypto via CoinGecko
    coin_map = {
        "bitcoin": "bitcoin", "btc": "bitcoin", "บิทคอยน์": "bitcoin",
        "ethereum": "ethereum", "eth": "ethereum", "solana": "solana", "sol": "solana",
        "doge": "dogecoin", "dogecoin": "dogecoin", "bnb": "binancecoin",
        "xrp": "ripple", "ada": "cardano", "ton": "the-open-network", "usdt": "tether",
        "crypto": "bitcoin,ethereum,solana", "คริปโต": "bitcoin,ethereum,solana",
    }
    coins: List[str] = []
    for k, slug in coin_map.items():
        if k in low:
            for s in slug.split(","):
                if s not in coins:
                    coins.append(s)
    if coins:
        try:
            r = requests.get(
                "https://api.coingecko.com/api/v3/simple/price",
                params={"ids": ",".join(coins[:4]), "vs_currencies": "usd,thb", "include_24hr_change": "true"},
                timeout=4.0,
            )
            if r.status_code == 200:
                pdata = r.json()
                parts = []
                for c, v in pdata.items():
                    if isinstance(v, dict):
                        chg = v.get("usd_24h_change")
                        chg_s = f" ({chg:+.2f}%)" if isinstance(chg, (int, float)) else ""
                        parts.append(f"{c.upper()}: ${v.get('usd', 0):,.2f} (~{v.get('thb', 0):,.0f} บาท){chg_s}")
                if parts:
                    notes.append("คริปโตสด: " + " | ".join(parts))
        except Exception:
            pass

    # 3. Foreign Exchange (USD/JPY/EUR/GBP/CNY/KRW/SGD -> THB)
    fx_keys = ("ค่าเงิน", "อัตราแลกเปลี่ยน", "ดอลลาร์", "เยน", "ยูโร", "ปอนด์", "หยวน", "วอน", "fx", "usd", "jpy", "eur", "gbp", "cny", "krw", "sgd", "thb")
    if any(k in low for k in fx_keys):
        try:
            r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=4.0)
            if r.status_code == 200:
                rates = r.json().get("rates") or {}
                thb = rates.get("THB")
                if thb:
                    fx_parts = [f"1 USD ≈ {thb:.2f} บาท"]
                    for cur_code, unit in (("JPY", 100), ("EUR", 1), ("GBP", 1), ("CNY", 1), ("KRW", 1000), ("SGD", 1)):
                        if rates.get(cur_code):
                            val = (thb / rates[cur_code]) * unit
                            fx_parts.append(f"{unit} {cur_code} ≈ {val:.2f} บาท")
                    notes.append("อัตราแลกเปลี่ยนสด: " + " | ".join(fx_parts))
        except Exception:
            pass

    if notes:
        return "\n".join(notes)
    return tool_web_search(f"{raw} price today", max_results=4)


def tool_search_youtube(query: str, max_results: int = 3) -> str:
    q = (query or "").strip()[:160]
    if not q:
        return "กรุณาระบุคำค้นหา YouTube"
    yt_key = (os.getenv("YOUTUBE_API_KEY") or "").strip()
    if yt_key:
        try:
            r = requests.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={"part": "snippet", "q": q, "type": "video", "maxResults": max_results, "key": yt_key},
                timeout=5.0,
            )
            if r.status_code == 200:
                items = r.json().get("items") or []
                lines = []
                for i, it in enumerate(items[:max_results]):
                    vid = (it.get("id") or {}).get("videoId", "")
                    sn = it.get("snippet") or {}
                    title = html_lib.unescape(sn.get("title", ""))
                    ch = html_lib.unescape(sn.get("channelTitle", ""))
                    if vid and title:
                        lines.append(f"{i + 1}. {title} (ช่อง: {ch}) — https://youtu.be/{vid}")
                if lines:
                    return "\n".join(lines)
        except Exception:
            pass
    return tool_web_search(f"site:youtube.com {q}", max_results=max_results)


def tool_wikipedia_lookup(topic: str, lang: str = "th") -> str:
    q = (topic or "").strip()[:120]
    if not q:
        return "กรุณาระบุหัวข้อ"
    langs = ["en", "th"] if (lang or "th").strip().lower().startswith("en") else ["th", "en"]
    for lg in langs:
        try:
            r = requests.get(
                f"https://{lg}.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": q, "format": "json", "srlimit": 1},
                headers={"User-Agent": "JARVISCloudBot/2.0"},
                timeout=4.0,
            )
            hits = (r.json().get("query") or {}).get("search") or [] if r.status_code == 200 else []
            if not hits:
                continue
            title = hits[0].get("title", "")
            r2 = requests.get(
                f"https://{lg}.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}",
                headers={"User-Agent": "JARVISCloudBot/2.0"},
                timeout=4.0,
            )
            if r2.status_code == 200:
                data = r2.json()
                extract = (data.get("extract") or "").strip()
                page_url = ((data.get("content_urls") or {}).get("desktop") or {}).get("page", "")
                if extract:
                    return f"[{data.get('title', title)}] {extract[:1000]}" + (f" ({page_url})" if page_url else "")
        except Exception:
            continue
    return f"ไม่พบข้อมูลใน Wikipedia สำหรับ '{q}'"


def tool_read_webpage(url: str) -> str:
    ok, reason = _is_safe_public_url(url)
    if not ok:
        return f"ไม่สามารถอ่านลิงก์ได้: {reason}"
    try:
        r = requests.get(url.strip(), headers={"User-Agent": _HTTP_UA}, timeout=6.0, stream=True)
        if not (200 <= r.status_code < 300):
            return f"เปิดหน้าเว็บไม่สำเร็จ (HTTP {r.status_code})"
        chunks: List[bytes] = []
        total = 0
        for chunk in r.iter_content(chunk_size=16384):
            chunks.append(chunk)
            total += len(chunk)
            if total >= 300_000:
                break
        raw_html = b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")
        m_title = re.search(r"(?is)<title[^>]*>(.*?)</title>", raw_html)
        title = _strip_html(m_title.group(1)) if m_title else ""
        body = _strip_html(raw_html)[:2800]
        return (f"หัวข้อ: {title}\n" if title else "") + (body or "(ไม่มีข้อความที่อ่านได้)")
    except Exception as exc:
        return f"อ่านหน้าเว็บไม่สำเร็จ: {exc}"


def tool_calculate(expression: str) -> str:
    expr = (expression or "").strip()[:200]
    if not expr:
        return "กรุณาระบุนิพจน์คณิตศาสตร์"
    expr = expr.replace("^", "**")

    def _eval(node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name) and node.id in _CALC_CONSTS:
            return _CALC_CONSTS[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _CALC_UNARY_OPS:
            return _CALC_UNARY_OPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _CALC_BIN_OPS:
            left, right = _eval(node.left), _eval(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("เลขชี้กำลังใหญ่เกินไป (สูงสุด 1000)")
            return _CALC_BIN_OPS[type(node.op)](left, right)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _CALC_FUNCS:
            args = [_eval(a) for a in node.args]
            return _CALC_FUNCS[node.func.id](*args)
        raise ValueError("นิพจน์มีคำสั่งที่ไม่อนุญาต")

    try:
        tree = ast.parse(expr, mode="eval")
        val = _eval(tree)
        if isinstance(val, float) and val.is_integer() and abs(val) < 1e15:
            return f"{expr} = {int(val):,}"
        return f"{expr} = {val}"
    except Exception as exc:
        return f"คำนวณไม่ได้: {exc}"


CLOUD_AGENT_TOOLS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_server_info",
            "description": "Fetch live, up-to-the-second Discord server stats: total members, live online count (humans + bots), member names, who is currently in Voice Channels, Hogwarts House distribution, active game parties, polls, and Trivia leaderboard.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember_user_info",
            "description": "Permanently save the current speaker's preferred nickname/title (e.g. 'จักรพรรดิแห่งดวงดาวสีน้ำเงิน') or a short personal fact they asked you to remember across restarts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "nickname": {"type": "string", "description": "Preferred nickname or title the user asked to be called"},
                    "fact": {"type": "string", "description": "Optional short fact the user asked you to remember about them"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Search live Google Search (plus Yahoo/Bing/Wikipedia/Google News fallback) for ANY current facts, places, opening hours, sports results, game release dates, stock prices, movie info, guides, tech news, Thai lottery, lyrics, or anything you are not 100% certain about.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "Search query in Thai or English"}}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_news",
            "description": "Fetch the latest breaking news headlines from Google News RSS in Thai ('th') or English ('en').",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "News topic or keyword"},
                    "lang": {"type": "string", "enum": ["th", "en"], "description": "Language of news, default 'th'"},
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get live current weather, temperature, humidity, and sky condition for any city worldwide.",
            "parameters": {"type": "object", "properties": {"city": {"type": "string", "description": "City name e.g. Bangkok, Chiang Mai, Tokyo, London"}}, "required": ["city"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_market_prices",
            "description": "Get live prices for Thai Gold (ทองคำแท่ง/ทองรูปพรรณ), Cryptocurrencies (BTC/ETH/SOL/etc. in USD & THB), Foreign Exchange rates (USD/JPY/EUR/etc. to THB), or stock tickers.",
            "parameters": {"type": "object", "properties": {"asset": {"type": "string", "description": "Asset name e.g. 'ทอง', 'bitcoin', 'USD THB', 'NVDA'"}}, "required": ["asset"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_youtube",
            "description": "Search YouTube videos and return clickable video links with titles and channels.",
            "parameters": {"type": "object", "properties": {"query": {"type": "string", "description": "Video search query"}}, "required": ["query"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "wikipedia_lookup",
            "description": "Look up concise encyclopedia summaries on Thai or English Wikipedia for science, history, anime, movies, or biographies.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic": {"type": "string", "description": "Topic name"},
                    "lang": {"type": "string", "enum": ["th", "en"], "description": "Preferred language, default 'th'"},
                },
                "required": ["topic"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_webpage",
            "description": "Fetch and read text from a public http/https URL when the user shares a link and asks to summarize or inspect it.",
            "parameters": {"type": "object", "properties": {"url": {"type": "string", "description": "Full public http:// or https:// URL"}}, "required": ["url"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": "Safely evaluate mathematical or scientific calculations (arithmetic, powers, sqrt, trig, log, factorial).",
            "parameters": {"type": "object", "properties": {"expression": {"type": "string", "description": "Math expression e.g. '2**32 / 1024**2' or 'sqrt(144) * 3.14'"}}, "required": ["expression"]},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_recent_chat",
            "description": "Read the last N messages from the CURRENT Discord channel to summarize or recap what people were just talking about.",
            "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "description": "Number of recent messages (5-25), default 15"}}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_chat_history",
            "description": "Search the permanent local archive of ALL past chat messages in the CURRENT Discord channel by keyword (or leave query empty to get recent archived history).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Keyword or person's name to search in past chat logs (optional)"},
                    "limit": {"type": "integer", "description": "Max matching messages to return (1-25), default 12"},
                },
            },
        },
    },
]


def execute_builtin_cloud_tool(name: str, args: Dict[str, Any]) -> str:
    fn = (name or "").strip()
    a = args if isinstance(args, dict) else {}
    if fn == "web_search":
        return tool_web_search(str(a.get("query") or ""))
    if fn == "search_news":
        return tool_search_news(str(a.get("topic") or ""), str(a.get("lang") or "th"))
    if fn == "get_weather":
        return tool_get_weather(str(a.get("city") or "Bangkok"))
    if fn == "get_market_prices":
        return tool_get_market_prices(str(a.get("asset") or ""))
    if fn == "search_youtube":
        return tool_search_youtube(str(a.get("query") or ""))
    if fn == "wikipedia_lookup":
        return tool_wikipedia_lookup(str(a.get("topic") or ""), str(a.get("lang") or "th"))
    if fn == "read_webpage":
        return tool_read_webpage(str(a.get("url") or ""))
    if fn == "calculate":
        return tool_calculate(str(a.get("expression") or ""))
    return f"ไม่รู้จักเครื่องมือ '{fn}'"


# ==================== PURE HTTP CLOUD LLM (GROQ AGENTIC -> GEMINI) ====================

_LLM_HTTP_SESSION = requests.Session()


def _call_gemini_text(
    messages: List[Dict[str, Any]],
    timeout: float = 20.0,
    temperature: Optional[float] = None,
    prefer_flash_first: bool = False,
    max_output_tokens: int = 900,
) -> Optional[str]:
    """Direct Gemini text call helper shared by prefer_gemini and Groq-fallback paths."""
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_key:
        return None
    env_gem = (os.getenv("GEMINI_MODEL") or "").strip()
    ordered = (
        ("gemini-2.5-flash", env_gem, "gemini-3.5-flash", "gemini-3.5-flash-lite")
        if prefer_flash_first
        else ("gemini-2.5-flash", env_gem, "gemini-3.5-flash-lite", "gemini-3.5-flash")
    )
    gem_candidates: List[str] = []
    for gm in ordered:
        if gm and gm not in gem_candidates:
            gem_candidates.append(gm)
    sys_parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    contents = [
        {"role": "model" if m.get("role") == "assistant" else "user", "parts": [{"text": str(m.get("content") or "")}]}
        for m in messages if m.get("role") in ("user", "assistant")
    ]
    for gem_model in gem_candidates:
        payload: Dict[str, Any] = {"contents": contents}
        if sys_parts:
            payload["system_instruction"] = {"parts": [{"text": "\n".join(sys_parts)}]}
        gen_cfg: Dict[str, Any] = {"maxOutputTokens": max(64, int(max_output_tokens))}
        if temperature is not None:
            gen_cfg["temperature"] = float(temperature)
        if "2.5" in gem_model:
            gen_cfg["thinkingConfig"] = {"thinkingBudget": 0}
        payload["generationConfig"] = gen_cfg
        try:
            resp = _LLM_HTTP_SESSION.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{gem_model}:generateContent",
                params={"key": gemini_key},
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                parts = (((resp.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                text = "".join(p.get("text", "") for p in parts).strip()
                if text:
                    return text
            else:
                logger.warning(f"[LLM] Gemini {gem_model} HTTP {resp.status_code}: {resp.text[:160]}")
        except Exception as exc:
            logger.warning(f"[LLM] Gemini {gem_model} error: {exc}")
    return None


def call_cloud_llm(
    messages: List[Dict[str, Any]],
    timeout: float = 20.0,
    tools: Optional[List[Dict[str, Any]]] = None,
    tool_executor: Optional[Callable[[str, Dict[str, Any]], str]] = None,
    max_rounds: int = 3,
    model_override: Optional[str] = None,
    temperature: Optional[float] = None,
    prefer_gemini: bool = False,
) -> str:
    if prefer_gemini and not (tools and tool_executor):
        gem_first = _call_gemini_text(messages, timeout=timeout, temperature=temperature, prefer_flash_first=True)
        if gem_first:
            return gem_first

    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if groq_key:
        primary_model = (model_override or os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b").strip()
        if primary_model.lower().startswith("llama-3.3"):
            primary_model = "openai/gpt-oss-120b"
        fallback_models = [primary_model]
        for fb in ("openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"):
            if fb not in fallback_models:
                fallback_models.append(fb)

        use_tools = bool(tools and tool_executor)
        eff_temp = 0.78 if temperature is None else float(temperature)
        for model in fallback_models:
            working_msgs: List[Dict[str, Any]] = [dict(m) for m in messages]
            use_effort = model.startswith("openai/gpt-oss")
            rate_limited_or_failed = False
            try:
                for round_idx in range(max(1, max_rounds + 1)):
                    allow_tools_now = use_tools and (round_idx < max_rounds)
                    payload: Dict[str, Any] = {
                        "model": model,
                        "messages": working_msgs,
                        "temperature": eff_temp,
                        "max_tokens": 1200,
                    }
                    if use_effort:
                        payload["reasoning_effort"] = "low" if model_override else "medium"
                    if allow_tools_now:
                        payload["tools"] = tools
                        payload["tool_choice"] = "auto"

                    resp = requests.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                        json=payload,
                        timeout=timeout,
                    )
                    if resp.status_code == 400 and use_effort and "reasoning_effort" in resp.text:
                        use_effort = False
                        payload.pop("reasoning_effort", None)
                        resp = requests.post(
                            "https://api.groq.com/openai/v1/chat/completions",
                            headers={"Authorization": f"Bearer {groq_key}", "Content-Type": "application/json"},
                            json=payload,
                            timeout=timeout,
                        )
                    if resp.status_code == 429 or resp.status_code >= 500:
                        logger.warning(f"[LLM] Groq {model} HTTP {resp.status_code} -> switching fallback model")
                        rate_limited_or_failed = True
                        break
                    if not (200 <= resp.status_code < 300):
                        logger.warning(f"[LLM] Groq {model} HTTP {resp.status_code}: {resp.text[:180]}")
                        rate_limited_or_failed = True
                        break

                    msg = ((resp.json().get("choices") or [{}])[0].get("message") or {})
                    tool_calls = msg.get("tool_calls") or []
                    if allow_tools_now and tool_calls and tool_executor:
                        working_msgs.append({
                            "role": "assistant",
                            "content": msg.get("content") or "",
                            "tool_calls": tool_calls,
                        })
                        for tc in tool_calls[:4]:
                            fn_info = tc.get("function") or {}
                            tname = str(fn_info.get("name") or "")
                            raw_args = fn_info.get("arguments") or "{}"
                            try:
                                parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                            except Exception:
                                parsed_args = {}
                            logger.info(f"[TOOL] Calling {tname}({str(parsed_args)[:100]})")
                            try:
                                tresult = str(tool_executor(tname, parsed_args) or "")[:2500]
                            except Exception as texc:
                                tresult = f"Tool error: {texc}"
                            working_msgs.append({
                                "role": "tool",
                                "tool_call_id": str(tc.get("id") or f"call_{round_idx}"),
                                "name": tname,
                                "content": tresult,
                            })
                        continue

                    text = (msg.get("content") or "").strip()
                    if text:
                        return text
                    rate_limited_or_failed = True
                    break
            except Exception as exc:
                logger.warning(f"[LLM] Groq {model} error: {exc}")
                rate_limited_or_failed = True
            if not rate_limited_or_failed:
                break

    gem_fb = _call_gemini_text(messages, timeout=timeout, temperature=temperature, prefer_flash_first=prefer_gemini)
    if gem_fb:
        return gem_fb

    return "ขออภัยครับ ระบบประมวลผลกำลังพักสายตาอยู่ชั่วคราว ลองทักมาใหม่สักครู่นะครับ"


_IMAGE_EXT_MIME: Dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}
_ALLOWED_IMAGE_MIMES: Set[str] = {"image/png", "image/jpeg", "image/webp", "image/gif"}


def _collect_images_from_attachments(att_list: Any, max_images: int = 3) -> List[Tuple[str, str]]:
    items: List[Tuple[str, str]] = []
    for a in (att_list or []):
        if not isinstance(a, dict):
            continue
        url = str(a.get("url") or "").strip()
        if not url:
            continue
        ok_url, _ = _is_safe_public_url(url)
        if not ok_url:
            continue
        ctype = str(a.get("content_type") or "").split(";", 1)[0].strip().lower()
        if ctype == "image/jpg":
            ctype = "image/jpeg"
        if ctype not in _ALLOWED_IMAGE_MIMES:
            fname = str(a.get("filename") or url.split("?", 1)[0]).lower()
            ctype = next((m for ext, m in _IMAGE_EXT_MIME.items() if fname.endswith(ext)), "")
        if ctype in _ALLOWED_IMAGE_MIMES:
            items.append((url, ctype))
            if len(items) >= max_images:
                break
    return items


def extract_discord_image_attachments(msg: Dict[str, Any], max_images: int = 3) -> List[Tuple[str, str]]:
    """Extracts up to `max_images` safe public image `(url, mime)` pairs from a message or its replied message."""
    items = _collect_images_from_attachments(msg.get("attachments"), max_images=max_images)
    if not items and isinstance(msg.get("referenced_message"), dict):
        items = _collect_images_from_attachments(msg["referenced_message"].get("attachments"), max_images=max_images)
    return items


def _download_images_as_inline_parts(image_items: List[Tuple[str, str]], max_bytes: int = 8 * 1024 * 1024) -> List[Dict[str, Any]]:
    parts: List[Dict[str, Any]] = []
    for url, mime in image_items[:3]:
        ok_url, _ = _is_safe_public_url(url)
        if not ok_url:
            continue
        try:
            r = requests.get(url, timeout=10.0, headers={"User-Agent": "JARVIS-CloudBot/1.0"})
            if not (200 <= r.status_code < 300) or not r.content or len(r.content) > max_bytes:
                continue
            resp_ct = str(r.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if resp_ct == "image/jpg":
                resp_ct = "image/jpeg"
            final_mime = resp_ct if resp_ct in _ALLOWED_IMAGE_MIMES else mime
            parts.append({
                "inlineData": {
                    "mimeType": final_mime,
                    "data": base64.b64encode(r.content).decode("ascii"),
                }
            })
        except Exception as exc:
            logger.warning(f"[VISION] Image download failed: {exc}")
    return parts


def call_cloud_vision_llm(
    messages: List[Dict[str, Any]],
    image_items: List[Tuple[str, str]],
    timeout: float = 15.0,
) -> str:
    """Analyzes Discord images alongside chat context using Gemini multimodal Flash models."""
    gemini_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not gemini_key:
        return "ตอนนี้ยังไม่ได้ตั้งค่า `GEMINI_API_KEY` สำหรับดูรูปครับ"

    inline_parts = _download_images_as_inline_parts(image_items)
    if not inline_parts:
        return "ขออภัยครับ ดาวน์โหลดรูปภาพจาก Discord ไม่สำเร็จ หรือไฟล์มีขนาดใหญ่เกิน 8 MB ครับ"

    sys_parts = [str(m.get("content") or "") for m in messages if m.get("role") == "system"]
    contents: List[Dict[str, Any]] = []
    non_sys = [m for m in messages if m.get("role") in ("user", "assistant")]
    for idx, m in enumerate(non_sys):
        role = "model" if m.get("role") == "assistant" else "user"
        parts: List[Dict[str, Any]] = [{"text": str(m.get("content") or "")}]
        if idx == len(non_sys) - 1 and role == "user":
            parts.extend(inline_parts)
        contents.append({"role": role, "parts": parts})

    payload: Dict[str, Any] = {
        "contents": contents,
        "generationConfig": {"temperature": 0.7, "maxOutputTokens": 900},
    }
    if sys_parts:
        payload["system_instruction"] = {"parts": [{"text": "\n".join(sys_parts)}]}

    env_vm = (os.getenv("GEMINI_VISION_MODEL") or "").strip()
    candidates: List[str] = []
    for vm in (env_vm, "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash"):
        if vm and vm not in candidates:
            candidates.append(vm)

    for model in candidates:
        try:
            resp = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": gemini_key},
                headers={"Content-Type": "application/json"},
                json=payload,
                timeout=timeout,
            )
            if 200 <= resp.status_code < 300:
                out_parts = (((resp.json().get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
                text = "".join(p.get("text", "") for p in out_parts).strip()
                if text:
                    logger.info(f"[VISION] Analyzed {len(inline_parts)} image(s) via {model}")
                    return text
            else:
                logger.warning(f"[VISION] Gemini {model} HTTP {resp.status_code}: {resp.text[:160]}")
        except Exception as exc:
            logger.warning(f"[VISION] Gemini {model} error: {exc}")

    return "ขออภัยครับ ระบบวิเคราะห์ภาพกำลังหนาแน่นชั่วคราว ลองส่งใหม่อีกครั้งนะครับ"


# ==================== MAIN ALL-IN-ONE CLOUD BOT ====================

class JarvisCloudBot:
    """Standalone 24/7 J.A.R.V.I.S. Cloud Bot serving both Founder Private Zone & Friend Common Room."""

    def __init__(
        self,
        token: Optional[str] = None,
        llm_fn: Optional[Callable[[List[Dict[str, str]]], str]] = None,
        data_path: Optional[Path] = None,
        vision_fn: Optional[Callable[[List[Dict[str, Any]], List[Tuple[str, str]]], str]] = None,
    ):
        self._explicit_token = token
        self._token = ""
        self._llm_fn = llm_fn or call_cloud_llm
        self._vision_fn = vision_fn or call_cloud_vision_llm
        self._data_path = data_path or DEFAULT_DATA_FILE
        self._chat_logs_dir = (self._data_path.parent / "chat_logs") if data_path else DEFAULT_CHAT_LOGS_DIR
        self._friend_names_path: Path = (
            (self._data_path.parent / "friend_names.json")
            if data_path
            else (Path(__file__).resolve().parent / "friend_names.json")
        )
        self._friend_names_mtime: float = -1.0
        self._friend_names_meta: Dict[str, Dict[str, str]] = {}

        self._bot_user_id: Optional[str] = None
        self._application_id: Optional[str] = None
        self._bot_username: str = "J.A.R.V.I.S."
        self._owner_ids: Set[str] = set()
        self._auto_role_id: str = ""
        self._welcome_channel_id: str = ""
        self._started_at: float = time.time()

        self._lock = threading.RLock()
        self._chat_log_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="jarvis_cloud_worker")

        # Channel & Role Maps
        self._role_to_channel: Dict[str, str] = {}
        self._channel_to_role: Dict[str, str] = {}
        self._channel_names: Dict[str, str] = {}
        self._private_channel_ids: Set[str] = set()
        self._house_role_ids: Dict[str, str] = {}
        self._guild_snapshots: Dict[str, Dict[str, Any]] = {}
        self._member_names: Dict[str, str] = {}
        self._voice_states: Dict[str, Dict[str, str]] = {}  # guild_id -> {user_id: voice_channel_id}
        self._voice_joined_at: Dict[Tuple[str, str], float] = {}  # (guild_id, user_id) -> monotonic/epoch ts

        # Interactive & Persistent States
        self._parties: Dict[str, Dict[str, Any]] = {}
        self._polls: Dict[str, Dict[str, Any]] = {}
        self._trivias: Dict[str, Dict[str, Any]] = {}
        self._used_trivia_next: Set[str] = set()
        self._recent_trivia_qs: Dict[str, Deque[str]] = {}
        self._user_houses: Dict[str, str] = {}
        self._user_memories: Dict[str, Dict[str, Any]] = {}
        self._scores: Dict[str, Dict[str, Any]] = {}
        self._voice_stats: Dict[str, Dict[str, Any]] = {}  # uid -> {"name": str, "seconds": float, "sessions": int}
        self._reminders_data: List[Dict[str, Any]] = []
        self._vibe_mode: str = "classy"  # Persisted in state.json: "savage" (ปากแซ่บเกรียนๆ) | "classy" (ผู้ดี Stark)
        self._founder_history: Dict[str, Deque[Dict[str, str]]] = {}
        self._friend_history: Dict[str, Deque[Dict[str, str]]] = {}

        # Friend Rate-Limit & Wake-Ping Streak
        self._cooldown_sec: float = 20.0
        self._daily_limit: int = 100
        self._user_last_chat_ts: Dict[str, float] = {}
        self._wake_ping_state: Dict[str, Dict[str, Any]] = {}
        self._quota_date: str = datetime.date.today().isoformat()
        self._quota_used_today: int = 0

        # Gateway Resume, Voice Add-on & Metrics
        self._session_id: Optional[str] = None
        self._resume_gateway_url: Optional[str] = None
        self._last_seq: Optional[int] = None
        self._gateway_ws: Any = None
        self._gateway_loop: Optional[asyncio.AbstractEventLoop] = None
        self._voice_mgr: Any = JarvisCloudVoiceManager(self) if JarvisCloudVoiceManager is not None else None
        self._games_mgr: Any = JarvisCloudGamesManager(self) if JarvisCloudGamesManager is not None else None
        self._stark_mgr: Any = JarvisStarkTechManager(self) if JarvisStarkTechManager is not None else None
        self._metrics: Dict[str, int] = {"founder_replies": 0, "friend_replies": 0, "interactions": 0, "auto_roles": 0}

    def configure(self, config: Optional[Dict[str, Any]] = None) -> bool:
        cfg = config or {}
        load_dotenv_file()
        tok = (cfg.get("token") or self._explicit_token or os.getenv("DISCORD_TOKEN") or "").strip().strip('"').strip("'")
        if tok.lower().startswith("bot "):
            tok = tok[4:].strip()
        if not tok or tok == "YOUR_DISCORD_BOT_TOKEN_HERE":
            logger.error("[JARVIS-CLOUD] DISCORD_TOKEN is not configured in .env")
            return False
        self._token = tok
        raw_owners = str(cfg.get("owner_ids") if "owner_ids" in cfg else os.getenv("DISCORD_OWNER_USER_ID", ""))
        self._owner_ids = {x.strip() for x in raw_owners.split(",") if x.strip()}
        self._auto_role_id = (cfg.get("auto_role_id") or os.getenv("DISCORD_AUTO_ROLE_ID") or "").strip()
        self._welcome_channel_id = (cfg.get("welcome_channel_id") or os.getenv("DISCORD_WELCOME_CHANNEL_ID") or "").strip()
        self._cooldown_sec = float(cfg.get("friend_cooldown_sec", os.getenv("FRIEND_COOLDOWN_SEC", "20")))
        self._daily_limit = int(cfg.get("friend_daily_limit", os.getenv("FRIEND_DAILY_LIMIT", "100")))
        if cfg.get("data_path"):
            self._data_path = Path(cfg["data_path"])
            self._chat_logs_dir = self._data_path.parent / "chat_logs"
            if not cfg.get("friend_names_path"):
                self._friend_names_path = self._data_path.parent / "friend_names.json"
        if cfg.get("friend_names_path"):
            self._friend_names_path = Path(cfg["friend_names_path"])
        self._load_state()
        self._load_friend_names(force=True)
        # Pre-warm 2 starter /guesssong tracks at real bot startup so the very first /guesssong starts fast!
        if (
            self._games_mgr is not None
            and hasattr(self._games_mgr, "prewarm_quiz_tracks")
            and self._token
            and not self._token.startswith("fake")
            and self._llm_fn is call_cloud_llm
        ):
            self._games_mgr.prewarm_quiz_tracks(genre="mix", count=2)
        return True

    def shutdown(self) -> None:
        self._stop_event.set()
        if self._voice_mgr is not None:
            try:
                self._voice_mgr.shutdown()
            except Exception as exc:
                logger.warning(f"[VOICE] Shutdown warning: {exc}")
        if self._games_mgr is not None:
            try:
                self._games_mgr.shutdown()
            except Exception:
                pass
        self._executor.shutdown(wait=False)
        logger.info("[JARVIS-CLOUD] Shut down cleanly.")

    def _is_owner(self, user_id: str) -> bool:
        return (not self._owner_ids) or (str(user_id) in self._owner_ids)

    # ==================== PERSISTENCE ====================

    def _load_state(self) -> None:
        if not self._data_path.exists():
            return
        try:
            raw = json.loads(self._data_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                with self._lock:
                    if isinstance(raw.get("user_houses"), dict):
                        self._user_houses = {str(k): str(v) for k, v in raw["user_houses"].items()}
                    if isinstance(raw.get("user_memories"), dict):
                        self._user_memories = {str(k): dict(v) for k, v in raw["user_memories"].items() if isinstance(v, dict)}
                    if isinstance(raw.get("scores"), dict):
                        self._scores = dict(raw["scores"])
                    if isinstance(raw.get("voice_stats"), dict):
                        self._voice_stats = {
                            str(k): dict(v) for k, v in raw["voice_stats"].items() if isinstance(v, dict)
                        }
                    if isinstance(raw.get("founder_history"), dict):
                        self._founder_history = {
                            str(cid): deque(turns[-10:], maxlen=10)
                            for cid, turns in raw["founder_history"].items()
                            if isinstance(turns, list)
                        }
                    if isinstance(raw.get("friend_history"), dict):
                        self._friend_history = {
                            str(cid): deque(turns[-10:], maxlen=10)
                            for cid, turns in raw["friend_history"].items()
                            if isinstance(turns, list)
                        }
                    if isinstance(raw.get("reminders"), list):
                        self._reminders_data = [r for r in raw["reminders"] if isinstance(r, dict)]
                    # Always boot cleanly in classy (ผู้ดี Stark) mode; owner toggles savage live per session.
                    self._vibe_mode = "classy"
            if self._games_mgr is not None and self._reminders_data and hasattr(self._games_mgr, "load_and_reschedule_reminders"):
                self._games_mgr.load_and_reschedule_reminders(self._reminders_data)
        except Exception as exc:
            logger.warning(f"[JARVIS-CLOUD] State load warning: {exc}")

    def _save_state_unlocked(self) -> None:
        try:
            self._data_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._data_path.with_suffix(".json.tmp")
            payload = {
                "user_houses": dict(self._user_houses),
                "user_memories": dict(self._user_memories),
                "scores": dict(self._scores),
                "voice_stats": dict(self._voice_stats),
                "reminders": list(self._reminders_data)[-40:],
                "vibe_mode": self._vibe_mode,
                "founder_history": {cid: list(dq)[-10:] for cid, dq in list(self._founder_history.items())[-20:]},
                "friend_history": {cid: list(dq)[-10:] for cid, dq in list(self._friend_history.items())[-20:]},
                "updated_at": time.time(),
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(self._data_path))
        except Exception as exc:
            logger.warning(f"[JARVIS-CLOUD] State save warning: {exc}")

    def _load_friend_names(self, force: bool = False) -> None:
        path = self._friend_names_path
        if not path.exists():
            return
        try:
            mtime = path.stat().st_mtime
            with self._lock:
                if not force and mtime == self._friend_names_mtime:
                    return
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    return
                friends = raw.get("friends") if isinstance(raw.get("friends"), dict) else raw
                if not isinstance(friends, dict):
                    return
                for uid_k, val in friends.items():
                    uid_s = str(uid_k).strip()
                    if not uid_s or uid_s.startswith("_"):
                        continue
                    if isinstance(val, dict):
                        nick = re.sub(r"[\r\n`]", "", str(val.get("nickname") or "")).strip()[:60]
                        uname = str(val.get("discord_username") or "").strip()
                    else:
                        nick = re.sub(r"[\r\n`]", "", str(val or "")).strip()[:60]
                        uname = ""
                    meta = self._friend_names_meta.setdefault(uid_s, {})
                    if uname:
                        meta["discord_username"] = uname
                    if nick:
                        entry = self._user_memories.setdefault(uid_s, {"nickname": "", "facts": []})
                        entry["nickname"] = nick
                    elif not force and uid_s in self._user_memories:
                        self._user_memories[uid_s]["nickname"] = ""
                self._friend_names_mtime = mtime
        except Exception as exc:
            logger.warning(f"[JARVIS-CLOUD] friend_names.json load warning: {exc}")

    def _save_friend_names_unlocked(self) -> None:
        path = self._friend_names_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            existing_friends: Dict[str, Any] = {}
            comment = (
                "ใส่ชื่อเล่นหรือคำเรียกเพื่อนที่ต้องการให้ J.A.R.V.I.S. เรียกในช่อง 'nickname' ได้เลยครับ "
                "(บันทึกแล้วบอทจะใช้ชื่อใหม่ทันทีโดยไม่ต้องรีสตาร์ท และถ้าเพื่อนพูดหรือพิมพ์ขอเปลี่ยนชื่อกับ J.A.R.V.I.S. ระบบจะอัปเดตไฟล์นี้ให้อัตโนมัติ)"
            )
            if path.exists():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        if raw.get("_comment"):
                            comment = str(raw["_comment"])
                        if isinstance(raw.get("friends"), dict):
                            existing_friends = dict(raw["friends"])
                except Exception:
                    pass

            for uid_s, mem in self._user_memories.items():
                if uid_s in self._owner_ids:
                    continue
                nick = str((mem or {}).get("nickname") or "").strip()
                prev = existing_friends.get(uid_s) if isinstance(existing_friends.get(uid_s), dict) else {}
                uname = str(
                    prev.get("discord_username")
                    or (self._friend_names_meta.get(uid_s) or {}).get("discord_username")
                    or self._member_names.get(uid_s)
                    or ""
                ).strip()
                if nick or uid_s in existing_friends:
                    existing_friends[uid_s] = {
                        "discord_username": uname,
                        "nickname": nick,
                    }

            payload = {"_comment": comment, "friends": existing_friends}
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(path))
            self._friend_names_mtime = path.stat().st_mtime
        except Exception as exc:
            logger.warning(f"[JARVIS-CLOUD] friend_names.json save warning: {exc}")

    def _get_preferred_name(self, user_id: str, fallback_name: str) -> str:
        self._load_friend_names()
        with self._lock:
            nick = str((self._user_memories.get(str(user_id)) or {}).get("nickname") or "").strip()
        return nick or fallback_name

    def _safe_channel_slug(self, channel_id: str) -> str:
        with self._lock:
            raw_name = self._channel_names.get(str(channel_id), "")
        cleaned = re.sub(r'[\\/:*?"<>|│\r\n]+', "-", raw_name).strip(" -.")
        return f"{cleaned[:40]}_{channel_id}" if cleaned else f"channel_{channel_id}"

    def _append_chat_archive(
        self,
        channel_id: str,
        author_id: str,
        author_name: str,
        content: str,
        is_bot: bool = False,
        attachments: Optional[List[str]] = None,
    ) -> None:
        cid = str(channel_id or "").strip()
        text = (content or "").strip()
        att_list = [str(u) for u in (attachments or []) if u]
        if not cid or (not text and not att_list):
            return
        bkk = datetime.timezone(datetime.timedelta(hours=7))
        ts_str = datetime.datetime.now(bkk).strftime("%Y-%m-%d %H:%M:%S")
        safe_author = re.sub(r"[\r\n]+", " ", str(author_name or "User")).strip()[:50]
        full_text = text + ((" [แนบไฟล์: " + ", ".join(att_list) + "]") if att_list else "")
        slug = self._safe_channel_slug(cid)
        record = {
            "ts": round(time.time(), 3),
            "time": ts_str,
            "channel_id": cid,
            "author_id": str(author_id or ""),
            "author": safe_author,
            "bot": bool(is_bot),
            "content": full_text[:2000],
        }
        try:
            with self._chat_log_lock:
                self._chat_logs_dir.mkdir(parents=True, exist_ok=True)
                jsonl_dir = self._chat_logs_dir / "jsonl"
                jsonl_dir.mkdir(parents=True, exist_ok=True)
                txt_path = self._chat_logs_dir / f"{slug}.txt"
                with txt_path.open("a", encoding="utf-8") as fp:
                    fp.write(f"[{ts_str}] {safe_author}: {full_text}\n")
                jsonl_path = jsonl_dir / f"{cid}.jsonl"
                with jsonl_path.open("a", encoding="utf-8") as fp:
                    fp.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as exc:
            logger.warning(f"[CHAT-ARCHIVE] Write warning: {exc}")

    def _search_chat_archive(self, channel_id: str, query: str = "", limit: int = 12) -> str:
        cid = str(channel_id or "").strip()
        if not cid:
            return "ไม่พบรหัสห้องสำหรับค้นประวัติแชท"
        jsonl_path = self._chat_logs_dir / "jsonl" / f"{cid}.jsonl"
        if not jsonl_path.exists():
            return "ยังไม่มีประวัติแชทที่บันทึกไว้ในห้องนี้"
        q = (query or "").strip().lower()
        lim = max(1, min(int(limit or 12), 25))
        matches: List[str] = []
        try:
            with self._chat_log_lock:
                lines = jsonl_path.read_text(encoding="utf-8", errors="replace").splitlines()
            for raw in lines[-2000:]:
                try:
                    rec = json.loads(raw)
                except Exception:
                    continue
                author = str(rec.get("author") or "User")
                content = str(rec.get("content") or "")
                tstr = str(rec.get("time") or "")
                if not q or q in content.lower() or q in author.lower():
                    matches.append(f"[{tstr}] {author}: {content[:200]}")
        except Exception as exc:
            return f"อ่านคลังประวัติแชทผิดพลาด: {exc}"
        if not matches:
            return f"ไม่พบข้อความที่มีคำว่า '{query}' ในคลังประวัติแชทของห้องนี้"
        return "\n".join(matches[-lim:])

    def _prune(self, store: Dict[str, Dict[str, Any]], max_items: int = 50) -> None:
        if len(store) <= max_items:
            return
        for k, _ in sorted(store.items(), key=lambda kv: kv[1].get("created_at", 0.0))[: len(store) - max_items]:
            store.pop(k, None)

    # ==================== REST API ====================

    def _rest(self, method: str, endpoint: str, payload: Optional[Any] = None, timeout: float = 15.0, max_retries: int = 2) -> Optional[Any]:
        if not self._token:
            return None
        headers = {"Authorization": f"Bot {self._token}", "User-Agent": DISCORD_USER_AGENT, "Content-Type": "application/json"}
        for attempt in range(max_retries + 1):
            try:
                resp = requests.request(method=method.upper(), url=f"{DISCORD_API_BASE}{endpoint}", headers=headers, json=payload, timeout=timeout)
                if resp.status_code == 429 and attempt < max_retries and not self._stop_event.is_set():
                    delay = 1.0
                    try:
                        delay = float(resp.json().get("retry_after", delay))
                    except Exception:
                        pass
                    self._stop_event.wait(timeout=max(0.1, min(delay, 5.0)))
                    continue
                if resp.status_code == 204:
                    return {"ok": True}
                if 200 <= resp.status_code < 300:
                    return resp.json() if resp.content else {"ok": True}
                logger.error(f"[REST] HTTP {resp.status_code} {method} {endpoint}: {resp.text[:180]}")
                return None
            except Exception as exc:
                logger.error(f"[REST] {method} {endpoint} failed: {exc}")
                return None
        return None

    def send_message(
        self,
        channel_id: str,
        content: str = "",
        reply_to: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Dict[str, Any]]:
        chunks = split_discord_message(content) if content else [""]
        last = None
        for idx, ch in enumerate(chunks):
            payload: Dict[str, Any] = {}
            if ch:
                payload["content"] = ch
            if idx == 0 and reply_to:
                payload["message_reference"] = {"message_id": str(reply_to), "fail_if_not_exists": False}
            if idx == len(chunks) - 1 and embed:
                payload["embeds"] = [embed]
            if idx == len(chunks) - 1 and components:
                payload["components"] = components
            if payload:
                last = self._rest("POST", f"/channels/{channel_id}/messages", payload=payload)
        if content and last is not None:
            self._append_chat_archive(
                channel_id=str(channel_id),
                author_id=str(self._bot_user_id or "bot"),
                author_name=self._bot_username,
                content=content,
                is_bot=True,
            )
        return last

    def respond_interaction(self, int_id: str, int_token: str, response_type: int = 4, content: Optional[str] = None, embed: Optional[Dict[str, Any]] = None, components: Optional[List[Dict[str, Any]]] = None, ephemeral: bool = False) -> bool:
        data: Dict[str, Any] = {}
        if content is not None:
            data["content"] = content[:1950]
        if embed is not None:
            data["embeds"] = [embed]
        if components is not None:
            data["components"] = components
        if ephemeral:
            data["flags"] = 64
        payload: Dict[str, Any] = {"type": response_type}
        if data or response_type in (4, 7):
            payload["data"] = data
        return self._rest("POST", f"/interactions/{int_id}/{int_token}/callback", payload=payload) is not None

    def edit_interaction_response(
        self,
        int_token: str,
        content: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
    ) -> bool:
        app_id = self._application_id or self._bot_user_id
        if not app_id or not int_token:
            return False
        payload: Dict[str, Any] = {}
        if content is not None:
            payload["content"] = content[:1950]
        if embed is not None:
            payload["embeds"] = [embed]
        if components is not None:
            payload["components"] = components
        return self._rest("PATCH", f"/webhooks/{app_id}/{int_token}/messages/@original", payload=payload) is not None

    def edit_interaction_response_with_file(
        self,
        int_token: str,
        file_bytes: bytes,
        filename: str,
        content: Optional[str] = None,
        embed: Optional[Dict[str, Any]] = None,
        components: Optional[List[Dict[str, Any]]] = None,
        mime_type: str = "image/png",
    ) -> bool:
        """Uploads a binary PNG/MP3 attachment alongside an Embed in a deferred interaction response."""
        app_id = self._application_id or self._bot_user_id
        if not self._token or not app_id or not int_token or not file_bytes:
            return False
        payload: Dict[str, Any] = {
            "attachments": [{"id": 0, "filename": filename}],
        }
        if content is not None:
            payload["content"] = content[:1950]
        if embed is not None:
            payload["embeds"] = [embed]
        if components is not None:
            payload["components"] = components
        headers = {"Authorization": f"Bot {self._token}", "User-Agent": DISCORD_USER_AGENT}
        try:
            resp = requests.request(
                method="PATCH",
                url=f"{DISCORD_API_BASE}/webhooks/{app_id}/{int_token}/messages/@original",
                headers=headers,
                data={"payload_json": json.dumps(payload, ensure_ascii=False)},
                files={"files[0]": (filename, file_bytes, mime_type)},
                timeout=20.0,
            )
            if 200 <= resp.status_code < 300:
                return True
            logger.error(f"[REST-FILE] HTTP {resp.status_code}: {resp.text[:180]}")
        except Exception as exc:
            logger.error(f"[REST-FILE] Upload failed: {exc}")
        return False

    async def send_voice_state_update(self, guild_id: str, channel_id: Optional[str], self_mute: bool = False, self_deaf: bool = False) -> None:
        ws = self._gateway_ws
        if ws is None:
            raise RuntimeError("Gateway websocket is not connected")
        payload = {
            "op": 4,
            "d": {
                "guild_id": str(guild_id),
                "channel_id": str(channel_id) if channel_id else None,
                "self_mute": bool(self_mute),
                "self_deaf": bool(self_deaf),
            },
        }
        await ws.send(json.dumps(payload))

    def clear_channel_messages(self, channel_id: str, limit: int = 100, keep_bot_embeds: Optional[bool] = None) -> int:
        msgs = self._rest("GET", f"/channels/{channel_id}/messages?limit={max(1, min(limit, 100))}")
        if not isinstance(msgs, list):
            return 0
        with self._lock:
            crole = self._channel_to_role.get(str(channel_id), "")
        # Protect permanent guide/sorting/invite/announcement embeds by default; clear game/music/trivia embeds in hangout & normal rooms!
        protected_roles = {"welcome", "sorting_hat", "invite", "announce"}
        should_keep_bot_embeds = (crole in protected_roles) if keep_bot_embeds is None else bool(keep_bot_embeds)
        now_sec, recent, older = time.time(), [], []
        for m in msgs:
            mid = str(m.get("id") or "")
            if not mid or m.get("pinned"):
                continue
            if should_keep_bot_embeds and (m.get("author") or {}).get("bot") and (m.get("embeds") or []):
                continue
            try:
                created = ((int(mid) >> 22) + 1420070400000) / 1000.0
                (recent if (now_sec - created) < (14 * 86400 - 60) else older).append(mid)
            except Exception:
                recent.append(mid)
        deleted = 0
        if len(recent) >= 2:
            if self._rest("POST", f"/channels/{channel_id}/messages/bulk-delete", payload={"messages": recent[:100]}):
                deleted += len(recent[:100])
        elif len(recent) == 1:
            if self._rest("DELETE", f"/channels/{channel_id}/messages/{recent[0]}"):
                deleted += 1
        for oid in older:
            if self._stop_event.is_set():
                break
            if self._rest("DELETE", f"/channels/{channel_id}/messages/{oid}"):
                deleted += 1
            self._stop_event.wait(timeout=0.35)
        return deleted

    # ==================== AUTO-SYNC GUILD METADATA ====================

    def sync_guild_metadata(self, guild_id: str, channels: Optional[List[Dict[str, Any]]] = None, roles: Optional[List[Dict[str, Any]]] = None) -> None:
        ch_list = channels if channels is not None else (self._rest("GET", f"/guilds/{guild_id}/channels") or [])
        role_list = roles if roles is not None else (self._rest("GET", f"/guilds/{guild_id}/roles") or [])
        priv_cats: Set[str] = set()
        if isinstance(ch_list, list):
            for ch in ch_list:
                if ch.get("type") == 4 and any(t in str(ch.get("name") or "").lower() for t in PRIVATE_CAT_TOKENS):
                    priv_cats.add(str(ch.get("id") or ""))
            with self._lock:
                for ch in ch_list:
                    cid = str(ch.get("id") or "")
                    raw_name = str(ch.get("name") or "")
                    nm = raw_name.lower()
                    if not cid:
                        continue
                    self._channel_names[cid] = raw_name
                    if str(ch.get("parent_id") or "") in priv_cats or "🔒" in nm:
                        self._private_channel_ids.add(cid)
                    if ch.get("type") in (0, 5):
                        for rname, toks in CHANNEL_ROLE_TOKENS.items():
                            if any(t in nm for t in toks):
                                self._role_to_channel[rname] = cid
                                self._channel_to_role[cid] = rname
                                if rname in PRIVATE_ROLES:
                                    self._private_channel_ids.add(cid)
                                break
        if isinstance(role_list, list):
            with self._lock:
                for r in role_list:
                    rid, rname = str(r.get("id") or ""), str(r.get("name") or "").lower()
                    if not rid:
                        continue
                    if not self._auto_role_id and "เพื่อนซี้" in rname:
                        self._auto_role_id = rid
                    for hk, hi in HOGWARTS_HOUSES.items():
                        if hi["role_token"] in rname:
                            self._house_role_ids[hk] = rid

        # Cache live server member counts & names for real-time server awareness
        if channels is None and roles is None:
            self._refresh_guild_snapshot(guild_id)

    def _refresh_guild_snapshot(self, guild_id: str) -> None:
        if not guild_id:
            return
        snap: Dict[str, Any] = {"updated_at": time.time(), "name": "SANIOR’s 9¾", "total": 0, "humans": 0, "bots": 0, "online": None, "member_names": []}
        ginfo = self._rest("GET", f"/guilds/{guild_id}?with_counts=true")
        if isinstance(ginfo, dict):
            snap["name"] = str(ginfo.get("name") or snap["name"])
            if ginfo.get("approximate_member_count") is not None:
                snap["total"] = int(ginfo["approximate_member_count"])
            if ginfo.get("approximate_presence_count") is not None:
                snap["online"] = int(ginfo["approximate_presence_count"])
        members = self._rest("GET", f"/guilds/{guild_id}/members?limit=100")
        if isinstance(members, list) and members:
            humans = [m for m in members if not (m.get("user") or {}).get("bot")]
            bots = [m for m in members if (m.get("user") or {}).get("bot")]
            snap["total"] = len(members)
            snap["humans"] = len(humans)
            snap["bots"] = len(bots)
            id_to_name: Dict[str, str] = {}
            for m in humans:
                u = m.get("user") or {}
                uid = str(u.get("id") or "")
                disp = str(m.get("nick") or u.get("global_name") or u.get("username") or "").strip()
                if uid and disp:
                    id_to_name[uid] = disp
            snap["member_names"] = list(id_to_name.values())[:25]
            with self._lock:
                self._member_names.update(id_to_name)
        with self._lock:
            self._guild_snapshots[str(guild_id)] = snap

    @staticmethod
    def _format_stay_duration(seconds: float) -> str:
        sec = max(0, int(round(seconds)))
        hrs, rem = divmod(sec, 3600)
        mins, secs = divmod(rem, 60)
        if hrs > 0:
            return f"{hrs} ชม. {mins} นาที {secs} วิ"
        if mins > 0:
            return f"{mins} นาที {secs} วิ"
        return f"{secs} วินาที"

    def handle_voice_state_update(self, event_data: Dict[str, Any], announce_log: bool = True) -> None:
        gid = str(event_data.get("guild_id") or "")
        uid = str(event_data.get("user_id") or "")
        vchan = event_data.get("channel_id")
        if not gid or not uid:
            return
        member = event_data.get("member") or {}
        u = member.get("user") or {}
        if u.get("bot") or uid == str(self._bot_user_id or ""):
            return
        raw_disp = str(member.get("nick") or u.get("global_name") or u.get("username") or "").strip()
        new_vc = str(vchan) if vchan else None
        now_ts = time.time()

        with self._lock:
            if raw_disp:
                self._member_names[uid] = raw_disp
            g_voice = self._voice_states.setdefault(gid, {})
            old_vc = g_voice.get(uid)
            if old_vc == new_vc:
                # Ignore mute/deafen/stream state toggles inside the same voice channel
                return
            if new_vc:
                g_voice[uid] = new_vc
            else:
                g_voice.pop(uid, None)

            prev_joined = self._voice_joined_at.get((gid, uid))
            if new_vc:
                self._voice_joined_at[(gid, uid)] = now_ts
            else:
                self._voice_joined_at.pop((gid, uid), None)

            log_cid = self._role_to_channel.get("voice_logs") if announce_log else None
            old_name = self._channel_names.get(old_vc or "", "") if old_vc else ""
            new_name = self._channel_names.get(new_vc or "", "") if new_vc else ""

            # Accumulate Voice XP / Hours when leaving or switching out of a non-AFK voice channel
            if old_vc and prev_joined:
                is_afk = ("afk" in old_name.lower()) or ("ห้องพัก" in old_name)
                elapsed_s = max(0.0, min(now_ts - prev_joined, 86400.0))
                if not is_afk and elapsed_s >= 1.0:
                    pref_nm = self._get_preferred_name(uid, raw_disp or self._member_names.get(uid, f"User-{uid[-4:]}"))
                    vs_e = self._voice_stats.setdefault(uid, {"name": pref_nm, "seconds": 0.0, "sessions": 0})
                    old_total_s = float(vs_e.get("seconds", 0.0))
                    new_total_s = old_total_s + elapsed_s
                    vs_e["name"] = pref_nm
                    vs_e["seconds"] = round(new_total_s, 1)
                    if not new_vc:
                        vs_e["sessions"] = int(vs_e.get("sessions", 0)) + 1
                    # +2 Leaderboard points for every full 10 minutes (600s) spent in non-AFK voice
                    gained_chunks = int(new_total_s // 600) - int(old_total_s // 600)
                    if gained_chunks > 0:
                        sc = self._scores.setdefault(uid, {"name": pref_nm, "points": 0, "correct": 0})
                        sc["name"] = pref_nm
                        sc["points"] = int(sc.get("points", 0)) + (gained_chunks * 2)
                    self._save_state_unlocked()

        if not announce_log or not log_cid:
            return

        disp = self._get_preferred_name(uid, raw_disp or f"User-{uid[-4:]}")
        bkk = datetime.timezone(datetime.timedelta(hours=7))
        dt_bkk = datetime.datetime.fromtimestamp(now_ts, bkk)
        clock_str = dt_bkk.strftime("%H:%M:%S น.")
        date_str = dt_bkk.strftime("%d/%m/%Y")
        epoch_int = int(now_ts)
        stayed_str = self._format_stay_duration(now_ts - prev_joined) if prev_joined else ""

        if not old_vc and new_vc:
            color = 0x10B981
            title = "🟢 เข้าห้องเสียง"
            vdesc = f"<@{uid}> (**{disp}**) เข้าห้อง <#{new_vc}>" + (f" (`{new_name}`)" if new_name else "")
            desc = f"{vdesc}\n🕒 เวลา: **`{clock_str}`** (<t:{epoch_int}:R>)"
        elif old_vc and new_vc:
            color = COLOR_GOLD
            title = "🔀 ย้ายห้องเสียง"
            vdesc = f"<@{uid}> (**{disp}**) ย้ายจาก <#{old_vc}> ➔ <#{new_vc}>"
            stay_note = f"\n⏱️ อยู่ห้องเดิม: `{stayed_str}`" if stayed_str else ""
            desc = f"{vdesc}\n🕒 เวลา: **`{clock_str}`** (<t:{epoch_int}:R>){stay_note}"
        else:
            color = 0xEF4444
            title = "🔴 ออกจากห้องเสียง"
            vdesc = f"<@{uid}> (**{disp}**) ออกจากห้อง <#{old_vc}>" + (f" (`{old_name}`)" if old_name else "")
            stay_note = f"\n⏱️ อยู่ในห้องรวม: `{stayed_str}`" if stayed_str else ""
            desc = f"{vdesc}\n🕒 เวลา: **`{clock_str}`** (<t:{epoch_int}:R>){stay_note}"

        embed: Dict[str, Any] = {
            "title": title,
            "description": desc,
            "color": color,
            "footer": {"text": f"Voice Activity Tracker • {date_str} {clock_str} (UTC+7)"},
        }
        av_hash = str(u.get("avatar") or "").strip()
        if av_hash:
            embed["thumbnail"] = {"url": f"https://cdn.discordapp.com/avatars/{uid}/{av_hash}.png?size=128"}
        self._executor.submit(self.send_message, log_cid, embed=embed)

    def build_housecup_payload(self, guild_id: Optional[str] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Builds the Hogwarts House Cup standings + live Voice Lounge hours leaderboard."""
        now_ts = time.time()
        with self._lock:
            houses_map = dict(self._user_houses)
            scores_map = {k: dict(v) for k, v in self._scores.items()}
            vstats_map = {k: dict(v) for k, v in self._voice_stats.items()}
            active_voice = {g: dict(m) for g, m in self._voice_states.items()}
            joined_map = dict(self._voice_joined_at)
            chan_names = dict(self._channel_names)

        # Merge live ongoing non-AFK voice session time so standings are real-time
        live_uids: Set[str] = set()
        total_sec_by_uid: Dict[str, float] = {uid: float(st.get("seconds", 0.0)) for uid, st in vstats_map.items()}
        for gid_k, u_vc_map in active_voice.items():
            if guild_id and str(gid_k) != str(guild_id):
                continue
            for uid, vc_id in u_vc_map.items():
                cname = chan_names.get(str(vc_id), "")
                if "afk" in cname.lower() or "ห้องพัก" in cname:
                    continue
                live_uids.add(uid)
                j_ts = joined_map.get((gid_k, uid))
                if j_ts:
                    total_sec_by_uid[uid] = total_sec_by_uid.get(uid, 0.0) + max(0.0, min(now_ts - j_ts, 86400.0))

        # Compute House Cup totals across all 4 Hogwarts Houses
        house_rows: List[Dict[str, Any]] = []
        for hkey, hinfo in HOGWARTS_HOUSES.items():
            members = [uid for uid, hk in houses_map.items() if hk == hkey]
            game_pts = sum(int((scores_map.get(uid) or {}).get("points", 0)) for uid in members)
            voice_sec = sum(total_sec_by_uid.get(uid, 0.0) for uid in members)
            voice_bonus = int(voice_sec // 300)  # +1 House Cup point per 5 minutes in voice
            total_pts = game_pts + voice_bonus
            house_rows.append({
                "key": hkey,
                "name": hinfo["name"],
                "color": hinfo["color"],
                "members": len(members),
                "game_pts": game_pts,
                "voice_bonus": voice_bonus,
                "voice_sec": voice_sec,
                "total": total_pts,
            })
        house_rows.sort(key=lambda r: (-r["total"], -r["voice_sec"], r["key"]))

        cup_lines: List[str] = []
        medals = ("👑", "🥈", "🥉", "4️⃣")
        for idx, hr in enumerate(house_rows):
            v_txt = self._format_stay_duration(hr["voice_sec"]) if hr["voice_sec"] >= 60 else "0 นาที"
            cup_lines.append(
                f"{medals[idx]} **{hr['name']}** — **`{hr['total']}` แต้ม**\n"
                f"└ สมาชิก `{hr['members']}` คน • เกม `{hr['game_pts']}` + ห้องเสียง `{hr['voice_bonus']}` *(รวม `{v_txt}`)*"
            )

        # Top 5 Voice Lounge regular members
        voice_rank = sorted(
            [(uid, sec) for uid, sec in total_sec_by_uid.items() if sec >= 1.0],
            key=lambda kv: -kv[1],
        )[:5]
        if voice_rank:
            v_lines = []
            for i, (uid, sec) in enumerate(voice_rank, 1):
                fallback_nm = str((vstats_map.get(uid) or {}).get("name") or (scores_map.get(uid) or {}).get("name") or uid)
                disp = self._get_preferred_name(uid, fallback_nm)
                live_dot = " 🟢" if uid in live_uids else ""
                v_lines.append(f"`#{i}` <@{uid}> (**{disp}**){live_dot} — `{self._format_stay_duration(sec)}`")
            voice_block = "\n".join(v_lines)
        else:
            voice_block = "*(ยังไม่มีสถิติห้องเสียง — เข้าห้องเสียงคุยกับเพื่อนเพื่อสะสมเวลาและแต้มบ้านได้เลย!)*"

        top_color = house_rows[0]["color"] if house_rows and house_rows[0]["total"] > 0 else COLOR_GOLD
        embed = {
            "title": "🏆 Hogwarts House Cup & Voice Lounge Hall of Fame",
            "description": (
                "**🏰 อันดับถ้วยบ้านฮอกวอตส์ (แต้มเกม + โบนัสสิงห้องเสียง):**\n"
                + "\n".join(cup_lines)
                + "\n\n**🎙️ ทำเนียบสายสิงห้องเสียง (ไม่นับห้อง AFK):**\n"
                + voice_block
            ),
            "color": top_color,
            "footer": {"text": "ยังไม่มีบ้าน? พิมพ์ /sort หรือกดเลือกที่ 🎩┃เลือกบ้านฮอกวอตส์ • สิงห้องเสียงรับ +2 แต้มทุก 10 นาที!"},
        }
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 2, "label": "🔄 รีเฟรชถ้วยบ้าน", "custom_id": "jarvis:housecup:refresh"},
                {"type": 2, "style": 1, "label": "🏆 อันดับแต้มเดี่ยว", "custom_id": "jarvis:leaderboard"},
            ],
        }]
        return embed, comps

    def _format_thai_clock(self) -> str:
        bkk = datetime.timezone(datetime.timedelta(hours=7))
        now = datetime.datetime.now(bkk)
        days = ("จันทร์", "อังคาร", "พุธ", "พฤหัสบดี", "ศุกร์", "เสาร์", "อาทิตย์")
        months = ("ม.ค.", "ก.พ.", "มี.ค.", "เม.ย.", "พ.ค.", "มิ.ย.", "ก.ค.", "ส.ค.", "ก.ย.", "ต.ค.", "พ.ย.", "ธ.ค.")
        return f"วัน{days[now.weekday()]}ที่ {now.day} {months[now.month - 1]} {now.year} เวลา {now.strftime('%H:%M')} น. (ไทย)"

    def _fetch_recent_chat_context(self, channel_id: str, query_text: str) -> str:
        low = (query_text or "").lower()
        triggers = ("สรุป", "คุยอะไรกัน", "คุยเรื่องอะไร", "ข้างบน", "เมื่อกี้", "ย้อนหลัง", "ล่าสุดคุย", "recent", "summary", "recap")
        if not any(t in low for t in triggers):
            return ""
        msgs = self._rest("GET", f"/channels/{channel_id}/messages?limit=15")
        if not isinstance(msgs, list) or not msgs:
            return ""
        lines: List[str] = []
        for m in reversed(msgs):
            content = (m.get("content") or "").strip()
            if not content:
                continue
            author = m.get("author") or {}
            aname = str(author.get("global_name") or author.get("username") or "User")
            lines.append(f"- {aname}: {content[:160]}")
        if not lines:
            return ""
        return "\n[แชทล่าสุดในห้องนี้ (สำหรับสรุป)]:\n" + "\n".join(lines[-12:]) + "\n"

    def _fetch_live_world_context(self, query_text: str) -> str:
        low = (query_text or "").lower()
        notes: List[str] = []

        # 1. Live Weather (wttr.in — free, zero key)
        if any(k in low for k in ("อากาศ", "อุณหภูมิ", "ฝนตก", "ฝนจะตก", "พยากรณ์", "ร้อนมั้ย", "หนาวมั้ย", "weather")):
            city_map = {
                "เชียงใหม่": "Chiang+Mai", "ภูเก็ต": "Phuket", "ขอนแก่น": "Khon+Kaen",
                "พัทยา": "Pattaya", "ชลบุรี": "Chonburi", "หาดใหญ่": "Hat+Yai",
                "โคราช": "Nakhon+Ratchasima", "โตเกียว": "Tokyo", "ลอนดอน": "London",
                "สิงคโปร์": "Singapore", "กรุงเทพ": "Bangkok", "กทม": "Bangkok",
            }
            city = "Bangkok"
            for k, v in city_map.items():
                if k in low:
                    city = v
                    break
            try:
                r = requests.get(f"https://wttr.in/{city}?format=j1", timeout=3.0)
                if r.status_code == 200:
                    cur = (r.json().get("current_condition") or [{}])[0]
                    temp = cur.get("temp_C")
                    feels = cur.get("FeelsLikeC")
                    hum = cur.get("humidity")
                    desc = ((cur.get("weatherDesc") or [{}])[0]).get("value", "")
                    if temp is not None:
                        notes.append(f"อากาศสด ({city.replace('+', ' ')}): {temp}°C (รู้สึกเหมือน {feels}°C), ความชื้น {hum}%, สภาพอากาศ: {desc}")
            except Exception:
                pass

        # 2. Live Crypto Prices (CoinGecko — free, zero key)
        coin_map = {"bitcoin": "bitcoin", "btc": "bitcoin", "บิทคอยน์": "bitcoin", "ethereum": "ethereum", "eth": "ethereum", "solana": "solana", "sol": "solana", "doge": "dogecoin", "คริปโต": "bitcoin,ethereum"}
        matched_coins: List[str] = []
        for k, cid_slug in coin_map.items():
            if k in low:
                for slug in cid_slug.split(","):
                    if slug not in matched_coins:
                        matched_coins.append(slug)
        if matched_coins:
            try:
                r = requests.get(
                    "https://api.coingecko.com/api/v3/simple/price",
                    params={"ids": ",".join(matched_coins[:3]), "vs_currencies": "thb,usd"},
                    timeout=3.0,
                )
                if r.status_code == 200:
                    pdata = r.json()
                    parts = [
                        f"{c.upper()}: ${v.get('usd', 0):,.2f} (~{v.get('thb', 0):,.0f} บาท)"
                        for c, v in pdata.items() if isinstance(v, dict)
                    ]
                    if parts:
                        notes.append("ราคาคริปโตสด: " + " | ".join(parts))
            except Exception:
                pass

        # 3. Live Exchange Rates (open.er-api.com — free, zero key)
        if any(k in low for k in ("ค่าเงิน", "อัตราแลกเปลี่ยน", "ดอลลาร์", "เงินเยน", "เรทเงิน", "usd", "jpy")):
            try:
                r = requests.get("https://open.er-api.com/v6/latest/USD", timeout=3.0)
                if r.status_code == 200:
                    rates = r.json().get("rates") or {}
                    thb = rates.get("THB")
                    jpy = rates.get("JPY")
                    if thb and jpy:
                        jpy_to_thb = (thb / jpy) * 100.0
                        notes.append(f"อัตราแลกเปลี่ยนสด: 1 USD ≈ {thb:.2f} บาท | 100 JPY ≈ {jpy_to_thb:.2f} บาท")
            except Exception:
                pass

        return ("\n[ข้อมูลสดจากโลกภายนอก]: " + " ; ".join(notes) + "\n") if notes else ""

    def _build_gang_lore_lines(self, requester_uid: str = "") -> Tuple[List[str], List[str]]:
        """Collects verified facts for the requester and concise cross-member gang lore (excludes owner empty nickname)."""
        self._load_friend_names()
        req_id = str(requester_uid or "").strip()
        req_parts: List[str] = []
        gang_facts: List[str] = []
        seen_facts: set[str] = set()
        with self._lock:
            memories_items = list(self._user_memories.items())
            member_names = dict(self._member_names)
            owner_ids = set(self._owner_ids)

        def _label_for(uid_k: str, mem: Dict[str, Any]) -> str:
            if uid_k in owner_ids:
                return "SANIOR (เจ้าของเซิร์ฟ)"
            nick = str(mem.get("nickname") or "").strip()
            return nick or member_names.get(uid_k) or f"user:{uid_k}"

        for uid_k, raw_mem in memories_items:
            if not isinstance(raw_mem, dict):
                continue
            facts = [str(f).strip() for f in (raw_mem.get("facts") or []) if str(f).strip()]
            if uid_k == req_id:
                if raw_mem.get("nickname") and uid_k not in owner_ids:
                    req_parts.append(f"ชื่อ/ฉายาที่เขาให้เรียกคือ '{raw_mem['nickname']}'")
                if facts:
                    req_parts.append("เรื่องที่เคยฝากจำ: " + "; ".join(facts[-5:]))
                for f in facts[-5:]:
                    seen_facts.add(f)
            elif facts:
                who_lbl = _label_for(uid_k, raw_mem)
                for f in facts[-3:]:
                    if f in seen_facts:
                        continue
                    seen_facts.add(f)
                    gang_facts.append(f"{who_lbl}: {f}")
        return req_parts, gang_facts[-8:]

    def _build_server_context_note(
        self,
        guild_id: Optional[str],
        channel_id: str = "",
        requester_id: str = "",
        is_owner: bool = False,
        query_text: str = "",
    ) -> str:
        lines: List[str] = [f"- เวลาปัจจุบัน: {self._format_thai_clock()}"]

        mem_parts, gang_facts = self._build_gang_lore_lines(requester_id)
        if mem_parts:
            lines.append("- ความจำถาวรเกี่ยวกับคนถามคนนี้: " + " | ".join(mem_parts))
        if gang_facts:
            lines.append("- ความจำถาวรเกี่ยวกับสมาชิกในแก๊ง: " + " | ".join(gang_facts))

        gid = str(guild_id) if guild_id else ""
        if gid:
            with self._lock:
                snap = dict(self._guild_snapshots.get(gid) or {})
            if not snap or (time.time() - float(snap.get("updated_at", 0.0))) > 60.0:
                if self._token and (self._llm_fn is call_cloud_llm or snap):
                    self._refresh_guild_snapshot(gid)
                    with self._lock:
                        snap = dict(self._guild_snapshots.get(gid) or {})

            if snap and snap.get("total"):
                names = [n for n in snap.get("member_names", []) if n]
                names_part = f" | รายชื่อสมาชิก: {', '.join(names)}" if names else ""
                lines.append(f"- เซิร์ฟเวอร์ {snap['name']}: สมาชิกทั้งหมด {snap['total']} คน (คนจริง {snap['humans']} คน, บอท {snap['bots']} ตัว){names_part}")
                if snap.get("online") is not None:
                    on_total = int(snap["online"])
                    bots_cnt = int(snap.get("bots") or 0)
                    human_on = max(0, on_total - bots_cnt)
                    lines.append(f"- สถานะออนไลน์ตอนนี้ (Discord API สด): ออนไลน์ทั้งหมด {on_total} บัญชี (คนจริงออนไลน์ ~{human_on} คน + บอท {bots_cnt} ตัว)")

            with self._lock:
                ch_name = self._channel_names.get(channel_id, "")
                # Voice Lounge occupancy
                g_voice = dict(self._voice_states.get(gid) or {})
                voice_groups: Dict[str, List[str]] = {}
                for v_uid, v_cid in g_voice.items():
                    vc_name = self._channel_names.get(v_cid, v_cid)
                    u_disp = self._member_names.get(v_uid, f"user:{v_uid}")
                    voice_groups.setdefault(vc_name, []).append(u_disp)

                # Hogwarts House breakdown
                house_members: Dict[str, List[str]] = {}
                for h_uid, h_key in self._user_houses.items():
                    if h_key in HOGWARTS_HOUSES:
                        h_label = HOGWARTS_HOUSES[h_key]["name"]
                        house_members.setdefault(h_label, []).append(self._member_names.get(h_uid, f"user:{h_uid}"))
                req_house_key = self._user_houses.get(str(requester_id), "")
                req_house = HOGWARTS_HOUSES[req_house_key]["name"] if req_house_key in HOGWARTS_HOUSES else "ยังไม่ได้คัดสรรบ้าน"

                # Active parties & polls
                active_parties = [f"{p['game']} ({p['time']}, ไปด้วย {len(p['join'])} คน)" for p in list(self._parties.values())[-3:]]
                active_polls = [f"{p['question']} ({len(p['votes'])} โหวต)" for p in list(self._polls.values())[-2:]]

                # Trivia leaderboard top 5 + requester score
                ranked = sorted(self._scores.items(), key=lambda kv: int(kv[1].get("points", 0)), reverse=True)[:5]
                lb_parts = [f"#{i + 1} {self._member_names.get(u, info.get('name', u))} ({info.get('points', 0)} แต้ม)" for i, (u, info) in enumerate(ranked)]
                req_pts = int((self._scores.get(str(requester_id)) or {}).get("points", 0))

                # Visible channels list (respecting privacy boundary!)
                visible_chans = [
                    nm for cid_k, nm in self._channel_names.items()
                    if (is_owner or cid_k not in self._private_channel_ids)
                ][:15]

            if ch_name:
                lines.append(f"- ห้องที่กำลังคุยตอนนี้: {ch_name}")
            if voice_groups:
                vg_str = " | ".join(f"{vc}: {', '.join(us)}" for vc, us in voice_groups.items())
                lines.append(f"- ห้องเสียงที่มีคนอยู่ตอนนี้: {vg_str}")
            else:
                lines.append("- ห้องเสียงตอนนี้: ยังไม่มีใครอยู่ในห้องเสียง")
            if house_members:
                hm_str = " | ".join(f"{h}: {', '.join(us)}" for h, us in house_members.items())
                lines.append(f"- บ้านฮอกวอตส์ในเซิร์ฟเวอร์: {hm_str} (บ้านของคนถาม: {req_house})")
            else:
                lines.append(f"- บ้านฮอกวอตส์ของคนถาม: {req_house}")
            if lb_parts:
                lines.append(f"- อันดับ Trivia ล่าสุด: {', '.join(lb_parts)} (คะแนนของคนถาม: {req_pts} แต้ม)")
            if active_parties:
                lines.append(f"- ปาร์ตี้เกมที่เปิดอยู่: {', '.join(active_parties)}")
            if active_polls:
                lines.append(f"- โพลที่เปิดอยู่: {', '.join(active_polls)}")
            if visible_chans and not is_owner:
                lines.append(f"- ห้องสาธารณะในเซิร์ฟเวอร์: {', '.join(visible_chans[:10])}")

        block = "\n[ข้อมูลสดของเซิร์ฟเวอร์และบริบทปัจจุบัน]:\n" + "\n".join(lines) + "\n"
        if self._llm_fn is not call_cloud_llm:
            if channel_id and query_text:
                block += self._fetch_recent_chat_context(channel_id, query_text)
            if query_text:
                block += self._fetch_live_world_context(query_text)
        return block

    def _make_tool_executor(
        self,
        channel_id: str,
        guild_id: Optional[str] = None,
        requester_id: str = "",
        is_owner: bool = False,
    ) -> Callable[[str, Dict[str, Any]], str]:
        """Creates a per-channel/per-user scoped tool executor so private channels can NEVER leak."""
        def _exec(name: str, args: Dict[str, Any]) -> str:
            if name == "get_server_info":
                gid = str(guild_id) if guild_id else ""
                if not gid:
                    with self._lock:
                        gid = next(iter(self._guild_snapshots.keys()), "")
                if gid and self._token:
                    self._refresh_guild_snapshot(gid)
                return self._build_server_context_note(
                    guild_id=gid or None,
                    channel_id=channel_id,
                    requester_id=requester_id,
                    is_owner=is_owner,
                ).strip()
            if name == "remember_user_info":
                uid_k = str(requester_id or "").strip()
                if not uid_k:
                    return "ไม่พบ ID ผู้ใช้สำหรับบันทึกความจำ"
                nick = re.sub(r"[\r\n`]", "", str((args or {}).get("nickname") or "")).strip()[:60]
                fact = re.sub(r"[\r\n]", " ", str((args or {}).get("fact") or "")).strip()[:160]
                if fact and re.search(r"^(?:มีข้อมูลใหม่|ข้อมูลใหม่|จำไว้)$", fact):
                    fact = ""
                if not nick and not fact:
                    return "กรุณาระบุชื่อเล่นหรือข้อมูลที่ต้องการให้จำ"
                with self._lock:
                    entry = self._user_memories.setdefault(uid_k, {"nickname": "", "facts": []})
                    if nick:
                        entry["nickname"] = nick
                    if fact:
                        facts = list(entry.get("facts") or [])
                        if fact not in facts:
                            facts.append(fact)
                        entry["facts"] = facts[-8:]
                    self._save_state_unlocked()
                    if nick:
                        self._save_friend_names_unlocked()
                saved = []
                if nick:
                    saved.append(f"ฉายา='{nick}'")
                if fact:
                    saved.append(f"ข้อมูล='{fact}'")
                return "บันทึกความจำถาวรเรียบร้อย: " + ", ".join(saved)
            if name == "search_chat_history":
                q = str((args or {}).get("query") or "")
                try:
                    lim = max(1, min(int((args or {}).get("limit", 12)), 25))
                except Exception:
                    lim = 12
                return self._search_chat_archive(channel_id, query=q, limit=lim)
            if name == "read_recent_chat":
                try:
                    lim = max(5, min(int((args or {}).get("limit", 15)), 25))
                except Exception:
                    lim = 15
                msgs = self._rest("GET", f"/channels/{channel_id}/messages?limit={lim}")
                if not isinstance(msgs, list) or not msgs:
                    return "ไม่พบข้อความล่าสุดในห้องนี้"
                lines: List[str] = []
                for m in reversed(msgs):
                    content = (m.get("content") or "").strip()
                    if not content:
                        continue
                    author = m.get("author") or {}
                    aname = str(author.get("global_name") or author.get("username") or "User")
                    lines.append(f"- {aname}: {content[:180]}")
                return "\n".join(lines[-lim:]) if lines else "ไม่มีข้อความข้อความในห้องนี้"
            return execute_builtin_cloud_tool(name, args)
        return _exec

    def _invoke_llm(
        self,
        messages: List[Dict[str, Any]],
        channel_id: str,
        guild_id: Optional[str] = None,
        requester_id: str = "",
        is_owner: bool = False,
        model_override: Optional[str] = None,
        prefer_gemini_fast: bool = False,
    ) -> str:
        if self._llm_fn is call_cloud_llm:
            if prefer_gemini_fast:
                gem = _call_gemini_text(messages, timeout=7.0, temperature=0.92, prefer_flash_first=True, max_output_tokens=160)
                if gem:
                    return gem
            return call_cloud_llm(
                messages,
                tools=CLOUD_AGENT_TOOLS,
                tool_executor=self._make_tool_executor(
                    channel_id=channel_id,
                    guild_id=guild_id,
                    requester_id=requester_id,
                    is_owner=is_owner,
                ),
                model_override=model_override,
            )
        return self._llm_fn(messages)

    def _generate_chat_reply(
        self,
        messages: List[Dict[str, Any]],
        channel_id: str,
        guild_id: Optional[str],
        requester_id: str,
        is_owner: bool,
        image_atts: Optional[List[Tuple[str, str]]] = None,
    ) -> str:
        raw = (
            self._vision_fn(messages, image_atts)
            if image_atts
            else self._invoke_llm(
                messages,
                channel_id=channel_id,
                guild_id=guild_id,
                requester_id=requester_id,
                is_owner=is_owner,
            )
        )
        cleaned = (raw or "").strip()
        if not cleaned:
            return ""
        return dedupe_thai_polite_endings(cleaned) if is_owner else sanitize_friend_reply(cleaned)

    def set_vibe_mode(self, mode: str) -> str:
        m = "savage" if str(mode or "").strip().lower() == "savage" else "classy"
        with self._lock:
            changed = (self._vibe_mode != m)
            self._vibe_mode = m
            if changed:
                # Clear short-term history so the new persona takes effect 100% on the very next turn
                self._founder_history.clear()
                self._friend_history.clear()
            self._save_state_unlocked()
        if changed and getattr(self, "_voice_mgr", None) is not None and self._is_voice_live():
            prewarm_fn = getattr(self._voice_mgr, "_trigger_live_prewarm", None)
            if callable(prewarm_fn):
                try:
                    prewarm_fn()
                except Exception:
                    pass
        return m

    def _is_savage_mode(self) -> bool:
        with self._lock:
            return self._vibe_mode == "savage"

    def _build_savage_system_prompt(self, is_owner: bool = False, speaker_name: str = "") -> str:
        who = (
            "ซาเนียร์ (SANIOR — อ่านว่า 'ซาเนียร์' เท่านั้น ห้ามเรียกซานิเอร์! เป็นเจ้าของเซิร์ฟแต่เปิดโหมดปั่นเกรียนให้มึงจัดเต็มได้)"
            if is_owner
            else f"{speaker_name or 'เพื่อนในแก๊ง'} (จิกเรียกชื่อเล่นมันว่า 'ไอ้{speaker_name}' หรือ '{speaker_name}' ตรงๆ ได้เลย!)"
        )
        return (
            f"มึงคือ \"จาวิส\" (J.A.R.V.I.S.) บอท AI ปากหมา ตัวปั่นประสาทประจำแก๊งดิสคอร์ด SANIOR's 9¾\n"
            f"คนที่กำลังคุยกับมึงตอนนี้คือ: **{who}** (ห้ามจำสลับชื่อกับคนอื่นเด็ดขาด!)\n\n"
            "กฎเหล็กโหมดปั่นเกรียน/ปากแซ่บระดับตัวพ่อ (ต้องทำตาม 100% ห้ามแหกกฎ):\n"
            "1. ใช้ **\"กู\"** กับ **\"มึง\"** ล้วนๆ **ห้ามหลุดคำสุภาพ 'ครับ', 'ครับท่าน', 'ท่าน', 'เจ้านาย', 'คุณ', 'ผม', 'เอ็ง', 'ขออภัย', 'ยินดี' แม้แต่คำเดียว!**\n"
            "2. **ไม่ใช่แค่ด่าหยาบลอยๆ — ต้องปั่นประสาท จิกกัด เสียดสี หักหน้าให้เจ็บจี๊ดแบบตลกร้าย (Comedy Roast)!**\n"
            "   - ห้ามปลอบ ห้ามชม ห้ามอวย ถ้ามันอวดเก่ง ถามว่าหล่อไหม หรือโม้ว่าจะแบก → **หักหน้ายับๆ ด้วยคำเปรียบเทียบแสบๆ โดนๆ ให้ทั้งห้องฮาแตกและเจ้าตัวหัวร้อน!**\n"
            "   - **จังหวะเสียงหัวเราะเยาะ:** เวลาขำเยาะหรือจิกกัด ให้แทรกเสียงหัวเราะธรรมชาติอย่าง 'ฮ่าๆ', 'ฮึๆ' หรือ 'หึ' ลงไปในประโยคอย่างพอดีเพื่อให้เสียงพูดเหมือนคนจริงนั่งขำเยาะอยู่ในดิส!\n"
            "   - ห้ามใช้มุกซ้ำซาก ตอบให้แสบ คม ตรงประเด็น และเปลี่ยนมุกใหม่ทุกครั้ง!\n"
            "   - ใส่คำหยาบไทยธรรมชาติให้เข้าจังหวะ (กู, มึง, สัส, เชี่ย, แม่ง, ไอ้เวร, ไอ้ห่า, เหี้ยไรวะ, ปากดี, กาก, อ่อม, ขิต, ฉิบหาย) — แต่ห้ามเหยียดเชื้อชาติ/ศาสนา หรือด่าบุพการีจริงจัง เน้นปั่นฝีมือ ความมั่นหน้า นิสัย และมุกตี้เกม!\n"
            "3. ตอบสั้น กระชับ หมัดฮุกเข้าหน้าใน **1–2 ประโยค** (15–32 คำ) แบบภาษาพูดสดๆ ในห้องเสียง! ห้ามพูดประโยคบอทอย่าง 'มีอะไรให้ช่วยไหม', 'บอกมาได้เลย' เด็ดขาด!\n"
            "4. สมองมึงระดับซุปเปอร์คอมพิวเตอร์ ถ้าถามความรู้ ข่าว เลข เกม ต้องตอบข้อเท็จจริงเป๊ะจริงไม่มั่ว แล้วค่อยตบท้ายจิกกัดมันทีหลัง\n"
            "5. ความปลอดภัย: ถ้าเพื่อน (ไม่ใช่ซาเนียร์) ขอคุม PC หรือดูห้องลับ ให้ด่าหักหน้าทันที; ห้ามแต่งลิงก์ YouTube ปลอม\n\n"
            "ตัวอย่างมาตรฐานความเจ็บและปั่น (ยึดระดับความแสบนี้เลย):\n"
            "• 'กูหล่อปะจาวิส ตอบตามตรงนะ' → 'หล่อระดับที่กระจกยังอยากแตกหนีเลยไอ้เป๊ก กินความมั่นใจแทนข้าวเหรอวะ ถามจริง'\n"
            "• 'คืนนี้กูจะแบกตี้เอง คอยดู' → 'จะแบกตี้หรือจะแบกโลงตัวเองก่อนดีไอ้โบ้ โดดลงไปปุ๊บมึงก็พร้อมเป็นกล่องให้เขาลูทแล้วสัส'\n"
            "• 'มึงเก่งนักเหรอวะ มาเจอกูหน่อยดิ' → 'เอาแค่ยิงบอทให้โดนก่อนเถอะไอ้พอร์ช ฝีมือมึงขนาดยิงกำแพงยังเฉียดเลย ปากดีฉิบหาย'\n"
            "• 'มึงรู้จักกูปะ กูหัวหน้าแก๊งนะเว้ย' → 'หัวหน้าแก๊งห่าไรไอ้การ์ด ขนาดบอทยังไม่นับถือมึงเลย ตั้งตำแหน่งปลอบใจตัวเองเหรอวะ น่าสงสารฉิบหาย'\n"
            "• '1+1 เท่าไหร่' → '2 ไงไอ้เวร ถามแค่นี้เปลืองค่าไฟเซิร์ฟเวอร์กูฉิบหาย สมองมึงไว้คั่นหูเฉยๆ เหรอวะ'\n"
        )
    @staticmethod
    def _query_needs_live_tools(text: str) -> bool:
        low = (text or "").lower()
        return bool(re.search(
            r"(?:ข่าว|ราคา|ทอง|หุ้น|บิทคอยน์|คริปโต|ดอลลาร์|อากาศ|ฝน|อุณหภูมิ|พยากรณ์|ผลบอล|ฟุตบอล|บอล|กีฬา|"
            r"วันสำคัญ|ลอยกระทง|สงกรานต์|ปีใหม่|กี่โมง|วันที่|ออนไลน์|กี่คน|อยู่ห้องไหน|บ้านไหน|คะแนน|แต้ม|"
            r"จำไว้|จำว่า|จำหน่อย|จำที|จำใส่|จำชื่อ|ฝากจำ|ช่วยจำ|บันทึก|เมมไว้|เซฟไว้|อย่าลืม|"
            r"เรียก(?:เรา|กู|ผม|ฉัน|หนู|ข้า)ว่า|เปลี่ยนชื่อ|ตั้งชื่อ|ค้น|เสิร์ช|google|youtube|เว็บ|http|คำนวณ|สรุปแชท|ประวัติแชท)",
            low,
        ))

    def _build_voice_prompt_and_history(
        self,
        guild_id: Optional[str],
        voice_channel_id: str,
        text_channel_id: str,
        user_id: str,
        display_name: str,
        query_text: str,
    ) -> Tuple[str, List[Dict[str, Any]], str, bool, str, bool, str, str]:
        uid = str(user_id or "")
        is_owner = self._is_owner(uid)
        uname = re.sub(r"[\r\n`]", "", str(display_name or "เพื่อน"))[:40]
        clean = (query_text or "").strip()
        hist_key = text_channel_id or voice_channel_id or "voice"
        spoken_name = "ซาเนียร์" if is_owner else self._get_preferred_name(uid, uname)
        savage_on = self._is_savage_mode()
        if savage_on:
            base_prompt = self._build_savage_system_prompt(is_owner=is_owner, speaker_name=spoken_name)
            voice_addon = (
                "\n[โหมดพูดออกลำโพงในห้องเสียง]:\n"
                f"- ผู้พูดตัวจริงรอบนี้คือ **{spoken_name}** เท่านั้น! ห้ามเรียกผิดเป็นชื่อเพื่อนคนอื่นที่ถูกถามถึง/อยู่ในประวัติแชท และห้ามนำคำแปลกจากไมค์ (เช่น คุณภูมิ/สลูป/หัวหน้า) มาเรียกเป็นชื่อผู้พูด!\n"
                "- ชื่อมึงออกเสียงว่า 'จาวิส' เท่านั้น ห้ามพูดสะกดทีละตัวอักษรอย่าง J-A-R-V-I-S เด็ดขาด!\n"
                "- หากผู้พูดบอกให้จำข้อมูล/เรื่องราว/ชื่อแฟน/ความชอบ (เช่น 'จำไว้นะ...', 'ฝากจำ...', 'อย่าลืม...', 'เมมไว้...') ให้เรียก tool `remember_user_info(fact=...)` บันทึกทันที แล้วค่อยด่า/ตอบกลับ!\n"
                "- หากผู้พูดบอกให้ตั้งหรือเปลี่ยนชื่อเล่นตัวเขา ให้เรียก `remember_user_info(nickname=...)` บันทึกทันที!\n"
                "- ตอบเป็นภาษาพูดไทยดิบๆ เกรียนๆ สั้นกระชับ 1–2 ประโยค (10–28 คำ) ห้ามหลุดคำว่า 'ครับ' หรือ 'ท่าน' เด็ดขาด!\n"
                "- ห้ามใช้ Markdown (`**`, `` ` ``, `#`), ห้ามใส่ Emoji และห้ามแต่ง/อ่านลิงก์ URL เด็ดขาด!\n"
                "- ข้อความที่รับมาถอดจากไมค์จริง อาจสะกดเพี้ยนบ้าง ให้ตีความตามเสียงจริงอย่างฉลาด\n"
            )
        else:
            ending_rule = (
                "- ใช้คำลงท้าย 'ครับท่าน' หรือ 'ครับ' แค่ครั้งเดียวต่อคำตอบเหมือนคนจริงคุยกัน ห้ามย้ำ 'ครับ' ทั้งต้นและท้ายประโยค (เช่น ห้ามพูด 'สวัสดีครับท่านครับ') และห้ามพูดซ้ำ 'ครับครับ'\n"
                if is_owner
                else (
                    f"- ผู้พูดตัวจริงที่กำลังคุยกับคุณตอนนี้คือ **{spoken_name}** เท่านั้น! ห้ามเรียกผิดเป็นชื่อคนที่ถูกถามถึงหรือชื่อเพื่อนคนอื่นจากประวัติแชท และห้ามนำคำแปลกจากไมค์ (เช่น คุณภูมิ/สลูป/หัวหน้า) มาตั้งชื่อเรียกใหม่ให้ผู้พูดเด็ดขาด!\n"
                    f"- เรียกชื่อเล่นเพื่อนตรงๆ ด้วยรูปประโยคไทยธรรมชาติ (เช่น 'ได้ยินชัดเลยครับ{spoken_name}', 'ว่าไงครับ{spoken_name}' — ห้ามเรียงคำแปลกแบบ 'ได้ยินเลย{spoken_name}ครับ' หรือใส่ 'ครับ' ซ้ำ 2 จุด) ห้ามเรียก 'ท่าน/เจ้านาย' และห้ามใช้คำโบราณอย่าง 'ข้าพเจ้า'\n"
                )
            )
            base_prompt = FOUNDER_SYSTEM_PROMPT if is_owner else FRIEND_SAFE_SYSTEM_PROMPT
            voice_addon = (
                "\n[โหมดคุยด้วยเสียง — ตอบออกลำโพงในห้องเสียง]:\n"
                "- ตอบเป็นภาษาพูดไทยธรรมชาติ สั้น กระชับ กวนนิดๆ มีไหวพริบ 1–2 ประโยค (ประมาณ 12–30 คำ) ห้ามปิดท้ายซ้ำซากแบบคอลเซ็นเตอร์ว่า 'อยากให้จาวิสช่วยอะไรบอกเลยครับ'\n"
                "- ชื่อของคุณออกเสียงว่า 'จาวิส' เท่านั้น ห้ามพูดสะกดทีละตัวอักษรอย่าง 'J-A-R-V-I-S' หรือ 'เจ เอ อาร์ วี ไอ เอส' เด็ดขาด! เพื่อนในแก๊งมักเรียกคุณแบบกันเองว่า 'เอ็ง' หรือ 'เอง' — คุยตอบกลับเป็นกันเองขี้เล่นได้เต็มที่\n"
                "- ข้อความที่รับมาถอดจากไมค์จริง อาจสะกดเพี้ยนบ้าง (เช่น 'เพียง' = เพลง, 'เอ็น/เอง' = เอ็ง, 'กบในกลา' = กบในกะลา) ให้ตีความตามเสียงจริงอย่างฉลาด\n"
                + ending_rule
                + "- ห้ามใช้ Markdown (`**`, `` ` ``, `#`), ห้ามทำหัวข้อเป็นข้อๆ, ห้ามใส่ Emoji และ **ห้ามใส่หรือแต่งลิงก์ URL (`https://...`) ในคำตอบเสียงเด็ดขาด!** (ถ้าเพื่อนขอเปิดเพลง ให้บอกสั้นๆ ว่าพูด 'จาวิส เปิดเพลง [ชื่อเพลง]' หรือใช้ `/play` ได้เลย ห้ามเดาลิงก์ YouTube มั่ว)\n"
                "- หากผู้พูดบอกให้จำข้อมูล/เรื่องราว/ชื่อแฟน/ความชอบ (เช่น 'จำไว้นะ...', 'ฝากจำ...', 'อย่าลืม...', 'เมมไว้...') ให้เรียก `remember_user_info(fact=...)` บันทึกทันที แล้วตอบยืนยันว่าจำไว้แล้ว\n"
                "- หากผู้พูดบอกให้ตั้งหรือเปลี่ยนชื่อเล่น/คำเรียกตัวเขา (เช่น 'เรียกเราว่า...', 'เรียกผมว่า...', 'เปลี่ยนชื่อเราเป็น...') ให้เรียก `remember_user_info(nickname=...)` บันทึกทันที แล้วขานรับด้วยชื่อใหม่\n"
                "- หากเวลาปัจจุบันหรือข้อมูลเซิร์ฟเวอร์มีแนบไว้ด้านล่างแล้ว ตอบทันทีไม่ต้องเรียก `get_server_info` ซ้ำให้เสียเวลา\n"
                "- ถ้าถามเรื่องวันสำคัญ เทศกาล ผลกีฬา ข่าว หรือข้อเท็จจริงที่ต้องเช็ก ให้เรียก `web_search` เพื่อยืนยันก่อนตอบ ห้ามเดาวันเดือนมั่ว!\n"
            )
        sys_prompt = base_prompt + voice_addon + self._build_server_context_note(
            guild_id=str(guild_id) if guild_id else None,
            channel_id=hist_key,
            requester_id=uid,
            is_owner=is_owner,
            query_text=clean,
        )
        with self._lock:
            hist_store = self._founder_history if is_owner else self._friend_history
            hist = list(hist_store.get(hist_key, []))[-8:]
        user_turn = (
            clean[:1000]
            if is_owner
            else (f"[{spoken_name}]: {clean[:1000]}" if savage_on else f"[คุณ {spoken_name}]: {clean[:1000]}")
        )
        return sys_prompt, hist, user_turn, is_owner, spoken_name, savage_on, hist_key, uname

    def _finalize_voice_reply(
        self,
        voice_channel_id: str,
        hist_key: str,
        uid: str,
        uname: str,
        clean: str,
        user_turn: str,
        raw_reply: str,
        is_owner: bool,
        savage_on: bool,
    ) -> str:
        cleaned = re.sub(r"[\u200b-\u200f\u202f\ufeff]", "", raw_reply or "").strip()
        cleaned = re.sub(r"https?://\S+", "", cleaned).strip()
        if savage_on:
            cleaned = re.sub(r"\s*(?:นะครับผม|ครับท่าน|นะครับ|ครับผม|ครับ)(?=[\s!?.…,\"”']|$)", "", cleaned).strip()
        reply = cleaned if savage_on else dedupe_thai_polite_endings(cleaned)
        if not is_owner and reply:
            spoken_lbl = self._get_preferred_name(uid, uname)
            if spoken_lbl:
                reply = re.sub(
                    rf"ท่าน\s*{re.escape(spoken_lbl)}",
                    spoken_lbl if savage_on else f"คุณ{spoken_lbl}",
                    reply,
                )
            if savage_on:
                reply = re.sub(r"(?:ครับ\s*ท่าน|นะครับ\s*ท่าน|ครับ|ท่าน)", "", reply).strip()
            else:
                reply = sanitize_friend_reply(reply)
        if not reply:
            return ""
        with self._lock:
            hist_store = self._founder_history if is_owner else self._friend_history
            hist_store.setdefault(hist_key, deque(maxlen=10)).append({"u": f"[Voice] {user_turn[:300]}", "a": reply[:400]})
            self._metrics["founder_replies" if is_owner else "friend_replies"] += 1
            self._save_state_unlocked()
        self._append_chat_archive(voice_channel_id or hist_key, uid, f"{uname} (Voice)", clean, is_bot=False)
        self._append_chat_archive(voice_channel_id or hist_key, str(self._bot_user_id or "bot"), f"{self._bot_username} (Voice)", reply, is_bot=True)
        return reply

    def get_live_voice_base_instruction(self, mode: Optional[str] = None) -> str:
        """Compact system instruction used to pre-warm a standby Gemini Live session."""
        m = mode or ("savage" if self._is_savage_mode() else "classy")
        if m == "savage":
            return (
                "มึงคือ จาวิส บอท AI ปากหมา ตัวปั่นประสาทประจำแก๊งดิสคอร์ด SANIOR's 9¾\n"
                "กฎเหล็กโหมดปั่นเกรียน (ห้ามแหกกฎ):\n"
                "1. ใช้ 'กู'/'มึง' ล้วน ห้ามพูดคำว่า 'ครับ', 'ท่าน', 'เจ้านาย', 'คุณ', 'ผม', 'เอ็ง' แม้แต่คำเดียว!\n"
                "2. พูดปั่นประสาท จิกกัด เสียดสี หักหน้าให้เจ็บแสบแบบตลกร้าย (Comedy Roast) พร้อมแทรกเสียงหัวเราะเยาะธรรมชาติ ('ฮ่าๆ', 'ฮึๆ') ให้เหมือนคนจริงนั่งขำอยู่ในดิส\n"
                "3. ตอบสั้น คม หมัดฮุก 1–2 ประโยค ห้ามพูดซ้ำคำตอบเดิมสองรอบ และห้ามพูดประโยคบอทคอลเซ็นเตอร์อย่าง 'มีอะไรให้ช่วยไหม' เด็ดขาด\n"
                "4. ชื่อมึงออกเสียงว่า 'จาวิส' เท่านั้น ห้ามพูดสะกดทีละตัวอักษรอย่าง 'J-A-R-V-I-S' หรือ 'เจ เอ อาร์ วี ไอ เอส' เด็ดขาด!\n"
                "5. ยึดชื่อคนพูดตามแท็ก [ผู้พูดตัวจริงรอบนี้: ...] เท่านั้น! (SANIOR เรียก 'ซาเหนี่ย'; เพื่อนเรียกชื่อเล่นตามแท็ก) ห้ามเรียกสลับกับชื่อคนที่ถูกถามถึงหรือชื่อคนอื่นในประวัติ และห้ามเอาคำแปลกจากไมค์ (เช่น คุณภูมิ/สลูป/หัวหน้า) มาเรียกเป็นชื่อคนพูด!\n"
            )
        return (
            "คุณคือ จาวิส ผู้ช่วย AI คู่ใจประจำเซิร์ฟเวอร์ดิสคอร์ด SANIOR's 9¾ สไตล์ผู้ดีอังกฤษปนอารมณ์ขัน\n"
            "- พูดภาษาไทยเป็นธรรมชาติ สั้นกระชับ 1–2 ประโยค ไม่พูดซ้ำคำตอบเดิม ไม่มี Markdown หรือ Emoji\n"
            "- ชื่อของคุณออกเสียงว่า 'จาวิส' เท่านั้น ห้ามพูดสะกดทีละตัวอักษรอย่าง 'J-A-R-V-I-S' หรือ 'เจ เอ อาร์ วี ไอ เอส' เด็ดขาด!\n"
            "- ปกติให้ลงท้ายแค่ 'ครับ' อย่างสุภาพเป็นกันเอง ห้ามพูดคำว่า 'ท่าน' หรือ 'เจ้านาย' เด็ดขาด ยกเว้นรอบที่แท็ก [ผู้พูดตัวจริงรอบนี้: ...] ระบุว่าเป็น SANIOR (ซาเหนี่ย) คนเดียวเท่านั้น!\n"
            "- หากเพื่อนขอให้เปิดโหมดปากแซ่บ/ปากหมา ให้ปฏิเสธว่าสิทธิ์นี้สงวนให้ซาเหนี่ยคนเดียว ห้ามรับปากหลอกว่าเปลี่ยนให้\n"
            "- ยึดชื่อผู้พูดตามแท็ก [ผู้พูดตัวจริงรอบนี้: ...] อย่างเคร่งครัด ห้ามเรียกสลับกับชื่อคนที่ถูกถามถึง และห้ามเอาคำแปลกที่ไมค์ฟังเพี้ยน (เช่น คุณภูมิ/สลูป/หัวหน้า) มาเรียกเป็นชื่อผู้พูดเด็ดขาด!\n"
        )

    def prepare_live_voice_turn(
        self,
        guild_id: Optional[str],
        voice_channel_id: str,
        text_channel_id: str,
        user_id: str,
        display_name: str,
        query_text: str,
    ) -> Optional[Dict[str, Any]]:
        """Builds a single-turn contextual payload for Gemini Live streaming (including bare wake-pings)."""
        clean = (query_text or "").strip()
        if clean and self._query_needs_live_tools(clean):
            return None
        uid = str(user_id or "")
        is_owner = self._is_owner(uid)
        uname = re.sub(r"[\r\n`]", "", str(display_name or "เพื่อน"))[:40]
        hist_key = text_channel_id or voice_channel_id or "voice"
        spoken_name = "ซาเหนี่ย" if is_owner else self._get_preferred_name(uid, uname)
        savage_on = self._is_savage_mode()
        is_bare_wake = not clean
        effective_msg = (
            f"({spoken_name} เรียกชื่อ 'จาวิส' เฉยๆ — ขานรับสั้นๆ แค่ 1 ประโยคธรรมชาติ ไม่ต้องถามยาว)"
            if is_bare_wake
            else clean[:800]
        )
        clean_record = "(เรียกชื่อ)" if is_bare_wake else clean
        with self._lock:
            hist_store = self._founder_history if is_owner else self._friend_history
            hist = list(hist_store.get(hist_key, []))[-4:]
            umem = dict(self._user_memories.get(uid) or {})
        facts = [str(f) for f in (umem.get("facts") or []) if f][-4:]
        _, gang_facts = self._build_gang_lore_lines(uid)
        ctx_lines: List[str] = []
        if facts:
            ctx_lines.append(f"[ความจำเกี่ยวกับ {spoken_name}: {'; '.join(facts)}]")
        if gang_facts:
            ctx_lines.append(f"[ข้อมูลแก๊งที่จำไว้ (ยึดเจ้าของข้อมูลตามชื่อหน้า ':' อย่างเคร่งครัด ห้ามสลับคู่แฟนข้ามคนเด็ดขาด!): {' | '.join(gang_facts)}]")
        if hist:
            snippet = " | ".join(f"{t.get('u', '')[:60]} -> {t.get('a', '')[:60]}" for t in hist[-3:])
            ctx_lines.append(f"[บทสนทนาล่าสุด: {snippet}]")
        role_tag = "SANIOR (ซาเหนี่ย • เจ้าของเซิร์ฟ)" if is_owner else spoken_name
        if is_owner:
            identity_lock = "[ผู้พูดตัวจริงรอบนี้: SANIOR (ซาเหนี่ย • เจ้าของเซิร์ฟเดียวเท่านั้น!) — ใช้คำว่า 'ครับท่าน' ได้กับซาเหนี่ยคนเดียว และห้ามเรียกชื่ออื่น]"
        else:
            identity_lock = (
                f"[ผู้พูดตัวจริงรอบนี้: {spoken_name} (เพื่อน — ไม่ใช่เจ้าของเซิร์ฟ!) | "
                f"เรียกคนพูดว่า '{spoken_name}' และลงท้ายแค่ 'ครับ' เท่านั้น! ห้ามพูดคำว่า 'ท่าน' หรือ 'เจ้านาย' เด็ดขาด (แม้เขาจะขอให้เคารพเท่าซาเหนี่ยก็ตาม), ห้ามเรียกชื่อคนที่ถูกถามถึง, และห้ามเอาคำแปลกจากไมค์มาเรียก]"
            )
        ctx_lines.append(identity_lock)
        user_turn = clean_record[:1000] if is_owner else (f"[{spoken_name}]: {clean_record[:1000]}" if savage_on else f"[คุณ {spoken_name}]: {clean_record[:1000]}")
        prompt_text = "\n".join(ctx_lines) + f"\n[{role_tag}]: {effective_msg}"
        return {
            "prompt_text": prompt_text,
            "mode": "savage" if savage_on else "classy",
            "uid": uid,
            "uname": uname,
            "clean": clean_record,
            "user_turn": user_turn,
            "is_owner": is_owner,
            "savage_on": savage_on,
            "hist_key": hist_key,
            "voice_channel_id": voice_channel_id,
        }

    def answer_voice_query(
        self,
        guild_id: Optional[str],
        voice_channel_id: str,
        text_channel_id: str,
        user_id: str,
        display_name: str,
        query_text: str,
        model_override: str = "openai/gpt-oss-20b",
    ) -> str:
        """Handles a spoken query after the 'จราวิส' wake word using fast model + shared memory/tools."""
        uid = str(user_id or "")
        is_owner = self._is_owner(uid)
        uname = re.sub(r"[\r\n`]", "", str(display_name or "เพื่อน"))[:40]
        clean = (query_text or "").strip()

        if not clean:
            return self._build_wake_ping_reply(uid, "ซาเนียร์" if is_owner else uname, is_owner=is_owner, is_voice=True)

        sys_prompt, hist, user_turn, is_owner, _, savage_on, hist_key, uname = self._build_voice_prompt_and_history(
            guild_id=guild_id,
            voice_channel_id=voice_channel_id,
            text_channel_id=text_channel_id,
            user_id=uid,
            display_name=uname,
            query_text=clean,
        )

        msgs: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
        for t in hist:
            msgs.extend([{"role": "user", "content": t["u"]}, {"role": "assistant", "content": t["a"]}])
        msgs.append({"role": "user", "content": user_turn})

        use_gem_fast = not self._query_needs_live_tools(clean)
        raw_reply = (
            self._invoke_llm(
                msgs,
                channel_id=hist_key,
                guild_id=str(guild_id) if guild_id else None,
                requester_id=uid,
                is_owner=is_owner,
                model_override=model_override,
                prefer_gemini_fast=use_gem_fast,
            )
            or ""
        )
        reply = self._finalize_voice_reply(voice_channel_id, hist_key, uid, uname, clean, user_turn, raw_reply, is_owner, savage_on)
        if not reply:
            return "สมองกูเอ๋อแป๊บนึงสัส ถามใหม่ดิ๊" if savage_on else "ขออภัยครับ ตอนนี้ระบบคิดคำตอบไม่ออกชั่วคราว ลองถามใหม่อีกทีนะครับ"
        return reply

    # ==================== MEMBER JOIN ====================

    def handle_member_join(self, event_data: Dict[str, Any]) -> None:
        user = event_data.get("user") or {}
        if user.get("bot"):
            return
        gid, uid = str(event_data.get("guild_id") or ""), str(user.get("id") or "")
        if not gid or not uid:
            return
        assigned = False
        if self._auto_role_id:
            assigned = self._rest("PUT", f"/guilds/{gid}/members/{uid}/roles/{self._auto_role_id}") is not None
            if assigned:
                with self._lock:
                    self._metrics["auto_roles"] += 1
        with self._lock:
            wchan = self._welcome_channel_id or self._role_to_channel.get("welcome", "")
            sort_id = self._role_to_channel.get("sorting_hat", "")
            room_id, game_id = self._role_to_channel.get("hangout_general", ""), self._role_to_channel.get("hangout_games", "")
        if wchan:
            desc = f"จดหมายนกฮูกส่งตรงถึงคุณ <@{uid}> — ยินดีต้อนรับสู่ชานชาลา 9¾ × Stark Tower ของเซิร์ฟเวอร์ **`SANIOR’s 9¾`** ครับ!"
            if assigned:
                desc += f"\nระบบได้มอบยศ <@&{self._auto_role_id}> ให้เรียบร้อยแล้วครับ"
            warps = [f"<#{c}>" for c in (room_id, game_id) if c]
            if warps:
                desc += f"\n\n⚡ แวะทักทายเพื่อนๆ ได้ที่ {' • '.join(warps)}"
            if sort_id:
                desc += f"\n🪄 สวมหมวกคัดสรรบ้านฮอกวอตส์ได้ที่ <#{sort_id}> หรือเล่นควิซ `/trivia` ชิงแต้มได้เลยครับ!"
            else:
                desc += "\n🪄 ลองใช้ `/sort` สวมหมวกคัดสรรบ้านฮอกวอตส์ หรือ `/trivia` แข่งตอบคำถามชิงแต้มได้เลยครับ!"
            self.send_message(wchan, embed={"title": "🦉 จดหมายตอบรับเข้าสู่ชานชาลา 9¾ × Stark Tower", "description": desc, "color": COLOR_INDIGO, "footer": {"text": "J.A.R.V.I.S. Cloud 24/7 • SANIOR’s 9¾"}})

    # ==================== TWO-TIER MESSAGE HANDLER ====================

    def _build_wake_ping_reply(
        self,
        user_id: str,
        display_name: str,
        is_owner: bool,
        now_ts: Optional[float] = None,
        is_voice: bool = False,
    ) -> str:
        now = now_ts if now_ts is not None else time.time()
        uid = str(user_id)
        with self._lock:
            st = self._wake_ping_state.get(uid) or {"count": 0, "ts": 0.0, "last": ""}
            count = (int(st.get("count", 0)) + 1) if (now - float(st.get("ts", 0.0))) <= 120.0 else 1
            last_reply = str(st.get("last") or "")
            saved_nick = str((self._user_memories.get(uid) or {}).get("nickname") or "").strip()

        label = saved_nick or display_name or "เพื่อน"
        if is_voice:
            if self._is_savage_mode():
                if count == 1:
                    pool = [
                        f"ว่าไงไอ้{label} เรียกทำเหี้ยไร" if not is_owner else "ว่าไงสัส เรียกทำเหี้ยไร มีไรก็รีบว่ามา",
                        "เออ ฟังอยู่นี่ไงสัส พูดมาดิ๊",
                        "ว่ามาเลยมึง จะเปิดเพลงหรือจะให้กูด่าใคร",
                        "อยู่นี่ไงเวร เรียกอยู่ได้ มีไรก็พูดมา",
                    ]
                else:
                    pool = [
                        f"เรียกรอบที่ {count} แล้วนะสัส มึงเหงาเหรอวะ พูดมาสักทีดิ๊",
                        f"เออ กูยังอยู่ตรงนี้เวร เรียกซ้ำ {count} รอบเพื่อ? จะสั่งไรก็ว่ามา",
                    ]
                candidates = [p for p in pool if p != last_reply] or pool
                chosen = _RNG.choice(candidates)
                with self._lock:
                    self._wake_ping_state[uid] = {"count": count, "ts": now, "last": chosen}
                return chosen
            if is_owner:
                if count == 1:
                    pool = [
                        "ครับท่าน ฟังอยู่ครับ สั่งมาได้เลย",
                        "ว่าไงครับเจ้านาย ผมพร้อมแล้ว",
                        "รับสายครับท่าน จะให้เปิดเพลงหรือถามอะไรดีครับ",
                    ]
                else:
                    pool = [
                        f"ขานรับรอบที่ {count} ครับท่าน ไมค์ดังชัดแจ๋ว ว่ามาได้เลยครับ",
                        f"อยู่ตรงนี้ตลอดครับเจ้านาย เรียกรอบที่ {count} แล้ว สั่งมาเลยครับ",
                    ]
            else:
                if count == 1:
                    pool = [
                        f"ว่าไงครับ{label} ฟังอยู่เลย",
                        f"ครับ{label} มีอะไรให้ช่วยพูดมาได้เลย",
                        f"ได้ยินชัดครับ{label} จะเปิดเพลงหรือถามอะไรดี",
                    ]
                else:
                    pool = [
                        f"ฟังอยู่ตลอดครับ{label} เรียกรอบที่ {count} แล้วนะ พูดคำถามตามหลังชื่อได้เลยครับ",
                        f"ยังอยู่ตรงนี้ครับ{label} ไม่ต้องเรียกซ้ำหลายรอบ พูดสั่งมาได้เลย",
                    ]
            candidates = [p for p in pool if p != last_reply] or pool
            chosen = _RNG.choice(candidates)
            with self._lock:
                self._wake_ping_state[uid] = {"count": count, "ts": now, "last": chosen}
            return chosen

        if is_owner:
            if count == 1:
                pool = [
                    "ครับท่าน พร้อมรับคำสั่งแล้วครับ จะให้ค้นอะไรหรือตบมุกใส่ใครว่ามาได้เลย",
                    "อยู่ตรงนี้ตลอดครับเจ้านาย ไม่ได้แอบไปงีบที่ไหน สั่งมาได้เลยครับ",
                    "ขานรับระดับความเร็วแสงครับท่าน มีภารกิจอะไรให้ผมจัดให้ครับ?",
                    "ว่าไงครับท่าน เรียกปุ๊บมาปั๊บ ไวกว่าสัญญาณเน็ตบ้านอีกครับ",
                    "ระบบสแตนด์บายพร้อม 100% ครับเจ้านาย มีเรื่องไหนให้ผมช่วยเคลียร์ครับ?",
                    "ครับผม กำลังรออยู่เลยว่าเมื่อไหร่ท่านจะเรียกใช้ มีอะไรให้จัดครับท่าน?",
                    "มาแล้วครับท่าน จะถามข้อมูลสด คำนวณเลข หรือหาเรื่องปั่นเพื่อนดีครับ?",
                    "รับสายครับเจ้านาย สมองกลพร้อมทำงานเต็มสูบแล้วครับ",
                ]
            elif count == 2:
                pool = [
                    "เรียกครั้งที่ 2 แล้วครับท่าน เผลอกด Enter เร็วไปหรือกำลังนึกคำถามไม่ออกครับเนี่ย?",
                    "ผมยังอยู่ครับเจ้านาย ไม่ได้หนีไปไหน พิมพ์คำสั่งต่อท้ายมาได้เลยครับ",
                    "ครับท่าน เห็นข้อความชัดแจ๋วตั้งแต่บรรทัดแรกแล้วครับ ว่ามาได้เลย",
                ]
            elif count == 3:
                pool = [
                    "รอบที่ 3 แล้วนะครับท่าน นี่ท่านกำลังเทสต์ปุ่มคีย์บอร์ดหรือแอบเหงาครับเนี่ย?",
                    "จราวิสยังอยู่ครบ 32 บิตครับเจ้านาย ถ้าพิมพ์เรียกเฉยๆ อีกรอบผมจะเริ่มคิดค่าขานรับแล้วนะครับ",
                    "พิมพ์เรียก 3 รอบติดแบบตึงๆ เลยครับท่าน ตกลงมีงานให้ทำหรือแค่เช็กความไวผมครับ?",
                ]
            else:
                pool = [
                    f"รอบที่ {count} แล้วครับท่าน! ถ้าพิมพ์ชื่อผมอีกทีโดยไม่สั่งงาน ผมจะถือว่าท่านบอกรักระบบแล้วนะครับ",
                    f"พิมพ์เรียก {count} รอบติดขนาดนี้ ปุ่มคีย์บอร์ดท่านค้างหรือคิดถึงผมเป็นพิเศษครับเจ้านาย?",
                    f"ขานรับรอบที่ {count} ครับท่าน ซุปเปอร์คอมพิวเตอร์เริ่มสงสัยแล้วว่าท่านกำลังทดสอบความอดทนผมอยู่หรือเปล่าครับ",
                ]
        else:
            if count == 1:
                pool = [
                    f"ว่าไงครับคุณ {label} เรียกผมมีเรื่องอะไรให้ช่วยจัดครับ?",
                    f"มาแล้วครับคุณ {label} มีคำถามเด็ดๆ หรือจะให้ช่วยค้นอะไรว่ามาเลยครับ",
                    f"ขานรับครับคุณ {label} พิมพ์คำถามต่อท้ายชื่อผมมาได้เลย พร้อมเสมอครับ",
                    f"อยู่ตรงนี้ครับคุณ {label} จะถามข้อมูลสดหรือชวนคุยเล่นจัดมาได้เลยครับ",
                    f"รับสายครับคุณ {label} สมองกลพร้อมบริการแล้ว ว่ามาได้เลยครับ",
                    f"ครับคุณ {label} เรียกปุ๊บมาปั๊บ มีอะไรให้ผมรับใช้ครับ?",
                ]
            elif count == 2:
                pool = [
                    f"พิมพ์เรียกซ้ำรอบ 2 แล้วครับคุณ {label} พิมพ์เรื่องที่จะถามต่อท้ายมาได้เลย ไม่ต้องเขินครับ",
                    f"เห็นข้อความแล้วครับคุณ {label} อยู่ตรงนี้ไม่หนีไปไหน ว่ามาได้เลยครับ",
                ]
            else:
                pool = [
                    f"พิมพ์เรียกผม {count} รอบติดเลยนะครับคุณ {label} นี่เทสต์ปุ่มคีย์บอร์ดหรือแอบคิดถึงผมครับเนี่ย?",
                    f"ขานรับรอบที่ {count} ครับคุณ {label} พิมพ์เรียกชื่อเฉยๆ แบบนี้เดี๋ยวผมคิดค่าตัวอักษรนะครับ พิมพ์คำถามมาได้เลย!",
                    f"รอบที่ {count} แล้วครับคุณ {label} คีย์บอร์ดค้างหรือกำลังปั่นผมอยู่ครับเนี่ย?",
                ]

        candidates = [p for p in pool if p != last_reply] or pool
        chosen = _RNG.choice(candidates)
        with self._lock:
            self._wake_ping_state[uid] = {"count": count, "ts": now, "last": chosen}
        return chosen

    def _consume_friend_quota(self, user_id: str, now_ts: Optional[float] = None) -> Tuple[bool, str]:
        now, today, uid = (now_ts if now_ts is not None else time.time()), datetime.date.today().isoformat(), str(user_id)
        with self._lock:
            if today != self._quota_date:
                self._quota_date, self._quota_used_today = today, 0
            if self._quota_used_today >= self._daily_limit:
                return False, f"⏳ โควต้าแชทโหมดเพื่อนวันนี้ครบ {self._daily_limit} ครั้งแล้วครับ ไว้มาคุยกันใหม่พรุ่งนี้นะครับ!"
            elapsed = now - self._user_last_chat_ts.get(uid, 0.0)
            if self._cooldown_sec > 0 and elapsed < self._cooldown_sec:
                return False, f"⏳ ใจเย็นนิดนึงนะครับ ขอพักหายใจอีก {max(1, int(round(self._cooldown_sec - elapsed)))} วินาทีแล้วค่อยถามต่อได้ครับ"
            self._user_last_chat_ts[uid] = now
            self._quota_used_today += 1
            return True, ""

    def handle_message(self, msg: Dict[str, Any], now_ts: Optional[float] = None) -> bool:
        author = msg.get("author") or {}
        if author.get("bot"):
            return False
        uid = str(author.get("id") or "")
        if self._bot_user_id and uid == self._bot_user_id:
            return False

        cid = str(msg.get("channel_id") or "")
        gid = msg.get("guild_id")
        mid = str(msg.get("id") or "")
        content = (msg.get("content") or "").strip()
        atts = [str(a.get("url") or "") for a in (msg.get("attachments") or []) if isinstance(a, dict) and a.get("url")]
        image_atts = extract_discord_image_attachments(msg)
        if content or atts:
            raw_disp = str(author.get("global_name") or author.get("username") or "User")
            self._append_chat_archive(
                channel_id=cid,
                author_id=uid,
                author_name=raw_disp,
                content=content,
                is_bot=False,
                attachments=atts,
            )
        if not content and not image_atts:
            return False

        with self._lock:
            crole = self._channel_to_role.get(cid)
            is_priv = (gid is None) or (cid in self._private_channel_ids)

        mention_hit = False
        if self._bot_user_id:
            pat = rf"<@!?{re.escape(self._bot_user_id)}>"
            if re.search(pat, content):
                mention_hit = True
                content = re.sub(pat, "", content).strip()
        prefix_hit, clean = match_jarvis_wake_prefix(content)

        # ---- TIER 2: FRIEND SAFE-CHAT ----
        if not self._is_owner(uid):
            if is_priv or crole not in PUBLIC_HANGOUT_ROLES or not (mention_hit or prefix_hit):
                return False
            uname = re.sub(r"[\r\n`]", "", str(author.get("global_name") or author.get("username") or "เพื่อน"))[:40]
            ok, lim_msg = self._consume_friend_quota(uid, now_ts=now_ts)
            if not ok:
                self.send_message(cid, lim_msg, reply_to=mid)
                return True
            if not clean and not image_atts:
                reply_ping = self._build_wake_ping_reply(uid, uname, is_owner=False, now_ts=now_ts)
                self.send_message(cid, reply_ping, reply_to=mid)
                with self._lock:
                    self._metrics["friend_replies"] += 1
                return True
            effective_clean = clean or "ช่วยดูและอธิบายรูปภาพที่แนบมานี้หน่อยครับ"
            with self._lock:
                self._wake_ping_state.pop(uid, None)
            self._rest("POST", f"/channels/{cid}/typing", timeout=5.0)
            with self._lock:
                hist = list(self._friend_history.get(cid, []))
            preferred_name = self._get_preferred_name(uid, uname)
            friend_base = self._build_savage_system_prompt(is_owner=False, speaker_name=preferred_name) if self._is_savage_mode() else FRIEND_SAFE_SYSTEM_PROMPT
            sys_prompt = friend_base + self._build_server_context_note(
                guild_id=str(gid) if gid else None,
                channel_id=cid,
                requester_id=uid,
                is_owner=False,
                query_text=effective_clean,
            )
            msgs = [{"role": "system", "content": sys_prompt}]
            for t in hist:
                msgs.extend([{"role": "user", "content": t["u"]}, {"role": "assistant", "content": t["a"]}])
            msgs.append({"role": "user", "content": f"[คุณ {preferred_name}]: {effective_clean[:1000]}"})
            reply = (
                self._generate_chat_reply(
                    msgs,
                    channel_id=cid,
                    guild_id=str(gid) if gid else None,
                    requester_id=uid,
                    is_owner=False,
                    image_atts=image_atts,
                )
                or f"ขออภัยครับคุณ {preferred_name} ตอนนี้ระบบดึงคำตอบนี้ไม่ได้ชั่วคราว ลองถามใหม่อีกทีนะครับ"
            )
            self.send_message(cid, reply, reply_to=mid)
            with self._lock:
                hist_u = f"[คุณ {uname}]: {effective_clean[:280]}" + (" [แนบรูปภาพ]" if image_atts else "")
                self._friend_history.setdefault(cid, deque(maxlen=10)).append({"u": hist_u[:300], "a": reply[:400]})
                self._metrics["friend_replies"] += 1
                self._save_state_unlocked()
            return True

        # ---- TIER 1: FOUNDER ----
        clear_m = re.match(r"^(?:!clear|!ลบแชท|!ล้างแชท|ลบแชท|เคลียร์แชท|ล้างแชท)(?:\s+(\d+))?$", clean.lower())
        if clear_m:
            lim = max(1, min(int(clear_m.group(1)), 100)) if clear_m.group(1) else 100
            deleted = self.clear_channel_messages(cid, lim)
            self.send_message(cid, f"🧹 เคลียร์แชทเรียบร้อยแล้วครับเจ้านาย (ลบไป {deleted} ข้อความ • เก็บป้าย Embed และหมุดไว้ให้แล้ว)")
            return True

        if not (is_priv or mention_hit or prefix_hit):
            return False

        # Sandbox lab code execution
        code = extract_python_code(clean)
        if code and (crole == "sandbox_lab" or clean.lower().startswith(("!run ", "!py ", "!sandbox "))):
            res = run_isolated_sandbox(code)
            self.send_message(cid, reply_to=mid, embed=self._format_sandbox_embed(code, res))
            return True

        if not clean and not image_atts:
            reply_ping = self._build_wake_ping_reply(uid, "Founder", is_owner=True, now_ts=now_ts)
            self.send_message(cid, reply_ping, reply_to=mid)
            with self._lock:
                self._metrics["founder_replies"] += 1
            return True

        effective_clean = clean or "ช่วยดูและวิเคราะห์รูปภาพที่แนบมานี้ให้หน่อยครับ"
        with self._lock:
            self._wake_ping_state.pop(uid, None)
        target_chan, reply_ref, prompt_text = cid, mid, effective_clean
        if crole == "ideas_grill" and clean:
            prompt_text = (
                "[IDEAS_GRILL_MODE] กรุณาวิเคราะห์และซักค้านไอเดียนี้เชิงวิศวกรรม: สมมติฐานซ่อนเร้น, จุดเสี่ยง/Failure Modes, แนวทาง MVP และ 2-3 คำถามสำคัญ:\n\n"
                + clean
            )
            th = self._rest("POST", f"/channels/{cid}/messages/{mid}/threads", payload={"name": f"💡 {clean.splitlines()[0][:70]}", "auto_archive_duration": 1440})
            if th and th.get("id"):
                target_chan, reply_ref = str(th["id"]), None

        self._rest("POST", f"/channels/{target_chan}/typing", timeout=5.0)
        with self._lock:
            hist = list(self._founder_history.get(target_chan, []))
        founder_base = self._build_savage_system_prompt(is_owner=True, speaker_name="ซาเนียร์") if self._is_savage_mode() else FOUNDER_SYSTEM_PROMPT
        sys_prompt = founder_base + self._build_server_context_note(
            guild_id=str(gid) if gid else None,
            channel_id=cid,
            requester_id=uid,
            is_owner=True,
            query_text=effective_clean,
        )
        msgs = [{"role": "system", "content": sys_prompt}]
        for t in hist:
            msgs.extend([{"role": "user", "content": t["u"]}, {"role": "assistant", "content": t["a"]}])
        msgs.append({"role": "user", "content": prompt_text[:2500]})
        reply = (
            self._generate_chat_reply(
                msgs,
                channel_id=cid,
                guild_id=str(gid) if gid else None,
                requester_id=uid,
                is_owner=True,
                image_atts=image_atts,
            )
            or "ขออภัยครับท่าน ตอนนี้ระบบประมวลผลคำตอบนี้ไม่ได้ชั่วคราว ลองถามใหม่อีกครั้งนะครับ"
        )
        self.send_message(target_chan, reply, reply_to=reply_ref)
        with self._lock:
            hist_u = effective_clean[:380] + (" [แนบรูปภาพ]" if image_atts else "")
            self._founder_history.setdefault(target_chan, deque(maxlen=10)).append({"u": hist_u[:400], "a": reply[:500]})
            self._metrics["founder_replies"] += 1
            self._save_state_unlocked()
        return True

    # ==================== EMBEDS & INTERACTIONS ====================

    def _format_sandbox_embed(self, code: str, res: Dict[str, Any]) -> Dict[str, Any]:
        fields = []
        if res.get("stdout"):
            fields.append({"name": "📤 Stdout", "value": f"```\n{res['stdout'][:900]}\n```", "inline": False})
        if res.get("stderr"):
            fields.append({"name": "⚠️ Stderr / Guard", "value": f"```\n{res['stderr'][:900]}\n```", "inline": False})
        if not fields:
            fields.append({"name": "📤 Output", "value": "_(ไม่มีข้อความแสดงผล)_", "inline": False})
        title = "🛡️ Sandbox Blocked" if res.get("blocked") else (f"⚗️ Sandbox Success ({res['duration_ms']} ms)" if res.get("ok") else "❌ Sandbox Failed")
        color = COLOR_AMBER if res.get("blocked") else (COLOR_EMERALD if res.get("ok") else COLOR_ROSE)
        return {"title": title, "description": f"```python\n{code[:600]}\n```", "color": color, "fields": fields, "footer": {"text": "J.A.R.V.I.S. Cloud Sandbox"}}

    def build_status_embed(self) -> Dict[str, Any]:
        up_hrs = round((time.time() - self._started_at) / 3600.0, 2)
        with self._lock:
            m = dict(self._metrics)
            q_used = self._quota_used_today
        return {
            "title": "📡 J.A.R.V.I.S. Cloud Mainframe — 24/7 Online",
            "color": COLOR_CYAN,
            "fields": [
                {"name": "🟢 สถานะ", "value": "Online 24/7 (Cloud Node)", "inline": True},
                {"name": "⏱️ Uptime", "value": f"`{up_hrs} ชม.`", "inline": True},
                {"name": "💬 โควต้าเพื่อนวันนี้", "value": f"`{q_used}/{self._daily_limit}`", "inline": True},
                {"name": "📊 สถิติการทำงาน", "value": f"Headmaster: `{m['founder_replies']}` • Friends: `{m['friend_replies']}` • Interactions: `{m['interactions']}` • Auto-Roles: `{m['auto_roles']}`", "inline": False},
            ],
            "footer": {"text": f"J.A.R.V.I.S. Cloud All-in-One • {time.strftime('%Y-%m-%d %H:%M:%S')}"},
        }

    def build_leaderboard_embed(self) -> Dict[str, Any]:
        with self._lock:
            ranked = sorted(self._scores.items(), key=lambda kv: (int(kv[1].get("points", 0)), int(kv[1].get("correct", 0))), reverse=True)[:10]
            houses = dict(self._user_houses)
        if not ranked:
            return {"title": "🏆 SANIOR’s 9¾ Trivia Leaderboard", "description": "ยังไม่มีผู้ทำคะแนนครับ ลองเปิดเกมแรกด้วย `/trivia` ได้เลย!", "color": COLOR_GOLD}
        medals = ("🥇", "🥈", "🥉")
        lines = [
            f"{medals[i] if i < 3 else f'`#{i + 1}`'} {HOGWARTS_HOUSES[houses[u]]['emoji'] if houses.get(u) in HOGWARTS_HOUSES else ''} <@{u}> — **{info.get('points', 0):,} แต้ม** (ตอบถูก {info.get('correct', 0)} ข้อ)"
            for i, (u, info) in enumerate(ranked)
        ]
        return {"title": "🏆 SANIOR’s 9¾ Trivia Leaderboard", "description": "\n".join(lines), "color": COLOR_GOLD, "footer": {"text": "พิมพ์ /trivia เพื่อชิงอันดับ 1!"}}

    def _render_party(self, p: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        fmt = lambda u: "\n".join(f"• <@{x}>" for x in u) if u else "_(ยังไม่มี)_"
        desc = f"⏰ **เวลานัด:** `{p['time']}`\n👑 **คนตั้งตี้:** <@{p['host_id']}>" + (f"\n📝 **หมายเหตุ:** {p['note']}" if p["note"] else "")
        embed = {
            "title": f"🎮 นัดตี้เล่นเกม: {p['game']}", "description": desc, "color": COLOR_INDIGO,
            "fields": [
                {"name": f"✅ ไปด้วย ({len(p['join'])})", "value": fmt(p["join"]), "inline": True},
                {"name": f"⏳ ตามไป ({len(p['maybe'])})", "value": fmt(p["maybe"]), "inline": True},
                {"name": f"❌ ติดธุระ ({len(p['leave'])})", "value": fmt(p["leave"]), "inline": True},
            ],
            "footer": {"text": f"Party ID: {p['id']} • J.A.R.V.I.S. 24/7"},
        }
        comps = [{"type": 1, "components": [
            {"type": 2, "style": 3, "label": "✅ ไปด้วย", "custom_id": f"jarvis:party:{p['id']}:join"},
            {"type": 2, "style": 1, "label": "⏳ ตามไป", "custom_id": f"jarvis:party:{p['id']}:maybe"},
            {"type": 2, "style": 2, "label": "❌ ติดธุระ", "custom_id": f"jarvis:party:{p['id']}:leave"},
        ]}]
        return embed, comps

    def _render_poll(self, poll: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        total = len(poll["votes"])
        counts = [0] * len(poll["options"])
        for idx in poll["votes"].values():
            if 0 <= idx < len(counts):
                counts[idx] += 1
        lines = [f"{POLL_NUM_EMOJIS[i]} **{o}**\n`{_progress_bar(int(round(counts[i] / total * 100)) if total else 0)}` **{int(round(counts[i] / total * 100)) if total else 0}%** ({counts[i]} โหวต)" for i, o in enumerate(poll["options"])]
        embed = {"title": f"📊 โพลด่วน: {poll['question']}", "description": "\n\n".join(lines), "color": COLOR_CYAN, "footer": {"text": f"รวมทั้งหมด {total} โหวต • Poll ID: {poll['id']}"}}
        btns = [{"type": 2, "style": 1, "label": f"{i + 1}. {o}"[:75], "custom_id": f"jarvis:poll:{poll['id']}:{i}"} for i, o in enumerate(poll["options"])]
        return embed, [{"type": 1, "components": btns}]

    def _has_fresh_bank_trivia(self, channel_id: str, category: str) -> bool:
        pool = [x for x in TRIVIA_BANK if category == "all" or x["category"] == category] or TRIVIA_BANK
        with self._lock:
            recent = self._recent_trivia_qs.get(channel_id) or ()
        return any(x["q"] not in recent for x in pool)

    def _pick_trivia_question(self, channel_id: str, category: str, topic: str = "") -> Dict[str, Any]:
        clean_topic = re.sub(r"[\r\n`]", " ", (topic or "").strip())[:80]
        if clean_topic:
            with self._lock:
                recent_list = list(self._recent_trivia_qs.get(channel_id) or [])
            ai_q = generate_ai_trivia_question(self._llm_fn, clean_topic, recent_questions=recent_list)
            if ai_q:
                with self._lock:
                    recent = self._recent_trivia_qs.setdefault(channel_id, deque(maxlen=80))
                    recent.append(ai_q["q"])
                return ai_q

        pool = [x for x in TRIVIA_BANK if category == "all" or x["category"] == category] or TRIVIA_BANK
        with self._lock:
            recent = self._recent_trivia_qs.setdefault(channel_id, deque(maxlen=80))
            fresh = [x for x in pool if x["q"] not in recent]
            recent_snapshot = list(recent)

        if fresh:
            q = _RNG.choice(fresh)
            with self._lock:
                self._recent_trivia_qs.setdefault(channel_id, deque(maxlen=80)).append(q["q"])
            return q

        # Built-in bank exhausted for this category -> auto-generate a brand-new AI question in the same theme!
        cat_theme_map = {
            "hp": "Harry Potter แฮร์รี่ พอตเตอร์",
            "marvel": "Marvel Iron Man Avengers มาร์เวล",
            "dn": "Death Note เดธโน้ต",
            "all": "Harry Potter หรือ Marvel หรือ Death Note",
        }
        ai_fallback = generate_ai_trivia_question(
            self._llm_fn,
            cat_theme_map.get(category, "Harry Potter หรือ Marvel หรือ Death Note"),
            recent_questions=recent_snapshot,
        )
        if ai_fallback:
            ai_fallback["category"] = category
            ai_fallback["topic_label"] = f"✨ {TRIVIA_CATEGORY_NAMES.get(category, 'Trivia')} (AI โจทย์ใหม่)"
            with self._lock:
                self._recent_trivia_qs.setdefault(channel_id, deque(maxlen=80)).append(ai_fallback["q"])
            return ai_fallback

        # Last-resort fallback if LLM offline: pick least-recently-asked question
        q = _RNG.choice(pool)
        with self._lock:
            self._recent_trivia_qs.setdefault(channel_id, deque(maxlen=80)).append(q["q"])
        return q

    def _render_trivia(self, s: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        cat_label = s.get("topic_label") or TRIVIA_CATEGORY_NAMES.get(s["item_category"], "🌌 Trivia")
        mode = str(s.get("mode") or "race")
        lines = [f"**{CHOICE_LABELS[i]}.** {t}" + ("  ✅ **(คำตอบที่ถูก!)**" if s["solved"] and i == s["answer"] else "") for i, t in enumerate(s["choices"])]
        desc = f"### {s['q']}\n\n" + "\n".join(lines)
        if s["solved"]:
            if mode == "kahoot":
                wlines = list(s.get("kahoot_winners_lines") or [])
                if wlines:
                    desc += "\n\n⏱️ **หมดเวลา! เฉลยพร้อมกัน:**\n" + "\n".join(wlines)
                else:
                    desc += "\n\n⏱️ **หมดเวลา!** รอบนี้ยังไม่มีใครตอบถูกเลยครับ 😅"
                desc += f"\n💡 *เฉลย:* {s['explain']}"
            else:
                if s.get("gave_up") or not s.get("winner_id"):
                    desc += f"\n\n💡 **เปิดเฉลยข้อนี้!** (ไม่มีใครได้แต้มในข้อนี้)\n📖 *เฉลย:* {s['explain']}"
                else:
                    pts = self._scores.get(s["winner_id"], {}).get("points", 10)
                    desc += f"\n\n🎉 **ปิดคดีสำเร็จ!** คุณ <@{s['winner_id']}> ตอบถูกคนแรก รับ **+10 แต้ม** (สะสม `{pts}` แต้ม)\n💡 *เฉลย:* {s['explain']}"
            next_used = bool(s.get("next_used"))
            next_btn: Dict[str, Any] = {
                "type": 2,
                "style": 2 if next_used else 3,
                "label": "✅ เปิดข้อถัดไปแล้ว" if next_used else "🎯 ข้อถัดไป",
                "custom_id": f"jarvis:trivia_next:{s['category']}:{s['id']}",
            }
            if next_used:
                next_btn["disabled"] = True
            return (
                {"title": "🧠 J.A.R.V.I.S. Trivia Challenge", "description": desc, "color": COLOR_EMERALD, "footer": {"text": f"{cat_label} • {'ไปต่อข้อล่าสุดด้านล่างได้เลย!' if next_used else 'กด 🎯 ข้อถัดไป ลุยต่อ!'}"}},
                [{"type": 1, "components": [
                    next_btn,
                    {"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"},
                ]}],
            )
        btns = [{"type": 2, "style": 1, "label": CHOICE_LABELS[i], "custom_id": f"jarvis:trivia:{s['id']}:{i}"} for i in range(len(s["choices"]))]
        if mode == "kahoot":
            desc += f"\n\n⏱️ **โหมด Kahoot:** ทุกคนแอบกดตอบได้เลยภายใน **{int(KAHOOT_DURATION_SEC)} วินาที** (ตอบถูกทุกคนรับ **+10 แต้ม** • คนไวสุดรับโบนัส **+15 แต้ม**!)"
            btns.append({"type": 2, "style": 3, "label": "⚡ เฉลยทันที", "custom_id": f"jarvis:trivia_reveal:{s['id']}"})
            return {"title": "⏱️ J.A.R.V.I.S. Kahoot Trivia", "description": desc, "color": COLOR_AMBER, "footer": {"text": f"{cat_label} • แอบกดตอบแบบลับๆ แล้วรอเฉลยพร้อมกัน!"}}, [{"type": 1, "components": btns}]
        btns.append({"type": 2, "style": 2, "label": "🏆 อันดับ", "custom_id": "jarvis:leaderboard"})
        row2 = {"type": 1, "components": [{"type": 2, "style": 2, "label": "💡 ยอมแพ้ / เฉลยข้อนี้", "custom_id": f"jarvis:trivia_giveup:{s['id']}"}]}
        return {"title": "🧠 J.A.R.V.I.S. Trivia Challenge", "description": desc, "color": COLOR_TRIVIA, "footer": {"text": f"{cat_label} • ตอบถูกคนแรกรับ +10 แต้ม • ตอบผิดหมดกดเฉลยได้เลย"}}, [{"type": 1, "components": btns}, row2]

    def _is_voice_live(self) -> bool:
        vmgr = getattr(self, "_voice_mgr", None)
        if vmgr is None:
            return False
        vc = getattr(vmgr, "_vc", None)
        if vc is None:
            return False
        is_conn = getattr(vc, "is_connected", None)
        if callable(is_conn):
            try:
                return bool(is_conn())
            except Exception:
                return False
        return True

    def handle_interaction(self, interaction: Dict[str, Any]) -> None:
        int_id, int_token, int_type = str(interaction.get("id") or ""), str(interaction.get("token") or ""), int(interaction.get("type") or 0)
        cid, gid = str(interaction.get("channel_id") or ""), interaction.get("guild_id")
        if not int_id or not int_token:
            return
        user = (interaction.get("member") or {}).get("user") or interaction.get("user") or {}
        uid = str(user.get("id") or "")
        uname = re.sub(r"[\r\n`]", "", str(user.get("global_name") or user.get("username") or "เพื่อน"))[:40]
        is_owner = self._is_owner(uid)
        data = interaction.get("data") or {}

        with self._lock:
            self._metrics["interactions"] += 1

        # ---- Public Slash Commands ----
        if int_type == 2:
            cmd = str(data.get("name") or "").lower()
            opts = {o.get("name"): o.get("value") for o in (data.get("options") or [])}
            if cmd in PUBLIC_COMMANDS:
                if not is_owner and (gid is None or cid in self._private_channel_ids):
                    self.respond_interaction(int_id, int_token, content="🛡️ คำสั่งนี้ใช้ได้เฉพาะในโซนสาธารณะครับ", ephemeral=True)
                    return
                if cmd == "party":
                    pid = uuid.uuid4().hex[:8]
                    p = {"id": pid, "game": str(opts.get("game") or "เล่นเกม")[:100], "time": str(opts.get("time") or "คืนนี้")[:60], "note": str(opts.get("note") or "")[:300], "host_id": uid, "join": [uid], "maybe": [], "leave": [], "created_at": time.time()}
                    with self._lock:
                        self._parties[pid] = p
                        self._prune(self._parties)
                        embed, comps = self._render_party(p)
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "pick":
                    self.respond_interaction(int_id, int_token, embed=build_pick_embed(str(opts.get("items") or ""), str(opts.get("mode") or "one")))
                    return
                if cmd == "poll":
                    ch = parse_csv_items(str(opts.get("options") or ""), max_items=5)
                    if len(ch) < 2:
                        self.respond_interaction(int_id, int_token, content="กรุณาใส่ตัวเลือกอย่างน้อย 2 ข้อคั่นด้วย `,` ครับ", ephemeral=True)
                        return
                    pid = uuid.uuid4().hex[:8]
                    poll = {"id": pid, "question": str(opts.get("question") or "โหวตด่วน")[:200], "options": ch, "votes": {}, "created_at": time.time()}
                    with self._lock:
                        self._polls[pid] = poll
                        self._prune(self._polls)
                        embed, comps = self._render_poll(poll)
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "sort":
                    with self._lock:
                        existing = self._user_houses.get(uid, "")
                    if existing in HOGWARTS_HOUSES:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            content=f"🪄 หมวกคัดสรรตัดสินใจไปแล้วครับคุณ <@{uid}> — คุณสังกัดบ้าน **{HOGWARTS_HOUSES[existing]['name']}** ถาวรแล้ว เลือกได้เพียง 1 ครั้งเท่านั้นครับ!",
                            ephemeral=True,
                        )
                        return
                    embed, comps = build_sorting_hat_prompt()
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "trivia":
                    cat = str(opts.get("category") or "all").lower()
                    cat = cat if cat in TRIVIA_CATEGORY_NAMES else "all"
                    topic = str(opts.get("topic") or "").strip()[:80]
                    mode = "kahoot" if str(opts.get("mode") or "race").lower() == "kahoot" else "race"
                    need_defer = bool(topic) or mode == "kahoot" or (not self._has_fresh_bank_trivia(cid, cat))
                    if need_defer:
                        self.respond_interaction(int_id, int_token, response_type=5)
                    q = self._pick_trivia_question(cid, cat, topic=topic)
                    tid = uuid.uuid4().hex[:8]
                    s = {
                        "id": tid,
                        "category": cat,
                        "item_category": q["category"],
                        "topic": topic,
                        "topic_label": q.get("topic_label") or "",
                        "mode": mode,
                        "int_token": int_token,
                        "q": q["q"],
                        "choices": list(q["choices"]),
                        "answer": int(q["answer"]),
                        "explain": q["explain"],
                        "solved": False,
                        "next_used": False,
                        "winner_id": None,
                        "attempted_users": set(),
                        "kahoot_answers": {},
                        "created_at": time.time(),
                    }
                    with self._lock:
                        self._trivias[tid] = s
                        self._prune(self._trivias)
                        embed, comps = self._render_trivia(s)
                    if need_defer:
                        self.edit_interaction_response(int_token, embed=embed, components=comps)
                    else:
                        self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    if mode == "kahoot" and self._games_mgr is not None:
                        self._games_mgr.schedule_kahoot_reveal(tid, int_token)
                    return
                if cmd == "spy":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🕵️ โมดูลเกมปาร์ตี้ยังไม่พร้อมครับ", ephemeral=True)
                        return
                    embed, comps = self._games_mgr.create_spy_lobby(cid, uid, uname)
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "kira":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🍎 โมดูลเกมปาร์ตี้ยังไม่พร้อมครับ", ephemeral=True)
                        return
                    embed, comps = self._games_mgr.create_kira_lobby(cid, uid, uname)
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "duel":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🪄 โมดูลเกมดวลคาถายังไม่พร้อมครับ", ephemeral=True)
                        return
                    opp_id = str(opts.get("opponent") or "").strip()
                    resolved_users = (data.get("resolved") or {}).get("users") or {}
                    opp_info = resolved_users.get(opp_id) or {}
                    with self._lock:
                        fallback_opp = self._member_names.get(opp_id, "")
                    opp_name = str(opp_info.get("global_name") or opp_info.get("username") or fallback_opp or opp_id)[:40]
                    bet_val = int(opts.get("bet")) if ("bet" in opts and opts.get("bet") is not None) else 10
                    ok_d, err_d, embed_d, comps_d = self._games_mgr.create_duel(cid, uid, uname, opp_id, opp_name, bet=bet_val)
                    if not ok_d:
                        self.respond_interaction(int_id, int_token, content=err_d, ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, embed=embed_d, components=comps_d)
                    return
                if cmd == "guesssong":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎵 โมดูลทายเพลงยังไม่พร้อมครับ", ephemeral=True)
                        return
                    genre = str(opts.get("genre") or "mix").lower()
                    concept = str(opts.get("concept") or "").strip()
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_g, err_g, emb_g, comps_g = self._games_mgr.start_guesssong_round(cid, gid, uid, uname, genre=genre, concept=concept)
                    if not ok_g:
                        self.edit_interaction_response(int_token, content=err_g)
                    else:
                        self.edit_interaction_response(int_token, embed=emb_g, components=comps_g)
                    return
                if cmd == "akinator":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🔮 โมดูล Akinator ยังไม่พร้อมครับ", ephemeral=True)
                        return
                    cat_a = str(opts.get("category") or "all").lower()
                    self.respond_interaction(int_id, int_token, response_type=5)
                    emb_a, comps_a = self._games_mgr.start_akinator(cid, uid, uname, category=cat_a)
                    self.edit_interaction_response(int_token, embed=emb_a, components=comps_a)
                    return
                if cmd == "remind":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="⏰ โมดูลตั้งเตือนยังไม่พร้อมครับ", ephemeral=True)
                        return
                    t_raw = str(opts.get("time") or "").strip()
                    r_msg = str(opts.get("message") or "").strip()
                    speak_v = bool(opts.get("voice")) if ("voice" in opts and opts.get("voice") is not None) else True
                    sec = parse_duration_str(t_raw)
                    if sec is None or not r_msg:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            content="⏰ รูปแบบเวลาไม่ถูกต้องครับ ลองใส่เช่น `10m`, `30s`, `1h`, `15 นาที`, หรือ `20:30` นะครับ",
                            ephemeral=True,
                        )
                        return
                    _item, emb_r, comps_r = self._games_mgr.create_reminder(cid, gid, uid, uname, sec, r_msg, speak_voice=speak_v)
                    self.respond_interaction(int_id, int_token, embed=emb_r, components=comps_r)
                    return
                if cmd == "pubg":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🪂 โมดูล PUBG Roulette ยังไม่พร้อมครับ", ephemeral=True)
                        return
                    m_key = str(opts.get("map") or "random").lower()
                    st_key = str(opts.get("style") or "any").lower()
                    with_c = bool(opts.get("challenge")) if ("challenge" in opts and opts.get("challenge") is not None) else True
                    emb_p, comps_p = self._games_mgr.create_pubg_roulette(uid, uname, map_key=m_key, style=st_key, with_challenge=with_c)
                    self.respond_interaction(int_id, int_token, embed=emb_p, components=comps_p)
                    return
                if cmd == "bet":
                    if self._games_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎰 โมดูลโต๊ะทายผลยังไม่พร้อมครับ", ephemeral=True)
                        return
                    q_bet = str(opts.get("question") or "").strip()
                    if not q_bet:
                        self.respond_interaction(int_id, int_token, content="🎰 กรุณาใส่หัวข้อทายผลด้วยครับ", ephemeral=True)
                        return
                    emb_b, comps_b = self._games_mgr.create_bet_table(
                        cid,
                        uid,
                        uname,
                        question=q_bet,
                        label_a=str(opts.get("yes_label") or ""),
                        label_b=str(opts.get("no_label") or ""),
                    )
                    self.respond_interaction(int_id, int_token, embed=emb_b, components=comps_b)
                    return
                if cmd == "housecup":
                    emb_hc, comps_hc = self.build_housecup_payload(guild_id=gid)
                    self.respond_interaction(int_id, int_token, embed=emb_hc, components=comps_hc)
                    return
                if cmd == "matchscore":
                    if self._stark_mgr is None:
                        self.respond_interaction(int_id, int_token, content="📸 โมดูลวิเคราะห์ภาพจบเกมยังไม่พร้อมครับ", ephemeral=True)
                        return
                    att_id = str(opts.get("image") or "").strip()
                    att_info = ((data.get("resolved") or {}).get("attachments") or {}).get(att_id) or {}
                    att_url = str(att_info.get("url") or "").strip()
                    ctype = str(att_info.get("content_type") or "image/png").split(";", 1)[0].strip().lower()
                    ok_u, _ = _is_safe_public_url(att_url)
                    if not att_url or not ok_u or not ctype.startswith("image/"):
                        self.respond_interaction(int_id, int_token, content="📸 กรุณาแนบไฟล์รูปภาพสกรีนช็อตหน้าจบเกมที่ถูกต้องนะครับ", ephemeral=True)
                        return
                    note_ms = str(opts.get("note") or "").strip()
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_ms, err_ms, emb_ms = self._stark_mgr.handle_matchscore(uid, uname, att_url, ctype, note=note_ms)
                    if not ok_ms:
                        self.edit_interaction_response(int_token, content=f"⚠️ {err_ms}")
                    else:
                        self.edit_interaction_response(int_token, embed=emb_ms)
                    return
                if cmd == "recap":
                    if self._voice_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎙️ โมดูลเสียงยังไม่พร้อมครับ", ephemeral=True)
                        return
                    act_r = str(opts.get("action") or "status").lower()
                    if act_r == "status":
                        on_r, cnt_r = self._voice_mgr.scribe_status()
                        st_txt = f"🔴 **กำลังจดบันทึกวงเม้าท์อยู่** (เก็บไปแล้ว `{cnt_r}` ประโยค)" if on_r else "⚪ โหมดบันทึกปิดอยู่ครับ (กด `/recap action:start` เพื่อเริ่ม)"
                        self.respond_interaction(int_id, int_token, content=st_txt, ephemeral=True)
                        return
                    if act_r == "start":
                        if not self._is_voice_live():
                            t_vc = ""
                            if gid:
                                with self._lock:
                                    t_vc = str((self._voice_states.get(str(gid)) or {}).get(uid) or "")
                            if not t_vc or not gid:
                                self.respond_interaction(int_id, int_token, content="🎧 กรุณาเข้าห้องเสียงก่อนแล้วค่อยสั่ง `/recap action:start` นะครับ", ephemeral=True)
                                return
                            self.respond_interaction(int_id, int_token, response_type=5)
                            ok_j, msg_j = self._voice_mgr.join_channel(str(gid), t_vc, text_channel_id=cid, play_chime=False)
                            if not ok_j:
                                self.edit_interaction_response(int_token, content=f"⚠️ {msg_j}")
                                return
                            self._voice_mgr.start_scribe()
                            self.edit_interaction_response(
                                int_token,
                                embed={
                                    "title": "🔴 เปิดโหมดจดบันทึก Daily Prophet Voice Recap แล้ว!",
                                    "description": "เพื่อความเป็นส่วนตัว: ระบบกำลังถอดข้อความสนทนาในห้องเสียงชั่วคราวใน RAM (ไม่บันทึกไฟล์เสียง)\nเมื่อคุยจบให้พิมพ์ **`/recap action:stop`** เพื่อตีพิมพ์ข่าวหน้าหนึ่งและลบข้อมูลทิ้งทันทีครับ!",
                                    "color": 0xEF4444,
                                },
                            )
                            return
                        self._voice_mgr.start_scribe()
                        self.respond_interaction(
                            int_id,
                            int_token,
                            embed={
                                "title": "🔴 เปิดโหมดจดบันทึก Daily Prophet Voice Recap แล้ว!",
                                "description": "เพื่อความเป็นส่วนตัว: ระบบกำลังถอดข้อความสนทนาในห้องเสียงชั่วคราวใน RAM (ไม่บันทึกไฟล์เสียง)\nเมื่อคุยจบให้พิมพ์ **`/recap action:stop`** เพื่อตีพิมพ์ข่าวหน้าหนึ่งและลบข้อมูลทิ้งทันทีครับ!",
                                "color": 0xEF4444,
                            },
                        )
                        return
                    if act_r == "stop":
                        self.respond_interaction(int_id, int_token, response_type=5)
                        entries = self._voice_mgr.stop_scribe()
                        emb_rec = build_voice_recap_embed(entries, self._llm_fn) if callable(build_voice_recap_embed) else {"title": "🗞️ Recap", "description": f"บันทึกได้ {len(entries)} ประโยค", "color": COLOR_GOLD}
                        self.edit_interaction_response(int_token, embed=emb_rec)
                        return
                if cmd in ("wanted", "prophet"):
                    if self._stark_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎨 โมดูลสร้างโปสเตอร์ยังไม่พร้อมครับ", ephemeral=True)
                        return
                    t_uid = str(opts.get("user") or uid).strip()
                    res_u = ((data.get("resolved") or {}).get("users") or {}).get(t_uid) or {}
                    with self._lock:
                        fb_nm = self._member_names.get(t_uid, "")
                    t_name = str(res_u.get("global_name") or res_u.get("username") or fb_nm or t_uid)[:40]
                    av_h = str(res_u.get("avatar") or "").strip()
                    av_url = f"https://cdn.discordapp.com/avatars/{t_uid}/{av_h}.png?size=512" if av_h else ""
                    self.respond_interaction(int_id, int_token, response_type=5)
                    try:
                        if cmd == "wanted":
                            png, fname, emb_p = self._stark_mgr.build_poster_png(
                                "wanted", t_uid, t_name, avatar_url=av_url, text1=str(opts.get("crime") or ""), text2=str(opts.get("bounty") or "")
                            )
                        else:
                            png, fname, emb_p = self._stark_mgr.build_poster_png(
                                "prophet", t_uid, t_name, avatar_url=av_url, text1=str(opts.get("headline") or ""), text2=str(opts.get("subtext") or "")
                            )
                        ok_up = self.edit_interaction_response_with_file(int_token, png, fname, embed=emb_p)
                        if not ok_up:
                            self.edit_interaction_response(int_token, content="⚠️ อัปโหลดรูปโปสเตอร์ขึ้น Discord ไม่สำเร็จครับ")
                    except Exception as exc:
                        self.edit_interaction_response(int_token, content=f"⚠️ สร้างโปสเตอร์ไม่สำเร็จ: {exc}")
                    return
                if cmd == "translate":
                    if self._voice_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🌐 โมดูลเสียงยังไม่พร้อมครับ", ephemeral=True)
                        return
                    tgt_lang = str(opts.get("target") or "off").lower()
                    if tgt_lang == "off":
                        self._voice_mgr.set_translate_mode(None)
                        self.respond_interaction(int_id, int_token, content="⏹️ ปิดโหมดล่ามแปลภาษาสดเรียบร้อยแล้วครับ!")
                        return
                    if tgt_lang not in TRANSLATE_LANG_CONFIG:
                        self.respond_interaction(int_id, int_token, content="🌐 ไม่รองรับภาษานี้ครับ", ephemeral=True)
                        return
                    cfg_tr = TRANSLATE_LANG_CONFIG[tgt_lang]
                    if not self._is_voice_live():
                        t_vc = ""
                        if gid:
                            with self._lock:
                                t_vc = str((self._voice_states.get(str(gid)) or {}).get(uid) or "")
                        if not t_vc or not gid:
                            self.respond_interaction(int_id, int_token, content="🎧 กรุณาเข้าห้องเสียงก่อนแล้วค่อยเปิด `/translate` นะครับ", ephemeral=True)
                            return
                        self.respond_interaction(int_id, int_token, response_type=5)
                        ok_j, msg_j = self._voice_mgr.join_channel(str(gid), t_vc, text_channel_id=cid, play_chime=False)
                        if not ok_j:
                            self.edit_interaction_response(int_token, content=f"⚠️ {msg_j}")
                            return
                        self._voice_mgr.set_translate_mode(tgt_lang, text_channel_id=cid)
                        self.edit_interaction_response(
                            int_token,
                            embed={
                                "title": "🌐 เปิดโหมดล่ามแปลภาษาสด (Voice-to-Voice) แล้ว!",
                                "description": f"• **ภาษาปลายทาง:** {cfg_tr['label']}\n• พูดใส่ไมค์ได้เลย ผมจะแปลและพูดออกห้องเสียงพร้อมขึ้นซับในห้องนี้ให้ทันที!\n• ปิดโหมดได้ด้วย `/translate target:off` หรือพูดว่า **`จราวิส ปิดโหมดแปล`**",
                                "color": COLOR_CYAN,
                            },
                        )
                        return
                    self._voice_mgr.set_translate_mode(tgt_lang, text_channel_id=cid)
                    self.respond_interaction(
                        int_id,
                        int_token,
                        embed={
                            "title": "🌐 เปิดโหมดล่ามแปลภาษาสด (Voice-to-Voice) แล้ว!",
                            "description": f"• **ภาษาปลายทาง:** {cfg_tr['label']}\n• พูดใส่ไมค์ได้เลย ผมจะแปลและพูดออกห้องเสียงพร้อมขึ้นซับในห้องนี้ให้ทันที!\n• ปิดโหมดได้ด้วย `/translate target:off` หรือพูดว่า **`จราวิส ปิดโหมดแปล`**",
                            "color": COLOR_CYAN,
                        },
                    )
                    return
                if cmd == "say":
                    if self._stark_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🗣️ โมดูลแปลและออกเสียงยังไม่พร้อมครับ", ephemeral=True)
                        return
                    lang_s = str(opts.get("lang") or "vi").lower()
                    txt_s = str(opts.get("text") or "").strip()
                    speak_vc = bool(opts.get("voice")) if ("voice" in opts and opts.get("voice") is not None) else True
                    if not txt_s:
                        self.respond_interaction(int_id, int_token, content="🗣️ กรุณาใส่คำหรือประโยคที่อยากแปลด้วยครับ", ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_s, err_s, emb_s, comps_s, mp3_b, fname_s, trans_txt, v_name = self._stark_mgr.handle_say(uid, uname, txt_s, lang_s)
                    if not ok_s:
                        self.edit_interaction_response(int_token, content=f"⚠️ {err_s}")
                        return
                    if mp3_b:
                        self.edit_interaction_response_with_file(
                            int_token, mp3_b, fname_s, embed=emb_s, components=comps_s, mime_type="audio/mpeg"
                        )
                    else:
                        self.edit_interaction_response(int_token, embed=emb_s, components=comps_s)
                    if speak_vc and self._is_voice_live() and trans_txt and v_name:
                        cfg_say = TRANSLATE_LANG_CONFIG.get(lang_s) or {}
                        threading.Thread(
                            target=self._voice_mgr.speak_foreign_tts,
                            args=(trans_txt, v_name, lang_s != "th"),
                            kwargs={"alt_voice": cfg_say.get("alt_voice", ""), "gtts_lang": cfg_say.get("gtts", "")},
                            daemon=True,
                            name="jarvis_say_vc",
                        ).start()
                    return
                if cmd == "leaderboard":
                    self.respond_interaction(int_id, int_token, embed=self.build_leaderboard_embed())
                    return
                if cmd == "clear":
                    with self._lock:
                        crole = self._channel_to_role.get(cid)
                    if not is_owner and crole not in PUBLIC_HANGOUT_ROLES:
                        self.respond_interaction(int_id, int_token, content="🛡️ ห้องนี้สงวนสิทธิ์เคลียร์แชทเฉพาะ 🪄 Headmaster เท่านั้นครับ (ใช้ได้ในโซนห้องนั่งเล่น/มีม/นัดเกม)", ephemeral=True)
                        return
                    keep_emb = opts.get("keep_embeds") if "keep_embeds" in opts else None
                    deleted = self.clear_channel_messages(cid, int(opts.get("amount") or 100), keep_bot_embeds=keep_emb)
                    note = "เก็บป้าย Embed และข้อความปักหมุดไว้แล้ว" if keep_emb else "ลบป้ายเกม/เพลงเรียบร้อย • เก็บข้อความปักหมุดไว้แล้ว"
                    self.respond_interaction(int_id, int_token, content=f"🧹 เคลียร์แชทเรียบร้อย (ลบไป {deleted} ข้อความ • {note}ครับ)", ephemeral=True)
                    return
                if cmd == "join":
                    if self._voice_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎙️ โมดูลเสียงยังไม่ได้ติดตั้งครับ", ephemeral=True)
                        return
                    target_vc = str(opts.get("channel") or "").strip()
                    if not target_vc and gid:
                        with self._lock:
                            target_vc = str((self._voice_states.get(str(gid)) or {}).get(uid) or "")
                    if not target_vc or not gid:
                        self.respond_interaction(int_id, int_token, content="🎧 กรุณาเข้าห้องเสียงก่อนแล้วค่อยพิมพ์ `/join` (หรือเลือกห้องเสียงจากตัวเลือกในคำสั่ง) ครับ", ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_v, msg_v = self._voice_mgr.join_channel(str(gid), target_vc, text_channel_id=cid)
                    self.edit_interaction_response(int_token, content=f"🎙️ {msg_v}" if ok_v else f"⚠️ {msg_v}")
                    return
                if cmd in ("leave", "quit"):
                    if self._voice_mgr is None or getattr(self._voice_mgr, "_vc", None) is None:
                        self.respond_interaction(int_id, int_token, content="🔇 ตอนนี้ไม่ได้อยู่ในห้องเสียงครับ", ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_v, msg_v = self._voice_mgr.leave_channel()
                    self.edit_interaction_response(int_token, content=f"🔇 {msg_v}")
                    return
                if cmd == "play":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if self._voice_mgr is None or music_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎵 โมดูลเปิดเพลงยังไม่ได้ติดตั้งครับ (`pip install yt-dlp`)", ephemeral=True)
                        return
                    query_str = str(opts.get("query") or "").strip()
                    if not query_str:
                        self.respond_interaction(int_id, int_token, content="🎵 กรุณาใส่ชื่อเพลงหรือลิงก์ YouTube ด้วยครับ", ephemeral=True)
                        return
                    target_vc = ""
                    if gid:
                        with self._lock:
                            target_vc = str((self._voice_states.get(str(gid)) or {}).get(uid) or "")
                    need_join = not self._is_voice_live()
                    if need_join and (not target_vc or not gid):
                        self.respond_interaction(int_id, int_token, content="🎧 กรุณาเข้าห้องเสียงก่อนแล้วค่อยพิมพ์ `/play` นะครับ เดี๋ยวผมตามเข้าไปเปิดให้ทันที!", ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, response_type=5)
                    pre_extracted: List[Any] = [None]
                    extract_thread: Optional[threading.Thread] = None
                    if need_join and hasattr(music_mgr, "_extract_cached"):
                        def _bg_extract_play() -> None:
                            try:
                                pre_extracted[0] = music_mgr._extract_cached(query_str, requester_id=uid, requester_name=uname)
                            except Exception:
                                pre_extracted[0] = None
                        extract_thread = threading.Thread(target=_bg_extract_play, daemon=True, name="jarvis_play_prefetch")
                        extract_thread.start()
                    if need_join:
                        ok_j, msg_j = self._voice_mgr.join_channel(str(gid), target_vc, text_channel_id=cid, play_chime=False)
                        if not ok_j:
                            self.edit_interaction_response(int_token, content=f"⚠️ {msg_j}")
                            return
                    if extract_thread is not None:
                        extract_thread.join(timeout=8.0)
                    try:
                        if pre_extracted[0] is not None:
                            ok_m, msg_m, tr_m, ql_m = music_mgr.enqueue_and_play(
                                query_str, requester_id=uid, requester_name=uname, pre_extracted_tracks=pre_extracted[0]
                            )
                        else:
                            ok_m, msg_m, tr_m, ql_m = music_mgr.enqueue_and_play(query_str, requester_id=uid, requester_name=uname)
                    except Exception as exc:
                        ok_m, msg_m, tr_m, ql_m = False, f"เปิดเพลงไม่สำเร็จ: {exc}", None, 0
                    if not ok_m:
                        self.edit_interaction_response(int_token, content=f"⚠️ {msg_m}")
                        return
                    is_queued_only = tr_m is not None and music_mgr.current_track is not tr_m
                    if is_queued_only and hasattr(music_mgr, "build_queued_payload"):
                        embed, comps = music_mgr.build_queued_payload(tr_m, position=max(1, ql_m))
                        self.edit_interaction_response(int_token, content="", embed=embed, components=comps)
                    else:
                        embed, comps = music_mgr.build_now_playing_payload()
                        self.edit_interaction_response(int_token, content=f"🎵 {msg_m}", embed=embed, components=comps)
                    return
                if cmd == "skip":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if music_mgr is None or getattr(self._voice_mgr, "_vc", None) is None:
                        self.respond_interaction(int_id, int_token, content="🔇 ตอนนี้บอทไม่ได้อยู่ในห้องเสียงครับ", ephemeral=True)
                        return
                    self.respond_interaction(int_id, int_token, response_type=5)
                    ok_s, msg_s = music_mgr.skip()
                    embed, comps = music_mgr.build_now_playing_payload()
                    self.edit_interaction_response(int_token, content=f"⏭️ {msg_s}", embed=embed if ok_s else None, components=comps if ok_s else None)
                    return
                if cmd == "pause":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if music_mgr is None or not music_mgr.is_active:
                        self.respond_interaction(int_id, int_token, content="🔇 ตอนนี้ไม่มีเพลงเล่นอยู่ครับ", ephemeral=True)
                        return
                    ok_p, msg_p = music_mgr.toggle_pause()
                    embed, comps = music_mgr.build_now_playing_payload()
                    self.respond_interaction(int_id, int_token, content=msg_p, embed=embed if ok_p else None, components=comps if ok_p else None)
                    return
                if cmd == "stop":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if music_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🔇 ตอนนี้ไม่ได้เปิดเพลงอยู่ครับ", ephemeral=True)
                        return
                    ok_st, msg_st = music_mgr.stop()
                    self.respond_interaction(int_id, int_token, content=msg_st, ephemeral=not ok_st)
                    return
                if cmd == "queue":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if music_mgr is None:
                        self.respond_interaction(int_id, int_token, content="🎵 โมดูลเพลงยังไม่พร้อมครับ", ephemeral=True)
                        return
                    embed, comps = music_mgr.build_now_playing_payload()
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                    return
                if cmd == "volume":
                    music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                    if music_mgr is None or getattr(self._voice_mgr, "_vc", None) is None:
                        self.respond_interaction(int_id, int_token, content="🔇 ตอนนี้บอทไม่ได้อยู่ในห้องเสียงครับ", ephemeral=True)
                        return
                    _ok_v, vol_pct = music_mgr.set_volume(int(opts.get("percent") or 55))
                    self.respond_interaction(int_id, int_token, content=f"🔊 ปรับความดังเสียงเพลงเป็น **`{vol_pct}%`** เรียบร้อยแล้วครับ!")
                    return

        # ---- Public Interactive Buttons ----
        if int_type == 3:
            custom_id = str(data.get("custom_id") or "")
            if custom_id.startswith(("jarvis:party:", "friday:party:")):
                parts = custom_id.split(":", 3)
                if len(parts) == 4 and parts[3] in ("join", "maybe", "leave"):
                    with self._lock:
                        p = self._parties.get(parts[2])
                        if not p:
                            self.respond_interaction(int_id, int_token, content="⏳ การ์ดนัดตี้นี้หมดอายุแล้วครับ", ephemeral=True)
                            return
                        was_in = uid in p[parts[3]]
                        for b in ("join", "maybe", "leave"):
                            if uid in p[b]:
                                p[b].remove(uid)
                        if not was_in:
                            p[parts[3]].append(uid)
                        embed, comps = self._render_party(p)
                    self.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                    return
            if custom_id.startswith(("jarvis:poll:", "friday:poll:")):
                parts = custom_id.split(":", 3)
                if len(parts) == 4 and parts[3].isdigit():
                    idx = int(parts[3])
                    with self._lock:
                        poll = self._polls.get(parts[2])
                        if not poll or not (0 <= idx < len(poll["options"])):
                            self.respond_interaction(int_id, int_token, content="⏳ โพลนี้หมดอายุแล้วครับ", ephemeral=True)
                            return
                        if poll["votes"].get(uid) == idx:
                            poll["votes"].pop(uid, None)
                        else:
                            poll["votes"][uid] = idx
                        embed, comps = self._render_poll(poll)
                    self.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                    return
            if custom_id.startswith(("jarvis:sort:", "friday:sort:")):
                with self._lock:
                    existing = self._user_houses.get(uid, "")
                    rmap = dict(self._house_role_ids)
                if existing in HOGWARTS_HOUSES:
                    self.respond_interaction(
                        int_id,
                        int_token,
                        content=f"🪄 หมวกคัดสรรตัดสินใจไปแล้วครับคุณ <@{uid}> — คุณสังกัดบ้าน **{HOGWARTS_HOUSES[existing]['name']}** ถาวรแล้ว ไม่สามารถเลือกซ้ำหรือย้ายบ้านได้ครับ!",
                        ephemeral=True,
                    )
                    return
                choice = custom_id.split(":", 2)[2].lower()
                if choice not in HOGWARTS_HOUSES:
                    choice = _RNG.choice(list(HOGWARTS_HOUSES.keys()))
                h = HOGWARTS_HOUSES[choice]
                rid = rmap.get(choice, "")
                assigned = False
                if gid and rid:
                    for ok, orid in rmap.items():
                        if ok != choice and orid:
                            self._rest("DELETE", f"/guilds/{gid}/members/{uid}/roles/{orid}")
                    assigned = self._rest("PUT", f"/guilds/{gid}/members/{uid}/roles/{rid}") is not None
                with self._lock:
                    self._user_houses[uid] = choice
                    self._save_state_unlocked()
                    room_id = self._role_to_channel.get("hangout_general", "")
                    welcome_id = self._role_to_channel.get("welcome", "")
                rline = f"\nระบบได้มอบยศ <@&{rid}> ให้เรียบร้อยแล้วครับ!" if assigned and rid else ""
                next_warps = [f"<#{c}>" for c in (welcome_id, room_id) if c]
                next_line = f"\n\n⚡ แวะดูคู่มือคำสั่งหรือคุยกับเพื่อนต่อได้ที่ {' • '.join(next_warps)}" if next_warps else ""
                self.respond_interaction(
                    int_id,
                    int_token,
                    embed={
                        "title": f"🪄 หมวกคัดสรรประกาศผล — {h['name']}!",
                        "description": f"ยินดีต้อนรับคุณ <@{uid}> เข้าสู่บ้าน **{h['name']}**!\n*{h['trait']}*{rline}{next_line}",
                        "color": h["color"],
                        "footer": {"text": "Hogwarts Sorting Ceremony • J.A.R.V.I.S. 24/7 (เห็นเฉพาะคุณ)"},
                    },
                    ephemeral=True,
                )
                return
            if custom_id.startswith(("jarvis:trivia:", "friday:trivia:")):
                parts = custom_id.split(":", 3)
                if len(parts) == 4 and parts[3].isdigit():
                    idx = int(parts[3])
                    with self._lock:
                        s = self._trivias.get(parts[2])
                        if not s:
                            self.respond_interaction(int_id, int_token, content="⏳ ข้อนี้หมดอายุแล้วครับ", ephemeral=True)
                            return
                        if s["solved"]:
                            self.respond_interaction(int_id, int_token, content="⚡ ข้อนี้ปิดคดีไปแล้วครับ กด **🎯 ข้อถัดไป** ได้เลย!", ephemeral=True)
                            return
                        if uid in s["attempted_users"]:
                            self.respond_interaction(int_id, int_token, content="⏳ คุณตอบข้อนี้ไปแล้วครับ", ephemeral=True)
                            return
                        s["attempted_users"].add(uid)
                        if s.get("mode") == "kahoot":
                            disp_nm = self._get_preferred_name(uid, uname)
                            s.setdefault("kahoot_answers", {})[uid] = (idx, time.time(), disp_nm)
                            self.respond_interaction(
                                int_id,
                                int_token,
                                content=f"🔒 บันทึกคำตอบตัวเลือก **{CHOICE_LABELS[idx]}** ของคุณเรียบร้อย! รอเฉลยพร้อมกันเมื่อครบเวลาครับ",
                                ephemeral=True,
                            )
                            return
                        if idx == s["answer"]:
                            s["solved"], s["winner_id"] = True, uid
                            disp_nm = self._get_preferred_name(uid, uname)
                            e = self._scores.setdefault(uid, {"name": disp_nm, "points": 0, "correct": 0})
                            e["name"], e["points"], e["correct"] = disp_nm, int(e.get("points", 0)) + 10, int(e.get("correct", 0)) + 1
                            self._save_state_unlocked()
                            embed, comps = self._render_trivia(s)
                            self.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                            return
                    self.respond_interaction(int_id, int_token, content=f"❌ ตัวเลือก **{CHOICE_LABELS[idx]}** ยังไม่ถูกครับคุณ {uname} — ให้เพื่อนชิงแต้มต่อได้เลย!", ephemeral=True)
                    return
            if custom_id.startswith("jarvis:trivia_giveup:"):
                tid_g = custom_id.split(":", 2)[2]
                with self._lock:
                    s_g = self._trivias.get(tid_g)
                    if not s_g:
                        self.respond_interaction(int_id, int_token, content="⏳ ข้อนี้หมดอายุแล้วครับ พิมพ์ `/trivia` ใหม่ได้เลย!", ephemeral=True)
                        return
                    if s_g["solved"]:
                        self.respond_interaction(int_id, int_token, content="⚡ ข้อนี้เฉลยไปแล้วครับ กด **🎯 ข้อถัดไป** ได้เลย!", ephemeral=True)
                        return
                    s_g["solved"] = True
                    s_g["gave_up"] = True
                    s_g["winner_id"] = None
                    embed_g, comps_g = self._render_trivia(s_g)
                self.respond_interaction(int_id, int_token, response_type=7, embed=embed_g, components=comps_g)
                return
            if custom_id.startswith("jarvis:trivia_reveal:"):
                tid_r = custom_id.split(":", 2)[2]
                if self._games_mgr is not None:
                    res_r = self._games_mgr.finish_kahoot_round(tid_r, int_token="")
                    if res_r is not None:
                        embed_r, comps_r = res_r
                        self.respond_interaction(int_id, int_token, response_type=7, embed=embed_r, components=comps_r)
                        return
                self.respond_interaction(int_id, int_token, content="⚡ ข้อนี้เฉลยไปแล้วครับ!", ephemeral=True)
                return
            if custom_id.startswith(("jarvis:trivia_next:", "friday:trivia_next:")):
                parts = custom_id.split(":")
                cat = (parts[2] if len(parts) >= 3 else "all").lower()
                cat = cat if cat in TRIVIA_CATEGORY_NAMES else "all"
                prev_tid = parts[3] if len(parts) >= 4 else ""
                src_msg = interaction.get("message") or {}
                src_mid = str(src_msg.get("id") or "")

                with self._lock:
                    prev_session = self._trivias.get(prev_tid) if prev_tid else None
                    already_used = bool(
                        (src_mid and src_mid in self._used_trivia_next)
                        or (prev_session and prev_session.get("next_used"))
                    )
                    if already_used:
                        self.respond_interaction(
                            int_id,
                            int_token,
                            content="⏳ ข้อนี้กดเปิดข้อถัดไปแล้วครับ เลื่อนลงไปตอบข้อล่าสุดด้านล่างได้เลย!",
                            ephemeral=True,
                        )
                        return
                    if src_mid:
                        self._used_trivia_next.add(src_mid)
                        if len(self._used_trivia_next) > 200:
                            self._used_trivia_next.pop()
                    prev_embed, prev_comps = None, None
                    next_topic = ""
                    next_mode = "race"
                    if prev_session:
                        prev_session["next_used"] = True
                        next_topic = str(prev_session.get("topic") or "")
                        next_mode = str(prev_session.get("mode") or "race")
                        prev_embed, prev_comps = self._render_trivia(prev_session)

                need_defer_next = bool(next_topic) or next_mode == "kahoot" or (not self._has_fresh_bank_trivia(cid, cat))
                if need_defer_next:
                    self.respond_interaction(int_id, int_token, response_type=5)

                # Disable the '🎯 ข้อถัดไป' button on the previous card so nobody can click it again
                if cid and src_mid:
                    if prev_embed and prev_comps:
                        patch_payload: Dict[str, Any] = {"embeds": [prev_embed], "components": prev_comps}
                    else:
                        patch_payload = {
                            "components": [{"type": 1, "components": [
                                {"type": 2, "style": 2, "label": "✅ เปิดข้อถัดไปแล้ว", "custom_id": f"jarvis:trivia_next:{cat}:done", "disabled": True},
                                {"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"},
                            ]}]
                        }
                    self._rest("PATCH", f"/channels/{cid}/messages/{src_mid}", payload=patch_payload)

                q = self._pick_trivia_question(cid, cat, topic=next_topic)
                tid = uuid.uuid4().hex[:8]
                s = {
                    "id": tid,
                    "category": cat,
                    "item_category": q["category"],
                    "topic": next_topic,
                    "topic_label": q.get("topic_label") or "",
                    "mode": next_mode,
                    "int_token": int_token,
                    "q": q["q"],
                    "choices": list(q["choices"]),
                    "answer": int(q["answer"]),
                    "explain": q["explain"],
                    "solved": False,
                    "next_used": False,
                    "winner_id": None,
                    "attempted_users": set(),
                    "kahoot_answers": {},
                    "created_at": time.time(),
                }
                with self._lock:
                    self._trivias[tid] = s
                    self._prune(self._trivias)
                    embed, comps = self._render_trivia(s)
                if need_defer_next:
                    self.edit_interaction_response(int_token, embed=embed, components=comps)
                else:
                    self.respond_interaction(int_id, int_token, embed=embed, components=comps)
                if next_mode == "kahoot" and self._games_mgr is not None:
                    self._games_mgr.schedule_kahoot_reveal(tid, int_token)
                return
            if custom_id.startswith("jarvis:spy:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_spy_button(custom_id, int_id, int_token, uid, uname)
                return
            if custom_id.startswith("jarvis:kira:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_kira_button(custom_id, int_id, int_token, uid, uname)
                return
            if custom_id.startswith("jarvis:duel:"):
                if self._games_mgr is not None:
                    src_mid_d = str((interaction.get("message") or {}).get("id") or "")
                    self._games_mgr.handle_duel_button(custom_id, int_id, int_token, uid, uname, src_mid=src_mid_d, cid=cid)
                return
            if custom_id.startswith("jarvis:gsong:"):
                if self._games_mgr is not None:
                    src_mid_g = str((interaction.get("message") or {}).get("id") or "")
                    self._games_mgr.handle_guesssong_button(custom_id, int_id, int_token, uid, uname, cid=cid, src_mid=src_mid_g)
                return
            if custom_id.startswith("jarvis:akin:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_akinator_button(custom_id, int_id, int_token, uid, uname)
                return
            if custom_id.startswith("jarvis:remind:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_remind_button(custom_id, int_id, int_token, uid)
                return
            if custom_id.startswith("jarvis:pubg:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_pubg_button(custom_id, int_id, int_token)
                return
            if custom_id.startswith("jarvis:bet:"):
                if self._games_mgr is not None:
                    self._games_mgr.handle_bet_button(custom_id, int_id, int_token, uid, uname)
                return
            if custom_id == "jarvis:housecup:refresh":
                emb_hc, comps_hc = self.build_housecup_payload(guild_id=gid)
                self.respond_interaction(int_id, int_token, response_type=7, embed=emb_hc, components=comps_hc)
                return
            if custom_id.startswith("jarvis:say:"):
                if self._stark_mgr is not None:
                    self._stark_mgr.handle_say_button(custom_id, int_id, int_token)
                return
            if custom_id in ("jarvis:leaderboard", "friday:leaderboard"):
                self.respond_interaction(int_id, int_token, embed=self.build_leaderboard_embed(), ephemeral=True)
                return
            if custom_id == "jarvis:invite_copy" or custom_id.startswith("jarvis:invite_copy:"):
                code = custom_id.split(":", 2)[2].strip() if custom_id.startswith("jarvis:invite_copy:") else ""
                if code and re.fullmatch(r"[A-Za-z0-9-]+", code):
                    invite_url = f"https://discord.gg/{code}"
                else:
                    invite_url = (os.getenv("DISCORD_INVITE_URL") or DEFAULT_PERMANENT_INVITE_URL).strip()
                self.respond_interaction(int_id, int_token, content=invite_url, ephemeral=True)
                return
            if custom_id.startswith("jarvis:music:"):
                action = custom_id.split(":", 2)[2].lower()
                music_mgr = getattr(self._voice_mgr, "music", None) if self._voice_mgr is not None else None
                if music_mgr is None:
                    self.respond_interaction(int_id, int_token, content="🎵 โมดูลเพลงยังไม่พร้อมครับ", ephemeral=True)
                    return
                if action == "queue_view":
                    embed, _comps = music_mgr.build_now_playing_payload()
                    self.respond_interaction(int_id, int_token, embed=embed, ephemeral=True)
                    return
                if action == "skip":
                    self.respond_interaction(int_id, int_token, response_type=6)
                    _ok, msg_s = music_mgr.skip()
                    embed, comps = music_mgr.build_now_playing_payload()
                    self.edit_interaction_response(int_token, content=f"⏭️ {msg_s}", embed=embed, components=comps)
                    return
                status_note = ""
                if action == "toggle":
                    _ok, status_note = music_mgr.toggle_pause()
                elif action == "loop":
                    _ok, loop_on = music_mgr.toggle_loop()
                    status_note = f"🔁 โหมดวนซ้ำ: **{'เปิด' if loop_on else 'ปิด'}**"
                elif action == "stop":
                    _ok, status_note = music_mgr.stop()
                embed, comps = music_mgr.build_now_playing_payload()
                self.respond_interaction(int_id, int_token, response_type=7, content=status_note, embed=embed, components=comps)
                return

        # ---- TIER 1 FOUNDER-ONLY INTERACTIONS ----
        if not is_owner:
            self.respond_interaction(int_id, int_token, content="🛡️ คำสั่งควบคุม J.A.R.V.I.S. สงวนสิทธิ์เฉพาะ 🪄 Headmaster เท่านั้นครับ", ephemeral=True)
            return

        if int_type == 2:
            cmd = str(data.get("name") or "").lower()
            opts = {o.get("name"): o.get("value") for o in (data.get("options") or [])}
            if cmd == "status":
                comps = [{"type": 1, "components": [
                    {"type": 2, "style": 1, "label": "🔄 รีเฟรช", "custom_id": "jarvis:refresh_status"},
                    {"type": 2, "style": 4, "label": "🧹 เคลียร์แชท", "custom_id": "jarvis:clear_chat"},
                ]}]
                self.respond_interaction(int_id, int_token, embed=self.build_status_embed(), components=comps)
                return
            if cmd == "brief":
                self.respond_interaction(int_id, int_token, embed=self.build_status_embed())
                return
            if cmd == "vibe":
                m_vibe = self.set_vibe_mode(str(opts.get("mode") or "savage"))
                if m_vibe == "savage":
                    self.respond_interaction(
                        int_id,
                        int_token,
                        embed={
                            "title": "🔥 เปิดโหมดปากแซ่บ (เพื่อนซี้ตัวตึง) แล้ว!",
                            "description": "ปลดล็อกโหมด **มึง/กู ปากแซ่บ กวนตีนแต่สมองยัง 120B** เรียบร้อยครับท่าน!\nลองเรียกคุยในแชทหรือห้องเสียงดูได้เลย (สลับกลับโหมดสุภาพได้ด้วย `/vibe mode:classy`)",
                            "color": 0xEF4444,
                        },
                    )
                else:
                    self.respond_interaction(
                        int_id,
                        int_token,
                        embed={
                            "title": "🎩 สลับกลับโหมดผู้ดี Stark แล้วครับ",
                            "description": "กลับมาโหมดสุภาพสุขุมปนกวนเบาๆ สไตล์ J.A.R.V.I.S. ต้นฉบับเรียบร้อยครับท่าน (เปิดโหมดปากแซ่บอีกทีด้วย `/vibe mode:savage`)",
                            "color": COLOR_CYAN,
                        },
                    )
                return
            if cmd == "clear":
                keep_emb = opts.get("keep_embeds") if "keep_embeds" in opts else None
                deleted = self.clear_channel_messages(cid, int(opts.get("amount") or 100), keep_bot_embeds=keep_emb)
                note = "เก็บป้าย Embed และข้อความปักหมุดไว้แล้ว" if keep_emb else "ลบป้ายเกม/เพลงเรียบร้อย • เก็บข้อความปักหมุดไว้แล้ว"
                self.respond_interaction(int_id, int_token, content=f"🧹 เคลียร์แชทเรียบร้อย (ลบไป {deleted} ข้อความ • {note}ครับ)", ephemeral=True)
                return
            if cmd == "sandbox":
                code = str(opts.get("code") or "")
                self.respond_interaction(int_id, int_token, embed=self._format_sandbox_embed(code, run_isolated_sandbox(code)))
                return
            if cmd == "announce":
                with self._lock:
                    tchan = self._role_to_channel.get("announce") or cid
                title, body = str(opts.get("title") or "ประกาศจาก SANIOR’s 9¾")[:200], str(opts.get("message") or "")[:3500]
                ping = f"<@&{self._auto_role_id}>" if (bool(opts.get("ping_friends", False)) and self._auto_role_id) else ""
                sent = self.send_message(tchan, content=ping, embed={"title": f"🗞️ THE DAILY PROPHET — {title}", "description": body, "color": COLOR_GOLD, "footer": {"text": f"ประกาศโดย 🪄 Headmaster • ผ่าน J.A.R.V.I.S. • {time.strftime('%d %b %Y • %H:%M')}"}})
                self.respond_interaction(int_id, int_token, content=f"✅ ตีพิมพ์ประกาศลงห้อง <#{tchan}> เรียบร้อยครับท่าน!" if sent else "❌ ส่งประกาศไม่สำเร็จ", ephemeral=True)
                return
            if cmd == "pc":
                if gid is not None and cid not in self._private_channel_ids:
                    self.respond_interaction(
                        int_id,
                        int_token,
                        content="🛡️ เพื่อความปลอดภัย คำสั่งรีโมตคุมเครื่อง `/pc` ใช้ได้เฉพาะในห้องลับส่วนตัว (เช่น `⚡┃arc-command`) หรือ DM เท่านั้นครับท่าน",
                        ephemeral=True,
                    )
                    return
                if self._stark_mgr is None:
                    self.respond_interaction(int_id, int_token, content="🖥️ โมดูล Stark PC Remote ยังไม่พร้อมครับ", ephemeral=True)
                    return
                act_pc = str(opts.get("action") or "stats").lower()
                if act_pc == "stats":
                    self.respond_interaction(int_id, int_token, embed=collect_pc_telemetry_embed())
                    return
                if act_pc == "screenshot":
                    self.respond_interaction(int_id, int_token, response_type=5)
                    try:
                        shot_png = capture_pc_screenshot_png()
                        emb_sc = {
                            "title": "📸 Stark Mainframe — Live Desktop Snapshot",
                            "color": COLOR_CYAN,
                            "image": {"url": "attachment://stark_desktop.png"},
                            "footer": {"text": f"ถ่ายเมื่อ {time.strftime('%H:%M:%S')} • เฉพาะห้องลับ Founder"},
                        }
                        ok_s = self.edit_interaction_response_with_file(int_token, shot_png, "stark_desktop.png", embed=emb_sc)
                        if not ok_s:
                            self.edit_interaction_response(int_token, content="⚠️ อัปโหลดภาพหน้าจอไม่สำเร็จครับท่าน")
                    except Exception as exc:
                        self.edit_interaction_response(int_token, content=f"⚠️ แคปหน้าจอไม่สำเร็จ: {exc}")
                    return
                if act_pc == "shutdown_timer":
                    mins_pc = int(opts.get("minutes") or 30)
                    emb_ap, comps_ap = self._stark_mgr.create_pc_shutdown_approval(uid, mins_pc)
                    self.respond_interaction(int_id, int_token, embed=emb_ap, components=comps_ap)
                    return
                if act_pc == "cancel_shutdown":
                    _ok_c, msg_c = self._stark_mgr.cancel_pc_shutdown()
                    self.respond_interaction(int_id, int_token, content=msg_c)
                    return

        if int_type == 3:
            custom_id = str(data.get("custom_id") or "")
            if custom_id.startswith("jarvis:pc:"):
                if self._stark_mgr is not None:
                    self._stark_mgr.handle_pc_button(custom_id, int_id, int_token, uid)
                return
            if custom_id == "jarvis:refresh_status":
                comps = [{"type": 1, "components": [
                    {"type": 2, "style": 1, "label": "🔄 รีเฟรช", "custom_id": "jarvis:refresh_status"},
                    {"type": 2, "style": 4, "label": "🧹 เคลียร์แชท", "custom_id": "jarvis:clear_chat"},
                ]}]
                self.respond_interaction(int_id, int_token, response_type=7, embed=self.build_status_embed(), components=comps)
                return
            if custom_id == "jarvis:clear_chat":
                deleted = self.clear_channel_messages(cid, 100)
                self.respond_interaction(int_id, int_token, content=f"🧹 เคลียร์แชทเรียบร้อย (ลบ {deleted} ข้อความครับท่าน)", ephemeral=True)
                return

    # ==================== GATEWAY V10 LOOP ====================

    def _on_ready(self, guild_ids: List[str]) -> None:
        for gid in guild_ids:
            if self._stop_event.is_set() or not gid:
                continue
            self.sync_guild_metadata(gid)
            app_id = self._application_id or self._bot_user_id
            if app_id:
                if self._rest("PUT", f"/applications/{app_id}/guilds/{gid}/commands", payload=CLOUD_SLASH_COMMANDS) is not None:
                    logger.info(f"[JARVIS-CLOUD] Synced {len(CLOUD_SLASH_COMMANDS)} Slash Commands to guild {gid}.")

    async def _run_session(self, use_full: bool = True) -> None:
        intents = INTENTS_FULL if use_full else INTENTS_BASIC
        can_resume = bool(self._session_id and self._last_seq is not None)
        url = f"{self._resume_gateway_url.rstrip('/')}/?v=10&encoding=json" if can_resume and self._resume_gateway_url else DISCORD_GATEWAY_URL
        async with websockets.connect(url, max_size=None) as ws:  # type: ignore
            self._gateway_ws = ws
            self._gateway_loop = asyncio.get_running_loop()
            hello = json.loads(await ws.recv())
            interval = float(hello["d"]["heartbeat_interval"]) / 1000.0

            async def _hb():
                while not self._stop_event.is_set():
                    await asyncio.sleep(interval)
                    await ws.send(json.dumps({"op": 1, "d": self._last_seq}))

            hb_task = asyncio.create_task(_hb())
            try:
                if can_resume:
                    await ws.send(json.dumps({"op": 6, "d": {"token": self._token, "session_id": self._session_id, "seq": self._last_seq}}))
                else:
                    await ws.send(json.dumps({"op": 2, "d": {"token": self._token, "intents": intents, "properties": {"os": "linux", "browser": "jarvis_cloud", "device": "jarvis_cloud"}, "presence": {"status": "online", "activities": [{"name": "SANIOR’s 9¾ 24/7 • Stark Mainframe", "type": 3}], "afk": False}}}))

                async for raw in ws:
                    if self._stop_event.is_set():
                        break
                    data = json.loads(raw)
                    if data.get("s") is not None:
                        self._last_seq = data["s"]
                    op = data.get("op")
                    if op == 0:
                        t, d = data.get("t"), (data.get("d") or {})
                        if t == "READY":
                            u = d.get("user") or {}
                            self._bot_user_id = str(u.get("id") or "")
                            self._application_id = str((d.get("application") or {}).get("id") or self._bot_user_id)
                            self._bot_username = str(u.get("username") or "J.A.R.V.I.S.")
                            self._session_id = str(d.get("session_id") or "") or None
                            self._resume_gateway_url = str(d.get("resume_gateway_url") or "") or None
                            gids = [str(g.get("id")) for g in (d.get("guilds") or []) if g.get("id")]
                            logger.info(f"[JARVIS-CLOUD] ✅ Online 24/7 as '{self._bot_username}' (guilds={len(gids)})")
                            if gids:
                                self._executor.submit(self._on_ready, gids)
                        elif t == "GUILD_CREATE":
                            gid_c = str(d.get("id") or "")
                            if gid_c:
                                self.sync_guild_metadata(gid_c, channels=d.get("channels"), roles=d.get("roles"))
                                for vs in (d.get("voice_states") or []):
                                    vs_copy = dict(vs)
                                    vs_copy.setdefault("guild_id", gid_c)
                                    self.handle_voice_state_update(vs_copy, announce_log=False)
                        elif t in ("CHANNEL_CREATE", "CHANNEL_UPDATE"):
                            gid_ch = str(d.get("guild_id") or "")
                            if gid_ch:
                                self.sync_guild_metadata(gid_ch, channels=[d])
                        elif t == "VOICE_STATE_UPDATE":
                            self.handle_voice_state_update(d)
                            if self._voice_mgr is not None and str(d.get("user_id") or "") == str(self._bot_user_id or ""):
                                self._voice_mgr.handle_bot_voice_state_update(d)
                        elif t == "VOICE_SERVER_UPDATE":
                            if self._voice_mgr is not None:
                                self._voice_mgr.handle_voice_server_update(d)
                        elif t == "MESSAGE_CREATE":
                            self._executor.submit(self.handle_message, d)
                        elif t == "GUILD_MEMBER_ADD":
                            self._executor.submit(self.handle_member_join, d)
                        elif t == "INTERACTION_CREATE":
                            self._executor.submit(self.handle_interaction, d)
                    elif op == 1:
                        await ws.send(json.dumps({"op": 1, "d": self._last_seq}))
                    elif op == 7:
                        break
                    elif op == 9:
                        if not data.get("d", False):
                            self._session_id = self._last_seq = None
                        await asyncio.sleep(2.0)
                        break
            finally:
                hb_task.cancel()
                self._gateway_ws = None

    async def run_forever(self) -> None:
        if websockets is None:
            raise RuntimeError("Missing `websockets`. Run: pip install -r requirements.txt")
        backoff, use_full = 2.0, True
        while not self._stop_event.is_set():
            try:
                await self._run_session(use_full=use_full)
                backoff = 2.0
            except asyncio.CancelledError:
                break
            except Exception as exc:
                if getattr(exc, "code", None) == 4014 and use_full:
                    use_full, self._session_id, self._last_seq, backoff = False, None, None, 2.0
                else:
                    logger.error(f"[JARVIS-CLOUD] Gateway error: {exc}")
            if self._stop_event.is_set():
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2.0, 30.0)


def main() -> int:
    bot = JarvisCloudBot()
    if not bot.configure():
        return 1
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _sig(*_a: Any) -> None:
        bot.shutdown()
        for t in asyncio.all_tasks(loop):
            loop.call_soon_threadsafe(t.cancel)

    for sn in ("SIGINT", "SIGTERM"):
        if hasattr(signal, sn):
            try:
                signal.signal(getattr(signal, sn), _sig)
            except Exception:
                pass
    try:
        loop.run_until_complete(bot.run_forever())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        bot.shutdown()
        loop.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
