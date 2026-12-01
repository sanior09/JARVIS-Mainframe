"""
J.A.R.V.I.S. Cloud Party & Mini-Games Add-on
=============================================
Modular game engine for C:\\JARVIS\\cloud_bot\\jarvis_cloud_bot.py:
  1. Spyfall (/spy) — Social deduction in voice/chat with secret locations & roles
  2. Kira Hunt (/kira) — 5-minute Death Note deduction (Kira vs L with 1 private scan vs Task Force)
  3. AI Dynamic Trivia + Kahoot Timed Simultaneous Mode (upgrade to /trivia)
  4. Hogwarts Wizard Spell Duel (/duel) — 1v1 secret spell clash betting Leaderboard points
"""

from __future__ import annotations

import datetime
import json
import logging
import random
import re
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.CloudGames")
_RNG = random.SystemRandom()

COLOR_SPY = 0x0EA5E9      # Sky Cyan
COLOR_KIRA = 0xDC2626     # Crimson Death Note
COLOR_DUEL = 0xA855F7     # Arcane Violet
COLOR_WIN = 0x10B981      # Emerald Victory
COLOR_KAHOOT = 0xF59E0B   # Amber Countdown

CHOICE_LABELS = ("A", "B", "C", "D")
KAHOOT_DURATION_SEC = 15.0
COLOR_QUIZ_MUSIC = 0xEC4899  # Pink Neon
COLOR_AKINATOR = 0x6366F1    # Indigo Mystic
COLOR_REMIND = 0x14B8A6      # Teal Alert
COLOR_PUBG = 0xEAB308        # Battlegrounds Gold
COLOR_BET = 0x8B5CF6         # Prediction Violet

PUBG_MAPS: Dict[str, Dict[str, Any]] = {
    "erangel": {
        "name": "Erangel",
        "emoji": "🌲",
        "hot": ["Pochinki", "School", "Sosnovka Military Base", "Georgopol Containers", "Rozhok"],
        "balanced": ["Yasnaya Polyana", "Mylta Power", "Novorepnoye", "Mylta", "Severny"],
        "safe": ["Gatka", "Zharki", "Kameshki", "Lipovka", "Primorsk"],
    },
    "miramar": {
        "name": "Miramar",
        "emoji": "🏜️",
        "hot": ["Pecado", "Hacienda del Patrón", "San Martín", "Los Leones", "El Pozo"],
        "balanced": ["Power Grid", "Monte Nuevo", "Chumacera", "Water Treatment", "Impala"],
        "safe": ["La Cobreria", "Torre Ahumada", "Campo Militar", "Valle del Mar", "Puerto Paraíso"],
    },
    "sanhok": {
        "name": "Sanhok",
        "emoji": "🌴",
        "hot": ["Bootcamp", "Paradise Resort", "Pai Nan", "Ruins", "Camp Alpha"],
        "balanced": ["Ha Tinh", "Camp Bravo", "Quarry", "Sahmee", "Camp Charlie"],
        "safe": ["Khao", "Mongnai", "Ban Tai", "Na Kham", "Docks"],
    },
    "taego": {
        "name": "Taego",
        "emoji": "🏯",
        "hot": ["Palace", "Terminal", "School (Taego)", "Hospital", "Go Dok"],
        "balanced": ["Ho San", "Yong Cheon", "Studio", "Shipyard", "Buk San Sa"],
        "safe": ["Kang Neung", "Fishing Camp", "Army Base", "Song Am", "Wol Song"],
    },
    "vikendi": {
        "name": "Vikendi",
        "emoji": "❄️",
        "hot": ["Dinoland", "Castle", "Train Station", "Cosmodrome", "Goroka"],
        "balanced": ["Villa", "Cement Factory", "Winery", "Lumber Yard", "Coal Mine"],
        "safe": ["Observatory", "Krichas", "Vihar", "Dobro Mesto", "Cantra"],
    },
    "deston": {
        "name": "Deston",
        "emoji": "🏙️",
        "hot": ["Ripton", "Lodge", "Concert", "Arena", "Assembly"],
        "balanced": ["Barclift", "Buxley", "Los Arcos", "Hydroelectric Dam", "Wind Farm"],
        "safe": ["Ten Forts", "Sancarna", "Turrita", "Swamp", "Carpenter's End"],
    },
    "rondo": {
        "name": "Rondo",
        "emoji": "🏮",
        "hot": ["Jadena City", "Stadium", "NEOX Factory", "Rin Jiang", "Yu Lin"],
        "balanced": ["Mey Ran", "Tin Long Garden", "Fong Tun", "Bamboo", "Dan Ching"],
        "safe": ["Hung Shan", "Lo Hua Xing", "Bei Li", "Test Track", "Jao Tin"],
    },
}

PUBG_CHALLENGES: List[str] = [
    "🔭 ห้ามติดสโคปเกิน Red Dot / x2 ตลอดทั้งเกม!",
    "🔫 ใช้ได้เฉพาะปืนลูกซอง (Shotgun) หรือ SMG เท่านั้น!",
    "🏃 ห้ามขึ้นรถหรือมอเตอร์ไซค์ทุกชนิด เดินเท้าเข้าวงล้วนๆ!",
    "📦 เห็นกล่อง Airdrop ใกล้ๆ ต้องบุกไปแย่ง ห้ามปล่อยผ่าน!",
    "💣 ห้ามใช้ระเบิดมือ (Frag) — พกได้แค่ควัน แฟลช และระเบิดไฟ!",
    "🍳 ทุกคนต้องพกกระทะติดตัว และถ้าเจอศัตรูน็อกต้องซ้ำด้วยกระทะหรือปืนพก!",
    "🎯 สายซุ่มล้วน: ใช้ได้แค่ DMR / Sniper + ปืนพก!",
    "🔄 กฎสลับปืน: ฆ่าศัตรูได้ 1 คน ต้องเปลี่ยนไปใช้ปืนหลักของศพนั้นทันที!",
    "🛡️ ห้ามใส่หมวกหรือเกราะเลเวล 3 (เจอแล้วต้องทิ้งหรือยกให้เพื่อน)!",
    "💊 ห้ามเก็บชุดยาใหญ่ (Med Kit / First Aid) — ฮีลได้แค่ผ้าพันแผลกับน้ำชูกำลัง!",
    "🔊 กฎเงียบสงัด: ใครโดนยิงห้ามร้องเสียงหลง ไม่งั้นต้องเป็นคนขับรถ/เดินนำหน้า!",
    "⚡ โหมดห้าวเป้ง: ได้ยินเสียงปืนใกล้ๆ ต้องวิ่งเข้าชาร์จ ห้ามแคมป์รอ!",
    "🧭 เล่นเป็นคู่บัดดี้: ห้ามแยกห่างจากคู่ตัวเองเกิน 30 เมตรตลอดเกม!",
    "🏆 โหมดตึงเต็มสูบ (ไม่มีข้อจำกัด) — โฟกัสคอลเอาต์แล้วคว้ากินไก่ให้ได้!",
    "💰 เดิมพันศักดิ์ศรี: ใครตายคนแรกในตี้ เปิดโต๊ะ `/bet` ตาหน้าเลี้ยงแต้มเพื่อน!",
]

SONG_GENRE_NAMES: Dict[str, str] = {
    "mix": "🎲 รวมฮิตทุกแนว (ไทย + อนิเมะ + สากล)",
    "thai": "🇹🇭 เพลงไทยยอดนิยม",
    "anime": "🎌 อนิเมะ / J-Pop",
    "inter": "🌍 สากล / Pop-Rock",
    "kpop": "🇰🇷 K-Pop ยอดนิยม",
    "hiphop": "🎤 แร็ป / Hip-Hop ไทย-สากล",
    "retro": "📼 เพลงฮิตยุค 90s–2000s",
    "sad": "🌧️ เพลงเศร้า / อกหัก",
    "ost": "🎬 เพลงหนัง / เกม / ดิสนีย์",
}

SONG_QUIZ_BANK: List[Dict[str, str]] = [
    # 🇹🇭 Thai Hits (22)
    {"title": "โต๊ะริม (melt)", "artist": "NONT TANONT", "genre": "thai", "query": "โต๊ะริม NONT TANONT Official MV"},
    {"title": "รักแรก (First Love)", "artist": "NONT TANONT", "genre": "thai", "query": "รักแรก First Love NONT TANONT"},
    {"title": "พิง", "artist": "NONT TANONT", "genre": "thai", "query": "พิง NONT TANONT Official MV"},
    {"title": "นะหน้าทอง", "artist": "โจอี้ ภูวศิษฐ์", "genre": "thai", "query": "นะหน้าทอง โจอี้ ภูวศิษฐ์ Official MV"},
    {"title": "เด๋อ", "artist": "โจอี้ ภูวศิษฐ์", "genre": "thai", "query": "เด๋อ โจอี้ ภูวศิษฐ์ Official MV"},
    {"title": "สัญญาเดือนหก", "artist": "โจอี้ ภูวศิษฐ์", "genre": "thai", "query": "สัญญาเดือนหก โจอี้ ภูวศิษฐ์ Official MV"},
    {"title": "เลือดกรุ๊ปบี (B Blood Type)", "artist": "Chrrissa", "genre": "thai", "query": "เลือดกรุ๊ปบี Chrrissa Official MV"},
    {"title": "Fire Boy", "artist": "PP Krit", "genre": "thai", "query": "Fire Boy PP Krit Official MV"},
    {"title": "ถ้าเราเจอกันอีก (Until Then)", "artist": "Tilly Birds", "genre": "thai", "query": "ถ้าเราเจอกันอีก Tilly Birds Official MV"},
    {"title": "คิด(แต่ไม่)ถึง [Same Page?]", "artist": "Tilly Birds", "genre": "thai", "query": "คิดแต่ไม่ถึง Tilly Birds Official MV"},
    {"title": "ซ่อน(ไม่)หา (Ghost)", "artist": "Jeff Satur", "genre": "thai", "query": "ซ่อนไม่หา Ghost Jeff Satur Official MV"},
    {"title": "ลืมไปแล้วว่าลืมยังไง (Fade)", "artist": "Jeff Satur", "genre": "thai", "query": "ลืมไปแล้วว่าลืมยังไง Fade Jeff Satur"},
    {"title": "วาดไว้ (recall)", "artist": "BOWKYLION", "genre": "thai", "query": "วาดไว้ BOWKYLION Official MV"},
    {"title": "ลงใจ (Longjai)", "artist": "BOWKYLION", "genre": "thai", "query": "ลงใจ BOWKYLION Official MV"},
    {"title": "สลักจิต", "artist": "ป๊อบ ปองกูล ft. ดา เอ็นโดรฟิน", "genre": "thai", "query": "สลักจิต ป๊อบ ปองกูล Official MV"},
    {"title": "ทางของฝุ่น (Dust)", "artist": "Atom ชนกันต์", "genre": "thai", "query": "ทางของฝุ่น Atom ชนกันต์ Official MV"},
    {"title": "อ้าว", "artist": "Atom ชนกันต์", "genre": "thai", "query": "อ้าว Atom ชนกันต์ Official MV"},
    {"title": "ทรงอย่างแบด (Bad Boy)", "artist": "Paper Planes", "genre": "thai", "query": "ทรงอย่างแบด Bad Boy Paper Planes"},
    {"title": "งมงาย", "artist": "Bodyslam", "genre": "thai", "query": "งมงาย Bodyslam Official"},
    {"title": "เรือเล็กควรออกจากฝั่ง", "artist": "Bodyslam", "genre": "thai", "query": "เรือเล็กควรออกจากฝั่ง Bodyslam Official"},
    {"title": "คืนที่หมาเต็มวัด (Temple Dogs)", "artist": "NONT TANONT ft. สิงโต นำโชค", "genre": "thai", "query": "คืนที่หมาเต็มวัด NONT TANONT Official MV"},
    {"title": "วาสนาผู้ใด", "artist": "Parkmalody", "genre": "thai", "query": "วาสนาผู้ใด Parkmalody Official MV"},
    {"title": "แพงอ้าย", "artist": "SOPHANA x Nutdao x Mild&Mint x BiGYAI", "genre": "thai", "query": "แพงอ้าย SOPHANA Nutdao Official"},
    {"title": "ฝนตกไหม", "artist": "Three Man Down", "genre": "thai", "query": "ฝนตกไหม Three Man Down Official MV"},
    {"title": "กีดกัน (Skyline)", "artist": "Billkin", "genre": "thai", "query": "กีดกัน Billkin Official MV"},
    {"title": "ชอบตัวเองตอนอยู่กับเธอ", "artist": "Billkin", "genre": "thai", "query": "ชอบตัวเองตอนอยู่กับเธอ Billkin Official MV"},
    {"title": "รักแรกพบ", "artist": "Tattoo Colour", "genre": "thai", "query": "รักแรกพบ Tattoo Colour Official MV"},
    {"title": "ภาพจำ", "artist": "ป๊อบ ปองกูล", "genre": "thai", "query": "ภาพจำ ป๊อบ ปองกูล Official MV"},
    # 🎌 Anime / J-Pop Hits (16)
    {"title": "Idol (Oshi no Ko OP)", "artist": "YOASOBI", "genre": "anime", "query": "YOASOBI Idol Official Music Video"},
    {"title": "Yoru ni Kakeru (Racing into the Night)", "artist": "YOASOBI", "genre": "anime", "query": "YOASOBI Yoru ni Kakeru Official"},
    {"title": "Bling-Bang-Bang-Born (Mashle OP2)", "artist": "Creepy Nuts", "genre": "anime", "query": "Creepy Nuts Bling-Bang-Bang-Born"},
    {"title": "Otonoke (Dandadan OP)", "artist": "Creepy Nuts", "genre": "anime", "query": "Creepy Nuts Otonoke Official"},
    {"title": "Gurenge (Kimetsu no Yaiba OP1)", "artist": "LiSA", "genre": "anime", "query": "LiSA Gurenge Official"},
    {"title": "Homura (Kimetsu no Yaiba Movie)", "artist": "LiSA", "genre": "anime", "query": "LiSA Homura Official"},
    {"title": "Kaikai Kitan (Jujutsu Kaisen OP1)", "artist": "Eve", "genre": "anime", "query": "Eve Kaikai Kitan Official"},
    {"title": "SPECIALZ (Jujutsu Kaisen OP)", "artist": "King Gnu", "genre": "anime", "query": "King Gnu SPECIALZ Official"},
    {"title": "Ao no Sumika (Where Our Blue Is)", "artist": "Tatsuya Kitani", "genre": "anime", "query": "Tatsuya Kitani Ao no Sumika Official"},
    {"title": "Unravel (Tokyo Ghoul OP1)", "artist": "TK from 凛として時雨", "genre": "anime", "query": "TK Unravel Tokyo Ghoul"},
    {"title": "Suzume", "artist": "RADWIMPS ft. Toaka", "genre": "anime", "query": "Suzume RADWIMPS Toaka"},
    {"title": "Sparkle (Your Name)", "artist": "RADWIMPS", "genre": "anime", "query": "RADWIMPS Sparkle Your Name"},
    {"title": "KICK BACK (Chainsaw Man OP)", "artist": "Kenshi Yonezu", "genre": "anime", "query": "Kenshi Yonezu KICK BACK Official"},
    {"title": "Lemon", "artist": "Kenshi Yonezu", "genre": "anime", "query": "Kenshi Yonezu Lemon Official"},
    {"title": "the WORLD (Death Note OP1)", "artist": "NIGHTMARE", "genre": "anime", "query": "the WORLD NIGHTMARE Death Note"},
    {"title": "Guren no Yumiya (Attack on Titan OP1)", "artist": "Linked Horizon", "genre": "anime", "query": "Linked Horizon Guren no Yumiya"},
    # 🌍 International Pop / Rock / Gaming Hits (18)
    {"title": "Die With A Smile", "artist": "Lady Gaga & Bruno Mars", "genre": "inter", "query": "Lady Gaga Bruno Mars Die With A Smile Official"},
    {"title": "APT.", "artist": "ROSÉ & Bruno Mars", "genre": "inter", "query": "ROSE Bruno Mars APT Official"},
    {"title": "Blinding Lights", "artist": "The Weeknd", "genre": "inter", "query": "The Weeknd Blinding Lights Official"},
    {"title": "Starboy", "artist": "The Weeknd ft. Daft Punk", "genre": "inter", "query": "The Weeknd Starboy Official"},
    {"title": "Enemy (Arcane)", "artist": "Imagine Dragons x J.I.D", "genre": "inter", "query": "Imagine Dragons Enemy Arcane Official"},
    {"title": "Believer", "artist": "Imagine Dragons", "genre": "inter", "query": "Imagine Dragons Believer Official"},
    {"title": "Shape of You", "artist": "Ed Sheeran", "genre": "inter", "query": "Ed Sheeran Shape of You Official"},
    {"title": "Perfect", "artist": "Ed Sheeran", "genre": "inter", "query": "Ed Sheeran Perfect Official"},
    {"title": "As It Was", "artist": "Harry Styles", "genre": "inter", "query": "Harry Styles As It Was Official"},
    {"title": "Night Changes", "artist": "One Direction", "genre": "inter", "query": "One Direction Night Changes Official"},
    {"title": "Sunflower", "artist": "Post Malone, Swae Lee", "genre": "inter", "query": "Post Malone Swae Lee Sunflower Official"},
    {"title": "Counting Stars", "artist": "OneRepublic", "genre": "inter", "query": "OneRepublic Counting Stars Official"},
    {"title": "Stay", "artist": "The Kid LAROI, Justin Bieber", "genre": "inter", "query": "The Kid LAROI Justin Bieber Stay Official"},
    {"title": "Someone You Loved", "artist": "Lewis Capaldi", "genre": "inter", "query": "Lewis Capaldi Someone You Loved Official"},
    {"title": "See You Again", "artist": "Wiz Khalifa ft. Charlie Puth", "genre": "inter", "query": "Wiz Khalifa Charlie Puth See You Again"},
    {"title": "Uptown Funk", "artist": "Mark Ronson ft. Bruno Mars", "genre": "inter", "query": "Mark Ronson Bruno Mars Uptown Funk"},
    {"title": "Bones", "artist": "Imagine Dragons", "genre": "inter", "query": "Imagine Dragons Bones Official"},
    {"title": "Faded", "artist": "Alan Walker", "genre": "inter", "query": "Alan Walker Faded Official"},
]

# Concept-pure fallback pools so preset AI concepts NEVER bleed unrelated genres (e.g. Thai pop in Disney/OST)
CONCEPT_FALLBACK_BANK: Dict[str, List[Dict[str, str]]] = {
    "ost": [
        {"title": "Let It Go (Frozen)", "artist": "Idina Menzel", "genre": "ost", "query": "Let It Go Frozen Idina Menzel Official"},
        {"title": "How Far I'll Go (Moana)", "artist": "Auli'i Cravalho", "genre": "ost", "query": "How Far I'll Go Moana Official"},
        {"title": "A Whole New World (Aladdin)", "artist": "Brad Kane & Lea Salonga", "genre": "ost", "query": "A Whole New World Aladdin Official"},
        {"title": "Remember Me (Coco)", "artist": "Miguel ft. Natalia Lafourcade", "genre": "ost", "query": "Remember Me Coco Official"},
        {"title": "Legends Never Die (LoL)", "artist": "Against The Current", "genre": "ost", "query": "Legends Never Die League of Legends Official"},
        {"title": "POP/STARS (K/DA)", "artist": "K/DA", "genre": "ost", "query": "K/DA POP STARS League of Legends Official"},
        {"title": "MEGALOVANIA (Undertale)", "artist": "Toby Fox", "genre": "ost", "query": "Megalovania Undertale Toby Fox"},
        {"title": "My Heart Will Go On (Titanic)", "artist": "Céline Dion", "genre": "ost", "query": "My Heart Will Go On Celine Dion Official"},
        {"title": "Circle of Life (The Lion King)", "artist": "Carmen Twillie", "genre": "ost", "query": "Circle of Life Lion King Official"},
        {"title": "Hedwig's Theme (Harry Potter)", "artist": "John Williams", "genre": "ost", "query": "Hedwig's Theme Harry Potter John Williams"},
    ],
    "kpop": [
        {"title": "Dynamite", "artist": "BTS", "genre": "kpop", "query": "BTS Dynamite Official MV"},
        {"title": "How You Like That", "artist": "BLACKPINK", "genre": "kpop", "query": "BLACKPINK How You Like That Official"},
        {"title": "Hype Boy", "artist": "NewJeans", "genre": "kpop", "query": "NewJeans Hype Boy Official"},
        {"title": "LOVE DIVE", "artist": "IVE", "genre": "kpop", "query": "IVE LOVE DIVE Official MV"},
        {"title": "Next Level", "artist": "aespa", "genre": "kpop", "query": "aespa Next Level Official MV"},
        {"title": "Magnetic", "artist": "ILLIT", "genre": "kpop", "query": "ILLIT Magnetic Official MV"},
        {"title": "Gangnam Style", "artist": "PSY", "genre": "kpop", "query": "PSY Gangnam Style Official"},
    ],
    "hiphop": [
        {"title": "แม่เสือสาว", "artist": "F.HERO ft. UrboyTJ", "genre": "hiphop", "query": "F.HERO UrboyTJ แม่เสือสาว Official"},
        {"title": "วิบวับ (Wip Wup)", "artist": "Mindset x Daboyway x Younggu", "genre": "hiphop", "query": "วิบวับ Wip Wup Official MV"},
        {"title": "ธาตุทองซาวด์", "artist": "YOUNGOHM ft. SONOFO", "genre": "hiphop", "query": "ธาตุทองซาวด์ YOUNGOHM Official"},
        {"title": "Lose Yourself", "artist": "Eminem", "genre": "hiphop", "query": "Eminem Lose Yourself Official"},
        {"title": "God's Plan", "artist": "Drake", "genre": "hiphop", "query": "Drake God's Plan Official"},
        {"title": "humble.", "artist": "Kendrick Lamar", "genre": "hiphop", "query": "Kendrick Lamar HUMBLE Official"},
    ],
    "retro": [
        {"title": "ฝากเลี้ยง", "artist": "เจ เจตริน", "genre": "retro", "query": "ฝากเลี้ยง เจ เจตริน Official"},
        {"title": "ซมซาน", "artist": "LOSO", "genre": "retro", "query": "ซมซาน LOSO Official"},
        {"title": "ใจสั่งมา", "artist": "LOSO", "genre": "retro", "query": "ใจสั่งมา LOSO Official"},
        {"title": "รักไม่ยอมเปลี่ยนแปลง", "artist": "ติ๊ก ชิโร่", "genre": "retro", "query": "รักไม่ยอมเปลี่ยนแปลง ติ๊ก ชิโร่ Official"},
        {"title": "I Want It That Way", "artist": "Backstreet Boys", "genre": "retro", "query": "Backstreet Boys I Want It That Way Official"},
        {"title": "...Baby One More Time", "artist": "Britney Spears", "genre": "retro", "query": "Britney Spears Baby One More Time Official"},
    ],
    "sad": [
        {"title": "ซ่อน(ไม่)หา (Ghost)", "artist": "Jeff Satur", "genre": "sad", "query": "ซ่อนไม่หา Ghost Jeff Satur Official MV"},
        {"title": "ถ้าเราเจอกันอีก (Until Then)", "artist": "Tilly Birds", "genre": "sad", "query": "ถ้าเราเจอกันอีก Tilly Birds Official MV"},
        {"title": "โต๊ะริม (melt)", "artist": "NONT TANONT", "genre": "sad", "query": "โต๊ะริม NONT TANONT Official MV"},
        {"title": "Someone Like You", "artist": "Adele", "genre": "sad", "query": "Adele Someone Like You Official"},
        {"title": "Glimpse of Us", "artist": "Joji", "genre": "sad", "query": "Joji Glimpse of Us Official"},
        {"title": "ฝืนตัวเองไม่เป็น", "artist": "NONT TANONT", "genre": "sad", "query": "ฝืนตัวเองไม่เป็น NONT TANONT Official"},
    ],
}

# ==================== DURATION & VOICE REMINDER PARSING ====================

def parse_duration_str(raw: str) -> Optional[int]:
    """
    Parses Thai/English relative durations or HH:MM clock times (Bangkok UTC+7) into seconds.
    Returns integer seconds in [5, 7*86400] or None if unparseable.
    """
    s = re.sub(r"\s+", " ", (raw or "").strip().lower())
    if not s:
        return None
    if "ครึ่งชั่วโมง" in s or "ครึ่ง ชม" in s:
        return 1800

    # 1. Exact Bangkok clock time e.g. '20:30' or '20.30'
    m_clk = re.fullmatch(r"(\d{1,2})[:.](\d{2})(?:\s*น\.?)?", s)
    if m_clk:
        hh, mm = int(m_clk.group(1)), int(m_clk.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59:
            bkk = datetime.timezone(datetime.timedelta(hours=7))
            now_dt = datetime.datetime.now(bkk)
            target_dt = now_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if target_dt <= now_dt:
                target_dt += datetime.timedelta(days=1)
            sec = int((target_dt - now_dt).total_seconds())
            return max(5, min(7 * 86400, sec))
        return None

    # 2. Compound units e.g. '1 ชม 30 นาที', '10m', '45s', '2 วัน'
    unit_matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*(วัน|days?|d|ชั่วโมง|ชม\.?|hours?|hrs?|h|นาที|minutes?|mins?|m|วินาที|วิ|seconds?|secs?|s)(?=$|[\s\d.,!?])",
        s,
        flags=re.IGNORECASE,
    )
    if unit_matches:
        total = 0.0
        for num_s, unit in unit_matches:
            val = float(num_s)
            u = unit.lower().rstrip(".")
            if u in ("d", "day", "days", "วัน"):
                total += val * 86400
            elif u in ("h", "hr", "hrs", "hour", "hours", "ชม", "ชั่วโมง"):
                total += val * 3600
            elif u in ("m", "min", "mins", "minute", "minutes", "นาที"):
                total += val * 60
            elif u in ("s", "sec", "secs", "second", "seconds", "วิ", "วินาที"):
                total += val
        sec = int(round(total))
        return max(5, min(7 * 86400, sec)) if sec > 0 else None

    # 3. Bare integer defaults to minutes (e.g. '10' -> 10 minutes)
    if re.fullmatch(r"\d+", s):
        sec = int(s) * 60
        return max(5, min(7 * 86400, sec)) if sec > 0 else None
    return None


def format_duration_thai(seconds: int) -> str:
    sec = max(1, int(seconds))
    days, rem = divmod(sec, 86400)
    hrs, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts: List[str] = []
    if days:
        parts.append(f"{days} วัน")
    if hrs:
        parts.append(f"{hrs} ชั่วโมง")
    if mins:
        parts.append(f"{mins} นาที")
    if secs and not days and not hrs:
        parts.append(f"{secs} วินาที")
    return " ".join(parts) if parts else f"{sec} วินาที"


_VOICE_REMIND_A_RE = re.compile(
    r"^(?:ช่วย|รบกวน|กรุณา)?\s*(?:ตั้ง)?เตือน(?:ฉัน|ผม|เรา|ด้วย)?\s*(?:ใน)?อีก\s*"
    r"(\d+(?:\.\d+)?\s*(?:วัน|ชั่วโมง|ชม\.?|นาที|วินาที|วิ)|ครึ่งชั่วโมง)\s*(?:ข้างหน้า)?\s*(?:ว่า|เรื่อง|ให้)?\s*(.+?)\s*(?:ให้หน่อย|หน่อย|ด้วย|นะครับ|ครับ|นะ)*[.!?\s]*$",
    re.IGNORECASE,
)
_VOICE_REMIND_B_RE = re.compile(
    r"^(?:ใน)?อีก\s*(\d+(?:\.\d+)?\s*(?:วัน|ชั่วโมง|ชม\.?|นาที|วินาที|วิ)|ครึ่งชั่วโมง)\s*(?:ข้างหน้า)?\s*"
    r"(?:ช่วย|รบกวน)?\s*(?:ตั้ง)?เตือน(?:ฉัน|ผม|เรา|ด้วย)?\s*(?:ว่า|เรื่อง|ให้)?\s*(.+?)\s*(?:ให้หน่อย|หน่อย|ด้วย|นะครับ|ครับ|นะ)*[.!?\s]*$",
    re.IGNORECASE,
)
_VOICE_REMIND_C_RE = re.compile(
    r"^(?:ช่วย)?\s*ตั้งเตือน\s*(\d+(?:\.\d+)?\s*(?:วัน|ชั่วโมง|ชม\.?|นาที|วินาที|วิ)|ครึ่งชั่วโมง)\s*(?:ว่า|เรื่อง|ให้)?\s*(.+?)\s*(?:ให้หน่อย|หน่อย|ด้วย|นะครับ|ครับ|นะ)*[.!?\s]*$",
    re.IGNORECASE,
)


def parse_voice_reminder_command(query: str) -> Optional[Tuple[int, str]]:
    """Parses spoken reminders after wake word e.g. 'อีก 10 นาทีเตือนปิดแก๊สด้วย' -> (600, 'ปิดแก๊ส')."""
    q = re.sub(r"\s+", " ", (query or "").strip())
    if not q:
        return None
    for pat in (_VOICE_REMIND_A_RE, _VOICE_REMIND_B_RE, _VOICE_REMIND_C_RE):
        m = pat.match(q)
        if m:
            sec = parse_duration_str(m.group(1))
            msg = re.sub(r"\s+", " ", (m.group(2) or "").strip(" ,.!?"))
            if sec and msg:
                return sec, msg[:180]
    return None

# ==================== SPYFALL LOCATION & ROLE BANK ====================

SPYFALL_LOCATIONS: List[Dict[str, Any]] = [
    {"name": "🏰 โรงเรียนคาถาฮอกวอตส์", "roles": ["อาจารย์ใหญ่", "นักเรียนปีหนึ่ง", "ศาสตราจารย์ปรุงยา", "ผีประจำหอคอย", "ผู้ดูแลสนามควิดดิช", "พรีเฟ็ค"]},
    {"name": "🦾 ตึก Stark Tower", "roles": ["วิศวกรชุดเกราะ", "บอดี้การ์ด", "นักวิทยาศาสตร์", "พนักงานต้อนรับ", "ช่างซ่อมหุ่นยนต์", "ผู้ช่วย CEO"]},
    {"name": "🍲 ร้านชาบูบุฟเฟ่ต์", "roles": ["พนักงานเสิร์ฟ", "คนตักน้ำจิ้ม", "ลูกค้าสายคุ้ม", "เชฟสไลด์เนื้อ", "แคชเชียร์", "ผู้จัดการร้าน"]},
    {"name": "🚀 ยานอวกาศ", "roles": ["กัปตันยาน", "วิศวกรเครื่องยนต์", "นักชีววิทยาอวกาศ", "แพทย์ประจำยาน", "ต้นหนนำทาง", "ช่างสื่อสาร"]},
    {"name": "🏫 โรงเรียนมัธยม", "roles": ["ครูฝ่ายปกครอง", "หัวหน้าห้อง", "เด็กหลังห้อง", "ป้าโรงอาหาร", "ภารโรง", "ครูพละ"]},
    {"name": "🏖️ ชายหาดบางแสน", "roles": ["พ่อค้าส้มตำ", "ไลฟ์การ์ด", "นักท่องเที่ยว", "คนขับบานาน่าโบ๊ท", "คนเช่าเตียงผ้าใบ", "ช่างภาพ"]},
    {"name": "🏥 โรงพยาบาล", "roles": ["หมอผ่าตัด", "พยาบาล", "คนไข้", "เภสัชกร", "ญาติคนไข้", "รปภ.หน้าตึก"]},
    {"name": "✈️ สนามบินสุวรรณภูมิ", "roles": ["นักบิน", "แอร์โฮสเตส", "เจ้าหน้าที่ตรวจคนเข้าเมือง", "นักท่องเที่ยวหลงทาง", "พนักงานยกกระเป๋า", "พนักงานร้าน Duty Free"]},
    {"name": "🎬 โรงภาพยนตร์", "roles": ["คนขายป๊อปคอร์น", "คนฉายหนัง", "ลูกค้าแถวหลังสุด", "พนักงานตรวจตั๋ว", "พนักงานทำความสะอาด", "นักวิจารณ์หนัง"]},
    {"name": "🏴‍☠️ เรือโจรสลัด", "roles": ["กัปตัน", "ต้นหน", "คนครัวประจำเรือ", "พลปืนใหญ่", "ลูกเรือขัดดาดฟ้า", "เชลย"]},
    {"name": "🏪 ร้านสะดวกซื้อ 7-Eleven", "roles": ["พนักงานอุ่นข้าว", "ลูกค้าดึกตีสอง", "ผู้จัดการร้าน", "พนักงานเติมของ", "คนส่งของ", "น้องหมาหน้าเซเว่น"]},
    {"name": "🎮 ร้านเกม / อินเทอร์เน็ตคาเฟ่", "roles": ["เจ้าของร้าน", "เด็กตีป้อม", "โปรเพลเยอร์", "คนนั่งดูเพื่อนเล่น", "ช่างซ่อมคอม", "คนสั่งมาม่า"]},
    {"name": "🎢 สวนสนุก", "roles": ["คนคุมรถไฟเหาะ", "มาสคอต", "คนขายสายไหม", "นักท่องเที่ยวขี้กลัว", "พนักงานขายตั๋ว", "ช่างซ่อมเครื่องเล่น"]},
    {"name": "🎰 คาสิโน", "roles": ["ดีลเลอร์แจกไพ่", "เศรษฐีไฮโรลเลอร์", "บอดี้การ์ด", "บาร์เทนเดอร์", "พนักงานแลกชิป", "นักพนันมือใหม่"]},
    {"name": "👻 โรงแรมผีสิง", "roles": ["พนักงานฟรอนต์", "แม่บ้าน", "แขกเข้าพัก", "หมอผีรับเชิญ", "ยูทูบเบอร์ล่าท้าผี", "ยามกะดึก"]},
    {"name": "🏦 ธนาคาร", "roles": ["ผู้จัดการสาขา", "พนักงานเคาน์เตอร์", "รปภ.", "ลูกค้าฝากเงิน", "คนมาขอสินเชื่อ", "ช่างซ่อมตู้เซฟ"]},
    {"name": "⚽ สนามฟุตบอล", "roles": ["ผู้รักษาประตู", "กรรมการ", "โค้ชข้างสนาม", "กองเชียร์ตัวยง", "แพทย์สนาม", "ผู้บรรยายสด"]},
    {"name": "🎤 งานคอนเสิร์ต", "roles": ["นักร้องนำ", "มือกีตาร์", "การ์ดหน้าเวที", "แฟนคลับแถวหน้า", "ซาวด์เอนจิเนียร์", "คนขายแท่งไฟ"]},
    {"name": "🌋 ฐานทัพลับวายร้าย", "roles": ["บอสใหญ่", "นักวิทยาศาสตร์สติเฟื่อง", "ลูกกระจ๊อกเบอร์ 1", "วิศวกรอาวุธลับ", "สายสืบปลอมตัว", "พ่อครัวฐานทัพ"]},
    {"name": "🌃 ตลาดนัดกลางคืน", "roles": ["พ่อค้าหมูปิ้ง", "แม่ค้าเสื้อผ้า", "ลูกค้าเดินชิล", "นักดนตรีเปิดหมวก", "เทศกิจ", "คนเก็บค่าที่"]},
]

# ==================== WIZARD SPELL DUEL DEFINITIONS (15 SPELLS / 3 SCHOOLS) ====================
# School triangle: speed (🔵) > heavy (🔴) > shield (🟢) > speed (🔵)
# Within each 5-spell school, spell at index i beats (i+1)%5 and (i+2)%5 ->
# EVERY spell has EXACTLY 7 wins, 7 losses, and 1 mirror draw (100% balanced!).

DUEL_SCHOOL_BEATS: Dict[str, str] = {
    "speed": "heavy",
    "heavy": "shield",
    "shield": "speed",
}

DUEL_SCHOOL_META: Dict[str, Dict[str, Any]] = {
    "speed": {"label": "🔵 สายความเร็ว/ปลดอาวุธ", "style": 1, "beats_label": "🔴 สายโจมตี/คำสาป"},
    "shield": {"label": "🟢 สายป้องกัน/สะท้อน", "style": 3, "beats_label": "🔵 สายความเร็ว/ปลดอาวุธ"},
    "heavy": {"label": "🔴 สายโจมตี/คำสาป", "style": 4, "beats_label": "🟢 สายป้องกัน/สะท้อน"},
}

DUEL_SPELL_LIST: List[Dict[str, Any]] = [
    # 🔵 Row 1 — Speed / Disarm (index 0..4)
    {"key": "expelliarmus", "school": "speed", "idx": 0, "name": "⚡ Expelliarmus", "short": "⚡ Expelliarmus", "flavor": "สะบัดไม้กายสิทธิ์ปลดอาวุธอีกฝ่ายกระเด็นกลางอากาศก่อนร่ายเสร็จ!"},
    {"key": "petrificus", "school": "speed", "idx": 1, "name": "❄️ Petrificus Totalus", "short": "❄️ Petrificus", "flavor": "เสกคำสาปตัวแข็งทื่อเป็นหินล้มตึงลงกับพื้นทันที!"},
    {"key": "confundo", "school": "speed", "idx": 2, "name": "🌀 Confundo", "short": "🌀 Confundo", "flavor": "ปั่นประสาทจนคู่ต่อสู้มึนงงร่ายคาถาพลาดเป้ายิงขึ้นฟ้า!"},
    {"key": "wingardium", "school": "speed", "idx": 3, "name": "🪶 Wingardium Leviosa", "short": "🪶 Leviosa", "flavor": "ยกตัวคู่ต่อสู้ลอยคว้างกลางอากาศจนเสียหลักหมดท่า!"},
    {"key": "silencio", "school": "speed", "idx": 4, "name": "🤫 Silencio", "short": "🤫 Silencio", "flavor": "ปิดเสียงอีกฝ่ายสนิทจนขยับปากร่ายคาถาไม่ออกแม้แต่คำเดียว!"},
    # 🟢 Row 2 — Shield / Counter (index 0..4)
    {"key": "protego", "school": "shield", "idx": 0, "name": "🛡️ Protego", "short": "🛡️ Protego", "flavor": "กางม่านพลังสีเงินสะท้อนคาถาตีกลับใส่เจ้าของเต็ม ๆ!"},
    {"key": "patronum", "school": "shield", "idx": 1, "name": "🦌 Expecto Patronum", "short": "🦌 Patronum", "flavor": "เรียกผู้พิทักษ์สีเงินเจิดจ้าพุ่งชนปัดเป่าเวทมนตร์อีกฝ่ายกระเจิง!"},
    {"key": "aguamenti", "school": "shield", "idx": 2, "name": "🌊 Aguamenti", "short": "🌊 Aguamenti", "flavor": "ซัดกำแพงคลื่นน้ำแรงดันสูงกวาดคาถาและคู่ต่อสู้เปียกโชก!"},
    {"key": "finite", "school": "shield", "idx": 3, "name": "✨ Finite Incantatem", "short": "✨ Finite", "flavor": "สะบัดไม้สลายมนตร์ของอีกฝ่ายให้ดับวูบกลางอากาศอย่างเหนือชั้น!"},
    {"key": "disillusion", "school": "shield", "idx": 4, "name": "👻 Disillusionment", "short": "👻 พรางตัว", "flavor": "พรางตัวกลืนหายไปกับอากาศจนอีกฝ่ายยิงวืดแล้วโดนตลบหลัง!"},
    # 🔴 Row 3 — Heavy / Dark Curses (index 0..4)
    {"key": "stupefy", "school": "heavy", "idx": 0, "name": "💥 Stupefy", "short": "💥 Stupefy", "flavor": "ยิงลำแสงสีแดงเข้มอัดทะลุการป้องกันจนคู่ต่อสู้กระเด็นหงายหลัง!"},
    {"key": "incendio", "school": "heavy", "idx": 1, "name": "🔥 Incendio", "short": "🔥 Incendio", "flavor": "ปล่อยพายุเปลวเพลิงโหมกระหน่ำเผาม่านป้องกันจนแตกกระจาย!"},
    {"key": "bombarda", "school": "heavy", "idx": 2, "name": "💣 Bombarda Maxima", "short": "💣 Bombarda", "flavor": "ระเบิดคลื่นกระแทกสนั่นหอประชุมจนอีกฝ่ายปลิวติดกำแพง!"},
    {"key": "sectumsempra", "school": "heavy", "idx": 3, "name": "⚔️ Sectumsempra", "short": "⚔️ Sectumsempra", "flavor": "ตวัดคมมีดเวทมนตร์ล่องหนเฉือนทะลุการป้องกันเข้าเป้าจัง ๆ!"},
    {"key": "avada", "school": "heavy", "idx": 4, "name": "☠️ Avada Kedavra", "short": "☠️ Avada Kedavra", "flavor": "ปล่อยลำแสงมรกตคำสาปพิฆาตทะลุทุกเกราะป้องกันปิดฉากในพริบตา!"},
]

DUEL_SPELLS: Dict[str, Dict[str, Any]] = {sp["key"]: sp for sp in DUEL_SPELL_LIST}

DUEL_SPECIAL_LORE: Dict[Tuple[str, str], str] = {
    ("expelliarmus", "avada"): "ลำแสงสีแดงและเขียวมรกตปะทะกันกลางอากาศแบบแฮร์รี่ vs โวลเดอมอร์ ก่อน **Expelliarmus** จะดีดไม้กายสิทธิ์อีกฝ่ายหลุดมือ!",
    ("avada", "protego"): "คำสาปพิฆาตสีเขียวมรกตพุ่งทะลุเกราะ **Protego** ตรง ๆ ไม่มีคาถาป้องกันใดต้านได้!",
    ("patronum", "silencio"): "ผู้พิทักษ์สีเงินพุ่งแหวกความเงียบสว่างวาบไปทั้งห้องดวล!",
}


def resolve_duel_clash(spell_a: str, spell_b: str) -> Tuple[int, str]:
    """
    Resolves a clash between two spells.
    Returns (outcome, flavor): 0=draw, 1=spell_a wins, -1=spell_b wins.
    """
    if spell_a == spell_b:
        return 0, "ลำแสงชนิดเดียวกันปะทะกันกลางอากาศ — เสมอกัน!"
    sa = DUEL_SPELLS[spell_a]
    sb = DUEL_SPELLS[spell_b]
    if DUEL_SCHOOL_BEATS[sa["school"]] == sb["school"]:
        lore = DUEL_SPECIAL_LORE.get((spell_a, spell_b)) or sa["flavor"]
        return 1, lore
    if DUEL_SCHOOL_BEATS[sb["school"]] == sa["school"]:
        lore = DUEL_SPECIAL_LORE.get((spell_b, spell_a)) or sb["flavor"]
        return -1, lore
    # Same school -> 5-spell balanced cyclic counter (i beats i+1 and i+2 mod 5)
    diff = (sb["idx"] - sa["idx"]) % 5
    if diff in (1, 2):
        lore = DUEL_SPECIAL_LORE.get((spell_a, spell_b)) or f"สายเดียวกันแต่จังหวะเหนือกว่า! {sa['flavor']}"
        return 1, lore
    lore = DUEL_SPECIAL_LORE.get((spell_b, spell_a)) or f"สายเดียวกันแต่จังหวะเหนือกว่า! {sb['flavor']}"
    return -1, lore


# ==================== AI DYNAMIC TRIVIA GENERATOR ====================

def generate_ai_trivia_question(
    llm_fn: Callable[..., str],
    topic: str,
    recent_questions: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Uses the bot's cloud LLM to craft a fresh, accurate 4-choice Thai trivia question on any topic."""
    clean_topic = re.sub(r"[\r\n`]", " ", (topic or "").strip())[:80]
    if not clean_topic:
        return None
    avoid = list(recent_questions or [])[-20:]
    avoid_block = (
        "\nห้ามตั้งคำถามซ้ำหรือคล้ายกับข้อเหล่านี้เด็ดขาด:\n- " + "\n- ".join(avoid)
        if avoid
        else ""
    )
    prompt = (
        f"สร้างคำถามทายปัญหา (Trivia) ภาษาไทยที่สนุก ถูกต้องตามข้อเท็จจริง 100% เกี่ยวกับหัวข้อ: '{clean_topic}' จำนวน 1 ข้อ"
        f"{avoid_block}\n"
        "ตอบเป็น JSON เท่านั้น ห้ามมีข้อความอื่นนอก JSON:\n"
        '{"q": "คำถามภาษาไทยกระชับ", "choices": ["ตัวเลือก1", "ตัวเลือก2", "ตัวเลือก3", "ตัวเลือก4"], "answer": 0, "explain": "เฉลยสั้นๆ 1 ประโยค"}\n'
        "หมายเหตุ: 'answer' ต้องเป็นเลขดัชนี 0, 1, 2 หรือ 3 ที่ตรงกับคำตอบที่ถูกต้องจริง และทั้ง 4 ตัวเลือกต้องไม่ซ้ำกัน"
    )
    msgs = [
        {"role": "system", "content": "You are a strict Thai trivia JSON generator. Output ONLY valid JSON."},
        {"role": "user", "content": prompt},
    ]
    try:
        try:
            raw = llm_fn(msgs, timeout=14.0, max_rounds=1)
        except TypeError:
            raw = llm_fn(msgs)
    except Exception as exc:
        logger.warning(f"[GAMES-TRIVIA] AI question generation error: {exc}")
        return None

    if not raw:
        return None
    # Extract first JSON object even if fenced
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(obj, dict):
        return None
    q_text = str(obj.get("q") or "").strip()
    choices = obj.get("choices")
    explain = str(obj.get("explain") or "ข้อมูลอ้างอิงจากหัวข้อที่เลือก").strip()
    try:
        ans = int(obj.get("answer"))
    except Exception:
        return None
    if (
        not q_text
        or not isinstance(choices, list)
        or len(choices) != 4
        or not (0 <= ans <= 3)
    ):
        return None
    clean_choices = [str(c or "").strip()[:100] for c in choices]
    if any(not c for c in clean_choices) or len(set(clean_choices)) < 4:
        return None
    return {
        "category": f"ai:{clean_topic}",
        "topic_label": f"✨ AI Trivia: {clean_topic}",
        "q": q_text[:280],
        "choices": clean_choices,
        "answer": ans,
        "explain": explain[:260],
    }


# ==================== AI DYNAMIC SONG QUIZ GENERATOR ====================

CONCEPT_DISCOVERY_QUERIES: Dict[str, List[str]] = {
    "mix": ["เพลงฮิตยอดนิยม Official Audio", "Billboard Hot Hits Official Audio", "Anime Opening Official Audio"],
    "thai": ["เพลงไทยยอดนิยม Official Audio", "GMM GRAMMY เพลงฮิต Official MV", "T-Pop ฮิตติดชาร์ต Official Audio"],
    "anime": ["Anime Opening Official Audio", "J-Pop Anime Hits Official MV", "YOASOBI Kenshi Yonezu LiSA Official Audio"],
    "inter": ["Global Pop Hits Official Audio", "English Hit Songs Official Audio", "Pop Rock Classics Official Audio"],
    "kpop": ["K-Pop Hit Songs Official Audio", "K-Pop Popular Official MV", "BLACKPINK BTS NewJeans IVE Official Audio"],
    "hiphop": ["แร็ปไทย ฮิต Official Audio", "Thai Hip Hop Official MV", "US Hip Hop Rap Hits Official Audio"],
    "retro": ["เพลงไทยยุค 90 2000 Official Audio", "เพลงเก่า ยุค 90 ฮิตตลอดกาล Official MV", "90s 2000s Pop Rock Hits Official Audio"],
    "sad": ["เพลงเศร้า อกหัก ไทย Official Audio", "เพลงช้า ซึ้ง อกหัก Official Audio", "Sad Pop Songs Official Audio"],
    "ost": ["Disney Movie Soundtrack Official Audio", "เพลงประกอบภาพยนตร์ การ์ตูน Official Audio", "Game OST Theme Song Official"],
}

_YT_NOISE_TAG_RE = re.compile(
    r"(?:\[[^\]]*(?:official|mv|lyric|audio|live|hd|4k|ost|music video|visualizer)[^\]]*\]"
    r"|【[^】]*】"
    r"|\([^)]*(?:official|lyric|audio|music video|hd|4k|visualizer)[^)]*\))",
    re.IGNORECASE,
)
_YT_NONSONG_RE = re.compile(
    r"(?:รวมเพลง|nonstop|non-stop|เมดเล่ย์|medley|1\s*hour|2\s*hour|1\s*ชม|playlist|compilation|"
    r"karaoke|คาราโอเกะ|instrumental|reaction|cover\s+by|คัฟเวอร์|speed\s*up|slowed|"
    r"mashup|podcast|พอดแคสต์|เรื่องเล่า|เล่าเรื่อง|นิทาน|เดอะโกสท์|the\s*ghost|เรื่องผี|"
    r"vlog|สัมภาษณ์|interview|บรรยาย|สปอย|รีวิว|review|audiobook|หนังสือเสียง|อ่านให้ฟัง|"
    r"พูดคุย|ฟังก่อนนอน|asmr|shorts|ข่าว\b|news\b|gameplay|highlight|cutscene|"
    r"teaser|trailer|tutorial|piano\s+ver|เล่าให้ฟัง|คุยกับ)",
    re.IGNORECASE,
)
_YT_MUSIC_HINT_RE = re.compile(
    r"(?:official|mv|audio|lyric|เนื้อเพลง|ost|topic|vevo|records|music|grammy|แกรมมี่|"
    r"rsiam|อาร์\s*สยาม|genie|genelab|holyfox|whattheduck|loveis|smallroom|boxx|spicydisc|"
    r"เพลง|\s+[-–—:]\s+)",
    re.IGNORECASE,
)


def _parse_clean_yt_song_meta(raw_title: str, channel: str = "") -> Tuple[str, str]:
    """Extracts clean (title, artist) verbatim from a real YouTube music video title + channel."""
    cleaned = _YT_NOISE_TAG_RE.sub(" ", raw_title or "")
    cleaned = re.sub(r"\s*[|｜]\s*(?:official|mv|music|4k|hd).*$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—:|")
    ch = re.sub(r"\s*(?:Official(?:\s+Channel)?|VEVO|Records|Music|Topic)$", "", (channel or "").split(" and ")[0], flags=re.IGNORECASE).strip()

    # Check "Title : Artist" Thai MV convention first
    if " : " in cleaned:
        left, right = [p.strip() for p in cleaned.split(" : ", 1)]
        if left and right:
            return left[:90], right[:70]

    # Check "A - B" / "A – B" / "A // B"
    m_sep = re.split(r"\s+(?:-|–|—|//)\s+", cleaned, maxsplit=1)
    if len(m_sep) == 2 and m_sep[0].strip() and m_sep[1].strip():
        a, b = m_sep[0].strip(), m_sep[1].strip()
        ch_l = ch.lower()
        # Heuristic: if channel matches left or right matches title indicators -> A=Artist, B=Title
        a_is_artist = bool(
            (ch_l and len(ch_l) >= 3 and (ch_l in a.lower() or a.lower() in ch_l))
            or re.fullmatch(r"[A-Za-z0-9.&'\s]{2,26}", a)
        )
        b_is_artist = bool(
            (ch_l and len(ch_l) >= 3 and (ch_l in b.lower() or b.lower() in ch_l))
            or re.search(r"(?:ft\.|feat\.|x\s+|อาร์\s*สยาม|bodyslam)", b, re.IGNORECASE)
        )
        if b_is_artist and not a_is_artist:
            return a[:90], b[:70]
        return b[:90], a[:70]

    return cleaned[:90], (ch[:70] or "YouTube Official")


def discover_youtube_songs_for_concept(
    concept: str,
    gkey: str = "mix",
    recent_titles: Optional[List[str]] = None,
    clean_concept: str = "",
) -> List[Dict[str, Any]]:
    """
    Discovers 100% real, verified YouTube songs matching any concept via fast flat search (~0.8s).
    Eliminates LLM hallucinations like 'รักแรก - บิวกิ้น' or 'อีสานสตอรี่ - Mild'.
    """
    try:
        import yt_dlp  # type: ignore
    except Exception:
        return []

    if clean_concept:
        queries = [f"{clean_concept} Official MV", f"{clean_concept} เพลง Official Audio"]
    else:
        queries = list(CONCEPT_DISCOVERY_QUERIES.get(gkey) or [f"{concept} Official MV"])
    _RNG.shuffle(queries)
    avoid = {str(t).strip().lower() for t in (recent_titles or []) if str(t).strip()}

    discovered: List[Dict[str, Any]] = []
    seen_ids: Set[str] = set()
    seen_titles: Set[str] = set()

    for q in queries[:2]:
        try:
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "extract_flat": True,
                "noplaylist": True,
                "socket_timeout": 6,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(f"ytsearch15:{q}", download=False)
        except Exception as exc:
            logger.warning(f"[GAMES-GSONG] YouTube discovery failed for '{q}': {exc}")
            continue

        for entry in ((info or {}).get("entries") or []):
            if not isinstance(entry, dict):
                continue
            vid = str(entry.get("id") or "").strip()
            raw_t = str(entry.get("title") or "").strip()
            ch = str(entry.get("channel") or entry.get("uploader") or "").strip()
            dur = float(entry.get("duration") or 0)
            if not vid or not raw_t or vid in seen_ids:
                continue
            # Require normal song duration (95s - 360s) to block shorts, long drama MVs & podcasts
            if not (95 <= dur <= 360):
                continue
            if _YT_NONSONG_RE.search(raw_t) or _YT_NONSONG_RE.search(ch):
                continue
            if not (_YT_MUSIC_HINT_RE.search(raw_t) or _YT_MUSIC_HINT_RE.search(ch)):
                continue
            title, artist = _parse_clean_yt_song_meta(raw_t, ch)
            if not title or len(title) < 2:
                continue
            t_low = title.lower()
            if t_low in avoid or t_low in seen_titles:
                continue
            seen_ids.add(vid)
            seen_titles.add(t_low)
            watch_url = f"https://www.youtube.com/watch?v={vid}"
            discovered.append({
                "title": title,
                "artist": artist,
                "genre": f"concept:{clean_concept}" if clean_concept else gkey,
                "query": watch_url,
                "webpage_url": watch_url,
                "yt_raw_title": raw_t,
                "ai_generated": False,
                "yt_discovered": True,
            })
        if len(discovered) >= 8:
            break

    # Attach 3 genuine same-concept distractors from the remaining real YouTube songs
    if len(discovered) >= 4:
        for item in discovered:
            others = [o for o in discovered if o["title"].lower() != item["title"].lower()]
            _RNG.shuffle(others)
            item["distractors"] = [
                {"title": o["title"], "artist": o["artist"], "genre": item["genre"]}
                for o in others[:3]
            ]
    return discovered


def _is_youtube_title_match(quiz_title: str, yt_title: str) -> bool:
    """
    Verifies that the YouTube video found by yt-dlp actually matches the intended quiz song title,
    preventing unrelated fallback YouTube results (e.g. 'แพงอ้าย' returned for fake 'อีสานสตอรี่').
    """
    q_raw = re.sub(r"\s+", " ", (quiz_title or "").strip()).lower()
    y_raw = re.sub(r"\s+", " ", (yt_title or "").strip()).lower()
    if not q_raw or not y_raw:
        return False

    # Reject karaoke/cover/reaction noise unless explicitly part of quiz title
    for bad in ("karaoke", "คาราโอเกะ", "reaction", "remix 1 hour", "1 hour"):
        if bad in y_raw and bad not in q_raw:
            return False

    # Candidate variants: full, outer base without (...)/[...], and inner parens content >= 3 chars
    variants: List[str] = []
    base = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", q_raw).strip()
    if len(base) >= 2:
        variants.append(base)
    if len(q_raw) >= 2 and q_raw not in variants:
        variants.append(q_raw)
    for inner in re.findall(r"[\(\[]([^)\]]+)[\)\]]", q_raw):
        inn = inner.strip()
        if len(inn) >= 3 and inn not in ("op", "op1", "op2", "movie", "live"):
            variants.append(inn)

    y_compact = re.sub(r"[\s\-_.:,;!?'\"]+", "", y_raw)
    for v in variants:
        v_clean = re.sub(r"[\-.:,;!?'\"]+", "", v).strip()
        v_compact = re.sub(r"\s+", "", v_clean)
        if len(v_clean) >= 2 and (v_clean in y_raw or (len(v_compact) >= 3 and v_compact in y_compact)):
            return True

    # Token coverage fallback for multi-word titles
    tokens = [tok for tok in re.findall(r"[a-z0-9\u0e00-\u0e7f]+", base or q_raw) if len(tok) >= 2]
    if tokens:
        matched = sum(1 for tok in tokens if tok in y_raw)
        if matched == len(tokens) or (len(tokens) >= 2 and matched / len(tokens) >= 0.7):
            return True
    return False


def _salvage_partial_song_objects(raw_text: str) -> List[Dict[str, Any]]:
    """Extracts complete song JSON dicts even if the trailing tail of the LLM response hit max_tokens."""
    items: List[Dict[str, Any]] = []
    # Find each standalone song object containing "t" or "title"
    idx = 0
    n = len(raw_text)
    while idx < n:
        start = raw_text.find("{", idx)
        if start < 0:
            break
        if '"songs"' in raw_text[start : start + 40]:
            idx = start + 1
            continue
        depth = 0
        in_str = False
        esc = False
        end = -1
        for j in range(start, n):
            ch = raw_text[j]
            if esc:
                esc = False
                continue
            if ch == "\\" and in_str:
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end = j + 1
                        break
        if end < 0:
            break
        snippet = raw_text[start:end]
        try:
            obj = json.loads(snippet)
            if isinstance(obj, dict) and (obj.get("title") or obj.get("t")):
                items.append(obj)
        except Exception:
            pass
        idx = end
    return items


def generate_ai_song_quiz_batch(
    llm_fn: Callable[..., str],
    concept: str,
    recent_titles: Optional[List[str]] = None,
    count: int = 6,
) -> List[Dict[str, Any]]:
    """
    Uses the bot's cloud LLM to generate a fresh batch of real, famous, playable songs
    matching any user-chosen concept or genre, complete with same-style distractors.
    Uses compact keys so it fits comfortably within 900 output tokens without truncating.
    """
    clean_concept = re.sub(r"[\r\n`]", " ", (concept or "").strip())[:90]
    if not clean_concept or not callable(llm_fn):
        return []
    target_n = max(4, min(int(count or 6), 6))
    avoid = [str(t).strip() for t in (recent_titles or [])[-25:] if str(t).strip()]
    avoid_block = (
        "\nDo NOT repeat any of these songs: " + ", ".join(avoid)
        if avoid
        else ""
    )
    prompt = (
        f"จัดลิสต์เพลงจริงระดับเมกะฮิต (ยอดวิวหลายสิบถึงร้อยล้านวิวบน YouTube) ตรงกับคอนเซปต์: '{clean_concept}' จำนวน {target_n} เพลง"
        f"{avoid_block}\n"
        "กฎเหล็ก:\n"
        "1. ทั้งเพลงเฉลยและตัวเลือกหลอก 3 เพลง ต้องเป็นเพลงดังที่มีอยู่จริง 100% และชื่อศิลปินถูกต้องตรงความจริง (ห้ามแต่งชื่อเพลงหรือชื่อศิลปินปลอมเด็ดขาด คละศิลปินในตัวเลือกหลอก)\n"
        "2. ตัวเลือกหลอก 'd' 3 เพลงให้อยู่ในคอนเซปต์เดียวกัน รูปแบบสั้น \"ชื่อเพลง - ศิลปิน\"\n"
        "3. ตอบเป็น JSON บรรทัดกระชับตามตัวอย่างเท่านั้น ห้ามอธิบายเพิ่ม:\n"
        '{"songs":[{"t":"Let It Go","a":"Idina Menzel","q":"Let It Go Frozen Official","d":["How Far I\'ll Go - Auli\'i Cravalho","Circle of Life - Carmen Twillie","Remember Me - Miguel"]}]}'
    )
    msgs = [
        {"role": "system", "content": "Output compact valid JSON of verified real songs only. Never invent fake titles or misattribute artists."},
        {"role": "user", "content": prompt},
    ]
    try:
        try:
            raw = llm_fn(msgs, timeout=12.0, max_rounds=1, prefer_gemini=True, temperature=0.2)
        except TypeError:
            try:
                raw = llm_fn(msgs, timeout=12.0, max_rounds=1)
            except TypeError:
                raw = llm_fn(msgs)
    except Exception as exc:
        logger.warning(f"[GAMES-GSONG] AI song generation error: {exc}")
        return []
    if not raw:
        return []

    raw_items: Optional[List[Any]] = None
    m = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", raw)
    if m:
        try:
            parsed = json.loads(m.group(0))
            cand_items = parsed.get("songs") if isinstance(parsed, dict) else parsed
            if isinstance(cand_items, list):
                raw_items = cand_items
        except Exception:
            raw_items = None
    if not raw_items:
        # Salvage any complete objects if response was truncated near max_tokens
        raw_items = _salvage_partial_song_objects(raw)
    if not raw_items:
        logger.warning(f"[GAMES-GSONG] Could not parse AI song batch for '{clean_concept}': {raw[:140]}")
        return []

    avoid_lower = {a.lower() for a in avoid}
    seen_lower: Set[str] = set()
    results: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        title = re.sub(r"\s+", " ", str(item.get("title") or item.get("t") or "").strip())[:90]
        artist = re.sub(r"\s+", " ", str(item.get("artist") or item.get("a") or "").strip())[:70]
        query = re.sub(r"\s+", " ", str(item.get("query") or item.get("q") or "").strip())[:140]
        if not title or not artist:
            continue
        t_key = title.lower()
        if t_key in avoid_lower or t_key in seen_lower:
            continue
        seen_lower.add(t_key)
        if not query:
            query = f"{title} {artist} Official Audio"

        clean_dist: List[Dict[str, str]] = []
        d_seen = {t_key}
        raw_dists = item.get("distractors") or item.get("d") or []
        for d in raw_dists:
            dt, da = "", ""
            if isinstance(d, dict):
                dt = re.sub(r"\s+", " ", str(d.get("title") or d.get("t") or "").strip())[:90]
                da = re.sub(r"\s+", " ", str(d.get("artist") or d.get("a") or "").strip())[:70]
            elif isinstance(d, str) and d.strip():
                parts_d = re.split(r"\s+[-–—]\s+", d.strip(), maxsplit=1)
                dt = parts_d[0].strip()[:90]
                da = (parts_d[1].strip()[:70] if len(parts_d) > 1 else artist)
            if dt and da and dt.lower() not in d_seen:
                d_seen.add(dt.lower())
                clean_dist.append({"title": dt, "artist": da, "genre": f"concept:{clean_concept}"})
            if len(clean_dist) >= 3:
                break

        results.append({
            "title": title,
            "artist": artist,
            "genre": f"concept:{clean_concept}",
            "query": query,
            "distractors": clean_dist,
            "ai_generated": True,
        })
    return results


# ==================== MAIN PARTY GAMES MANAGER ====================

def _chunk_rows(buttons: List[Dict[str, Any]], per_row: int = 4) -> List[Dict[str, Any]]:
    return [{"type": 1, "components": buttons[i:i + per_row]} for i in range(0, len(buttons), per_row)]


class JarvisCloudGamesManager:
    """Thread-safe controller for Spyfall, Kira Hunt, Kahoot AI Trivia, and Wizard Spell Duel."""

    def __init__(self, bot: Any) -> None:
        self._bot = bot
        self._lock = threading.RLock()
        self._spies: Dict[str, Dict[str, Any]] = {}
        self._kiras: Dict[str, Dict[str, Any]] = {}
        self._duels: Dict[str, Dict[str, Any]] = {}
        self._song_quizzes: Dict[str, Dict[str, Any]] = {}
        self._recent_songs: Dict[str, List[str]] = {}
        self._quiz_track_cache: Dict[str, Any] = {}
        self._ai_song_queues: Dict[str, List[Dict[str, Any]]] = {}
        self._ai_song_refill_busy: Set[str] = set()
        self._akinators: Dict[str, Dict[str, Any]] = {}
        self._reminders: Dict[str, Dict[str, Any]] = {}
        self._reminder_timers: Dict[str, threading.Timer] = {}
        self._kahoot_timers: Dict[str, threading.Timer] = {}
        self._pubgs: Dict[str, Dict[str, Any]] = {}
        self._bets: Dict[str, Dict[str, Any]] = {}

    def _prune(self, store: Dict[str, Dict[str, Any]], max_items: int = 25) -> None:
        if len(store) <= max_items:
            return
        oldest = sorted(store.items(), key=lambda kv: float(kv[1].get("created_at", 0.0)))
        for k, _ in oldest[: len(store) - max_items]:
            store.pop(k, None)

    def _display_name(self, uid: str, fallback: str) -> str:
        fn = getattr(self._bot, "_get_preferred_name", None)
        if callable(fn):
            try:
                return str(fn(str(uid), fallback))
            except Exception:
                pass
        return fallback

    def _award_points(self, uid: str, uname: str, delta: int, count_correct: bool = False) -> int:
        with self._bot._lock:
            e = self._bot._scores.setdefault(str(uid), {"name": uname, "points": 0, "correct": 0})
            e["name"] = uname
            e["points"] = max(0, int(e.get("points", 0)) + int(delta))
            if count_correct:
                e["correct"] = int(e.get("correct", 0)) + 1
            pts = int(e["points"])
            self._bot._save_state_unlocked()
        return pts

    def _get_points(self, uid: str) -> int:
        with self._bot._lock:
            return int((self._bot._scores.get(str(uid)) or {}).get("points", 0))

    def shutdown(self) -> None:
        with self._lock:
            timers = list(self._kahoot_timers.values()) + list(self._reminder_timers.values())
            self._kahoot_timers.clear()
            self._reminder_timers.clear()
        for t in timers:
            try:
                t.cancel()
            except Exception:
                pass

    # ==================== 1A. SPYFALL (/spy) ====================

    def create_spy_lobby(self, channel_id: str, host_id: str, host_name: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        gid = uuid.uuid4().hex[:8]
        disp = self._display_name(host_id, host_name)
        s = {
            "id": gid,
            "channel_id": channel_id,
            "host_id": str(host_id),
            "players": {str(host_id): disp},
            "phase": "lobby",
            "location": None,
            "spy_id": None,
            "roles": {},
            "votes": {},
            "winner_side": None,
            "summary_note": "",
            "created_at": time.time(),
        }
        with self._lock:
            self._spies[gid] = s
            self._prune(self._spies)
            return self._render_spy(s)

    def _render_spy(self, s: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        gid = s["id"]
        players = s["players"]
        plist = ", ".join(f"<@{u}>" for u in players) if players else "*(ยังไม่มีผู้เล่น)*"
        phase = s["phase"]

        if phase == "lobby":
            embed = {
                "title": "🕵️ Spyfall — สายลับจับพิรุธ (ห้องรับสมัคร)",
                "description": (
                    f"**ผู้เล่นในห้อง ({len(players)}/8 คน):** {plist}\n\n"
                    "📋 **วิธีเล่น:** ทุกคนจะได้ชื่อ **สถานที่เดียวกัน + บทบาท** ยกเว้น **สายลับ 1 คน** ที่ไม่รู้สถานที่!\n"
                    "เปิดไมค์ผลัดกันถามคำถามจับพิรุธในห้องเสียง แล้วกดโหวตจับสายลับให้ได้ (ต้องการอย่างน้อย **3 คน**)"
                ),
                "color": COLOR_SPY,
                "footer": {"text": "กด ✋ เข้าร่วม แล้วให้คนเปิดห้องกด 🎬 เริ่มเกม!"},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "✋ เข้าร่วม", "custom_id": f"jarvis:spy:{gid}:join"},
                    {"type": 2, "style": 2, "label": "🚪 ออก", "custom_id": f"jarvis:spy:{gid}:leave"},
                    {"type": 2, "style": 1, "label": "🎬 เริ่มเกม!", "custom_id": f"jarvis:spy:{gid}:start"},
                    {"type": 2, "style": 4, "label": "🛑 ยกเลิก", "custom_id": f"jarvis:spy:{gid}:cancel"},
                ],
            }]
            return embed, comps

        if phase == "playing":
            embed = {
                "title": "🕵️ Spyfall — กำลังจับพิรุธ!",
                "description": (
                    f"**ผู้เล่น ({len(players)} คน):** {plist}\n\n"
                    "1️⃣ กดปุ่ม **🔍 ดูบทบาทลับ** (ข้อความลับเห็นคนเดียว!)\n"
                    "2️⃣ ผลัดกันยิงคำถามเช็กพิรุธในห้องเสียง (สายลับต้องเนียนให้รอด!)\n"
                    "3️⃣ พร้อมชี้ตัวแล้วกด **🗳️ เปิดโหวตจับสายลับ**"
                ),
                "color": COLOR_SPY,
                "footer": {"text": "ชาวบ้านจับสายลับได้ +15 แต้ม/คน • สายลับรอด +20 แต้ม"},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 1, "label": "🔍 ดูบทบาทลับของฉัน", "custom_id": f"jarvis:spy:{gid}:role"},
                    {"type": 2, "style": 3, "label": "🗳️ เปิดโหวตจับสายลับ", "custom_id": f"jarvis:spy:{gid}:vote_open"},
                    {"type": 2, "style": 4, "label": "🏁 เฉลยจบเกม", "custom_id": f"jarvis:spy:{gid}:reveal"},
                ],
            }]
            return embed, comps

        if phase == "voting":
            votes = s["votes"]
            tally: Dict[str, int] = {}
            for target in votes.values():
                tally[target] = tally.get(target, 0) + 1
            tally_lines = [
                f"• <@{u}> (**{name}**): `{tally.get(u, 0)}` โหวต"
                for u, name in players.items()
            ]
            embed = {
                "title": "🗳️ Spyfall — เปิดโหวตชี้ตัวสายลับ!",
                "description": (
                    f"**โหวตแล้ว {len(votes)}/{len(players)} คน:**\n"
                    + "\n".join(tally_lines)
                    + "\n\nกดชื่อคนที่คุณสงสัยว่าเป็นสายลับด้านล่าง (ครบทุกคนเฉลยทันที!)"
                ),
                "color": COLOR_KAHOOT,
                "footer": {"text": "สายลับต้องลุ้นอย่าให้โดนโหวตสูงสุด!"},
            }
            p_btns = [
                {"type": 2, "style": 1, "label": f"🎯 {name[:20]}", "custom_id": f"jarvis:spy:{gid}:vote:{u}"}
                for u, name in list(players.items())[:12]
            ]
            rows = _chunk_rows(p_btns, per_row=4)
            rows.append({
                "type": 1,
                "components": [
                    {"type": 2, "style": 2, "label": "🔍 ดูบทบาทลับ", "custom_id": f"jarvis:spy:{gid}:role"},
                    {"type": 2, "style": 4, "label": "🏁 ปิดโหวตเฉลยเลย", "custom_id": f"jarvis:spy:{gid}:vote_close"},
                ],
            })
            return embed, rows

        # finished
        loc_name = (s.get("location") or {}).get("name", "ไม่ระบุ")
        spy_uid = s.get("spy_id")
        role_lines = []
        for u in players:
            if u == spy_uid:
                role_lines.append(f"• <@{u}> — 🕵️ **สายลับ (SPY)**")
            else:
                r_txt = s["roles"].get(u, "ชาวบ้าน")
                role_lines.append(f"• <@{u}> — 👤 {r_txt}")
        embed = {
            "title": "🏁 Spyfall — จบเกมเฉลยบทบาท!",
            "description": (
                f"{s.get('summary_note', '')}\n\n"
                f"📍 **สถานที่จริง:** {loc_name}\n"
                f"🕵️ **สายลับตัวจริง:** <@{spy_uid}>\n\n"
                "**บทบาททั้งหมด:**\n" + "\n".join(role_lines)
            ),
            "color": COLOR_WIN,
            "footer": {"text": "พิมพ์ /spy เพื่อเปิดรอบใหม่ หรือ /leaderboard ดูคะแนนสะสม"},
        }
        return embed, [{"type": 1, "components": [{"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"}]}]

    def _finish_spy_unlocked(self, s: Dict[str, Any], force_reveal: bool = False) -> None:
        s["phase"] = "finished"
        spy_id = s.get("spy_id")
        votes = s.get("votes") or {}
        if force_reveal or not votes:
            s["winner_side"] = "revealed"
            s["summary_note"] = "📢 **เปิดเฉลยจบเกม!** (ไม่มีการนับคะแนนโหวต)"
            return

        tally: Dict[str, int] = {}
        for target in votes.values():
            tally[target] = tally.get(target, 0) + 1
        max_v = max(tally.values())
        top_targets = [u for u, c in tally.items() if c == max_v]

        if len(top_targets) == 1 and top_targets[0] == spy_id:
            s["winner_side"] = "citizens"
            for u, nm in s["players"].items():
                if u != spy_id:
                    self._award_points(u, nm, 15, count_correct=True)
            s["summary_note"] = f"🎉 **ชาวบ้านชนะ!** จับสายลับ <@{spy_id}> ได้คาหนังคาเขา (`{max_v}` โหวต) — ชาวบ้านทุกคนรับ **+15 แต้ม**!"
        else:
            s["winner_side"] = "spy"
            if spy_id and spy_id in s["players"]:
                self._award_points(spy_id, s["players"][spy_id], 20, count_correct=True)
            if len(top_targets) > 1:
                s["summary_note"] = f"😈 **สายลับชนะ!** คะแนนโหวตเสมอกัน จับตัวไม่ได้ — <@{spy_id}> เนียนรอด รับ **+20 แต้ม**!"
            else:
                accused = top_targets[0]
                s["summary_note"] = f"😈 **สายลับชนะ!** ทุกคนโหวตผิดไปจับ <@{accused}> (`{max_v}` โหวต) — สายลับ <@{spy_id}> รับ **+20 แต้ม**!"

    def handle_spy_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        gid, action = parts[2], parts[3]
        arg = parts[4] if len(parts) >= 5 else ""
        disp = self._display_name(uid, uname)

        with self._lock:
            s = self._spies.get(gid)
            if not s:
                self._bot.respond_interaction(int_id, int_token, content="⏳ ห้อง Spyfall นี้หมดอายุแล้วครับ พิมพ์ `/spy` เปิดใหม่ได้เลย!", ephemeral=True)
                return

            if action == "join":
                if s["phase"] != "lobby":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ เกมเริ่มไปแล้วครับ รอจบรอบนี้ก่อนนะ", ephemeral=True)
                    return
                if uid in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="✅ คุณอยู่ในห้องเกมนี้แล้วครับ!", ephemeral=True)
                    return
                if len(s["players"]) >= 8:
                    self._bot.respond_interaction(int_id, int_token, content="🚫 ห้องเต็มแล้ว (สูงสุด 8 คน)", ephemeral=True)
                    return
                s["players"][uid] = disp
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "leave":
                if s["phase"] != "lobby":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ เกมกำลังเล่นอยู่ ออกไม่ได้ครับ", ephemeral=True)
                    return
                if uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="คุณไม่ได้อยู่ในห้องนี้ครับ", ephemeral=True)
                    return
                s["players"].pop(uid, None)
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "cancel":
                if uid != s["host_id"] and not self._bot._is_owner(uid):
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะคนเปิดห้องหรือ Headmaster ที่ยกเลิกได้ครับ", ephemeral=True)
                    return
                self._spies.pop(gid, None)
                self._bot.respond_interaction(int_id, int_token, response_type=7, content="🛑 ยกเลิกห้อง Spyfall เรียบร้อยแล้วครับ", embed=None, components=[])
                return

            if action == "start":
                if s["phase"] != "lobby":
                    return
                if len(s["players"]) < 3:
                    self._bot.respond_interaction(int_id, int_token, content="👥 ต้องมีผู้เล่นอย่างน้อย **3 คน** ถึงจะเริ่ม Spyfall ได้ครับ!", ephemeral=True)
                    return
                loc = _RNG.choice(SPYFALL_LOCATIONS)
                uids = list(s["players"].keys())
                spy_id = _RNG.choice(uids)
                roles_pool = list(loc["roles"])
                _RNG.shuffle(roles_pool)
                roles_map: Dict[str, str] = {}
                r_idx = 0
                for u in uids:
                    if u == spy_id:
                        roles_map[u] = "สายลับ (SPY)"
                    else:
                        roles_map[u] = roles_pool[r_idx % len(roles_pool)]
                        r_idx += 1
                s["location"] = loc
                s["spy_id"] = spy_id
                s["roles"] = roles_map
                s["phase"] = "playing"
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "role":
                if uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="👀 คุณไม่ได้ร่วมเล่นในรอบนี้ครับ", ephemeral=True)
                    return
                if s["phase"] == "lobby":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ รอกดเริ่มเกมก่อนครับ", ephemeral=True)
                    return
                if uid == s["spy_id"]:
                    msg = (
                        "🕵️ **ความลับสุดยอด: คุณคือ สายลับ (SPY)!**\n"
                        "• คุณ **ไม่รู้สถานที่** — ฟังเพื่อนถามตอบกันแล้วเดาให้เนียน อย่าให้เพื่อนจับได้!\n"
                        "• ถ้ารอดโหวตได้ รับเลย **+20 แต้ม**!"
                    )
                else:
                    loc_name = (s.get("location") or {}).get("name", "")
                    my_role = s["roles"].get(uid, "ชาวบ้าน")
                    msg = (
                        f"📍 **สถานที่ของคุณ:** {loc_name}\n"
                        f"🎭 **บทบาท:** {my_role}\n"
                        "• ถามคำถามเช็กเพื่อนแบบอย่าใบ้โจ่งแจ้งเกินไป เดี๋ยวสายลับเดาออก!"
                    )
                self._bot.respond_interaction(int_id, int_token, content=msg, ephemeral=True)
                return

            if action == "vote_open":
                if s["phase"] != "playing":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ ตอนนี้ไม่ได้อยู่ในช่วงจับพิรุธครับ", ephemeral=True)
                    return
                if uid not in s["players"] and not self._bot._is_owner(uid):
                    self._bot.respond_interaction(int_id, int_token, content="👀 เฉพาะผู้เล่นในรอบนี้ที่เปิดโหวตได้ครับ", ephemeral=True)
                    return
                s["phase"] = "voting"
                s["votes"] = {}
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "vote" and arg:
                if s["phase"] != "voting":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ ปิดโหวตไปแล้วครับ", ephemeral=True)
                    return
                if uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="👀 เฉพาะผู้เล่นในเกมที่โหวตได้ครับ", ephemeral=True)
                    return
                if arg not in s["players"]:
                    return
                s["votes"][uid] = arg
                if len(s["votes"]) >= len(s["players"]):
                    self._finish_spy_unlocked(s, force_reveal=False)
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action in ("vote_close", "reveal"):
                if s["phase"] == "finished":
                    return
                if uid != s["host_id"] and not self._bot._is_owner(uid) and uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะผู้เล่นในเกมหรือ Headmaster ที่เฉลยได้ครับ", ephemeral=True)
                    return
                self._finish_spy_unlocked(s, force_reveal=(action == "reveal"))
                embed, comps = self._render_spy(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

    # ==================== 1B. KIRA HUNT (/kira — Death Note) ====================

    def create_kira_lobby(self, channel_id: str, host_id: str, host_name: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        gid = uuid.uuid4().hex[:8]
        disp = self._display_name(host_id, host_name)
        s = {
            "id": gid,
            "channel_id": channel_id,
            "host_id": str(host_id),
            "players": {str(host_id): disp},
            "phase": "lobby",
            "kira_id": None,
            "l_id": None,
            "l_scanned_target": None,
            "votes": {},
            "winner_side": None,
            "summary_note": "",
            "created_at": time.time(),
        }
        with self._lock:
            self._kiras[gid] = s
            self._prune(self._kiras)
            return self._render_kira(s)

    def _render_kira(self, s: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        gid = s["id"]
        players = s["players"]
        plist = ", ".join(f"<@{u}>" for u in players) if players else "*(ยังไม่มีผู้เล่น)*"
        phase = s["phase"]

        if phase == "lobby":
            embed = {
                "title": "🍎 Kira Hunt — ใครคือคิระ? (Death Note 5 นาที)",
                "description": (
                    f"**ผู้เล่นในห้อง ({len(players)}/8 คน):** {plist}\n\n"
                    "📓 **กติกา:** ระบบจะสุ่ม **🍎 คิระ (1 คน)** + **🔍 แอล L (1 คน — สืบสวนลับได้ 1 ครั้ง!)** + **🚓 ทีมสืบสวน**\n"
                    "คุยถกเถียงจับพิรุธกันในห้องเสียง (คิระสามารถปลอมตัวเป็น L ปั่นเพื่อนได้!) แล้วโหวตจับคิระ (ต้องการอย่างน้อย **3 คน**)"
                ),
                "color": COLOR_KIRA,
                "footer": {"text": "กด ✋ เข้าร่วม แล้วกด 🍎 เริ่มเกม!"},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "✋ เข้าร่วม", "custom_id": f"jarvis:kira:{gid}:join"},
                    {"type": 2, "style": 2, "label": "🚪 ออก", "custom_id": f"jarvis:kira:{gid}:leave"},
                    {"type": 2, "style": 4, "label": "🍎 เริ่มเกม!", "custom_id": f"jarvis:kira:{gid}:start"},
                    {"type": 2, "style": 2, "label": "🛑 ยกเลิก", "custom_id": f"jarvis:kira:{gid}:cancel"},
                ],
            }]
            return embed, comps

        if phase == "playing":
            scan_status = "✅ แอลใช้สิทธิ์สืบสวนแล้ว!" if s.get("l_scanned_target") else "⏳ แอลยังไม่ใช้สิทธิ์สืบสวน"
            embed = {
                "title": "🍎 Kira Hunt — กำลังสืบสวนหาตัวคิระ!",
                "description": (
                    f"**ผู้เล่น ({len(players)} คน):** {plist}\n"
                    f"**สถานะเบาะแส:** {scan_status}\n\n"
                    "1️⃣ กด **👁️ ดูบทบาทลับของฉัน** (เห็นคนเดียว)\n"
                    "2️⃣ คนที่ได้เป็น **🔍 แอล (L)** กดปุ่ม **🔎 แอลสืบสวน** เพื่อแอบเช็ก 1 คนว่าเป็นคิระหรือไม่\n"
                    "3️⃣ ถกเถียงกันให้สุดในห้องเสียง แล้วกด **🗳️ เปิดโหวตจับคิระ**!"
                ),
                "color": COLOR_KIRA,
                "footer": {"text": "จับคิระได้: ทีมสืบสวน+L รับ +15 แต้ม/คน • คิระรอด: รับ +20 แต้ม"},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 1, "label": "👁️ ดูบทบาทลับ", "custom_id": f"jarvis:kira:{gid}:role"},
                    {"type": 2, "style": 2, "label": "🔎 แอลสืบสวน (เฉพาะ L)", "custom_id": f"jarvis:kira:{gid}:l_menu"},
                    {"type": 2, "style": 3, "label": "🗳️ เปิดโหวตจับคิระ", "custom_id": f"jarvis:kira:{gid}:vote_open"},
                    {"type": 2, "style": 4, "label": "🏁 เฉลยจบเกม", "custom_id": f"jarvis:kira:{gid}:reveal"},
                ],
            }]
            return embed, comps

        if phase == "voting":
            votes = s["votes"]
            tally: Dict[str, int] = {}
            for target in votes.values():
                tally[target] = tally.get(target, 0) + 1
            tally_lines = [f"• <@{u}> (**{name}**): `{tally.get(u, 0)}` โหวต" for u, name in players.items()]
            embed = {
                "title": "🗳️ Kira Hunt — โหวตจับกุมคิระ!",
                "description": (
                    f"**โหวตแล้ว {len(votes)}/{len(players)} คน:**\n"
                    + "\n".join(tally_lines)
                    + "\n\nกดเลือกคนที่คุณเชื่อว่าเป็นเจ้าของสมุด Death Note!"
                ),
                "color": COLOR_KAHOOT,
                "footer": {"text": "โหวตครบทุกคนเฉลยทันที!"},
            }
            p_btns = [
                {"type": 2, "style": 4, "label": f"📓 {name[:20]}", "custom_id": f"jarvis:kira:{gid}:vote:{u}"}
                for u, name in list(players.items())[:12]
            ]
            rows = _chunk_rows(p_btns, per_row=4)
            rows.append({
                "type": 1,
                "components": [
                    {"type": 2, "style": 2, "label": "👁️ ดูบทบาทลับ", "custom_id": f"jarvis:kira:{gid}:role"},
                    {"type": 2, "style": 1, "label": "🏁 ปิดโหวตเฉลยเลย", "custom_id": f"jarvis:kira:{gid}:vote_close"},
                ],
            })
            return embed, rows

        # finished
        kira_id, l_id = s.get("kira_id"), s.get("l_id")
        role_lines = []
        for u in players:
            if u == kira_id:
                role_lines.append(f"• <@{u}> — 🍎 **คิระ (KIRA)**")
            elif u == l_id:
                role_lines.append(f"• <@{u}> — 🔍 **ยอดนักสืบ แอล (L)**")
            else:
                role_lines.append(f"• <@{u}> — 🚓 **ทีมสืบสวน (Task Force)**")
        embed = {
            "title": "📓 Kira Hunt — ปิดคดี Death Note!",
            "description": f"{s.get('summary_note', '')}\n\n**เฉลยบทบาททั้งหมด:**\n" + "\n".join(role_lines),
            "color": COLOR_WIN,
            "footer": {"text": "พิมพ์ /kira เพื่อเปิดคดีใหม่ หรือ /leaderboard ดูคะแนนสะสม"},
        }
        return embed, [{"type": 1, "components": [{"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"}]}]

    def _finish_kira_unlocked(self, s: Dict[str, Any], force_reveal: bool = False) -> None:
        s["phase"] = "finished"
        kira_id = s.get("kira_id")
        votes = s.get("votes") or {}
        if force_reveal or not votes:
            s["winner_side"] = "revealed"
            s["summary_note"] = "📢 **เปิดเฉลยคดี Death Note!** (ไม่มีการนับคะแนนโหวต)"
            return

        tally: Dict[str, int] = {}
        for target in votes.values():
            tally[target] = tally.get(target, 0) + 1
        max_v = max(tally.values())
        top_targets = [u for u, c in tally.items() if c == max_v]

        if len(top_targets) == 1 and top_targets[0] == kira_id:
            s["winner_side"] = "taskforce"
            for u, nm in s["players"].items():
                if u != kira_id:
                    self._award_points(u, nm, 15, count_correct=True)
            s["summary_note"] = f"⚖️ **ความยุติธรรมชนะ!** จับคิระ <@{kira_id}> ได้สำเร็จ (`{max_v}` โหวต) — แอลและทีมสืบสวนทุกคนรับ **+15 แต้ม**!"
        else:
            s["winner_side"] = "kira"
            if kira_id and kira_id in s["players"]:
                self._award_points(kira_id, s["players"][kira_id], 20, count_correct=True)
            if len(top_targets) > 1:
                s["summary_note"] = f"🍎 **คิระชนะ!** ทีมสืบสวนเสียงแตกโหวตเสมอ — <@{kira_id}> รอดไปสร้างโลกใหม่ รับ **+20 แต้ม**!"
            else:
                accused = top_targets[0]
                s["summary_note"] = f"🍎 **คิระชนะ!** ทีมสืบสวนจับแพะใส่ <@{accused}> (`{max_v}` โหวต) — คิระตัวจริง <@{kira_id}> รับ **+20 แต้ม**!"

    def handle_kira_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        gid, action = parts[2], parts[3]
        arg = parts[4] if len(parts) >= 5 else ""
        disp = self._display_name(uid, uname)

        with self._lock:
            s = self._kiras.get(gid)
            if not s:
                self._bot.respond_interaction(int_id, int_token, content="⏳ ห้อง Kira Hunt นี้หมดอายุแล้วครับ พิมพ์ `/kira` เปิดใหม่ได้เลย!", ephemeral=True)
                return

            if action == "join":
                if s["phase"] != "lobby":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ เกมเริ่มไปแล้วครับ", ephemeral=True)
                    return
                if uid in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="✅ คุณอยู่ในห้องเกมนี้แล้วครับ!", ephemeral=True)
                    return
                if len(s["players"]) >= 8:
                    self._bot.respond_interaction(int_id, int_token, content="🚫 ห้องเต็มแล้ว (สูงสุด 8 คน)", ephemeral=True)
                    return
                s["players"][uid] = disp
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "leave":
                if s["phase"] != "lobby":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ เกมกำลังเล่นอยู่ ออกไม่ได้ครับ", ephemeral=True)
                    return
                s["players"].pop(uid, None)
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "cancel":
                if uid != s["host_id"] and not self._bot._is_owner(uid):
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะคนเปิดห้องหรือ Headmaster ที่ยกเลิกได้ครับ", ephemeral=True)
                    return
                self._kiras.pop(gid, None)
                self._bot.respond_interaction(int_id, int_token, response_type=7, content="🛑 ยกเลิกห้อง Kira Hunt เรียบร้อยแล้วครับ", embed=None, components=[])
                return

            if action == "start":
                if s["phase"] != "lobby":
                    return
                if len(s["players"]) < 3:
                    self._bot.respond_interaction(int_id, int_token, content="👥 ต้องมีผู้เล่นอย่างน้อย **3 คน** ถึงจะเริ่ม Kira Hunt ได้ครับ!", ephemeral=True)
                    return
                uids = list(s["players"].keys())
                _RNG.shuffle(uids)
                s["kira_id"] = uids[0]
                s["l_id"] = uids[1]
                s["l_scanned_target"] = None
                s["phase"] = "playing"
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "role":
                if uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="👀 คุณไม่ได้ร่วมเล่นในรอบนี้ครับ", ephemeral=True)
                    return
                if uid == s["kira_id"]:
                    msg = (
                        "🍎 **ความลับสุดยอด: คุณคือ คิระ (KIRA)!**\n"
                        "• เนียนให้เหมือนทีมสืบสวน หรือแกล้งสวมรอยเป็น L ปั่นหัวเพื่อนได้เลย!\n"
                        "• ถ้ารอดจากการโหวตได้ รับ **+20 แต้ม**!"
                    )
                elif uid == s["l_id"]:
                    msg = (
                        "🔍 **ความลับสุดยอด: คุณคือ ยอดนักสืบ แอล (L)!**\n"
                        "• คุณมีสิทธิ์กดปุ่ม **🔎 แอลสืบสวน** เพื่อตรวจ 1 คนแบบลับ ๆ ได้ 1 ครั้ง!\n"
                        "• โน้มน้าวทีมสืบสวนให้เชื่อคุณและโหวตจับคิระให้ได้ (+15 แต้ม)!"
                    )
                else:
                    msg = (
                        "🚓 **บทบาทของคุณ: ทีมสืบสวน (Task Force)**\n"
                        "• ฟังเบาะแสจาก L ตัวจริง (ระวังคิระปลอมตัวเป็น L!) แล้วช่วยกันโหวตจับคิระให้ได้ (+15 แต้ม)!"
                    )
                self._bot.respond_interaction(int_id, int_token, content=msg, ephemeral=True)
                return

            if action == "l_menu":
                if s["phase"] != "playing":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ ใช้สิทธิ์สืบสวนได้เฉพาะช่วงกำลังเล่นครับ", ephemeral=True)
                    return
                if uid != s["l_id"]:
                    self._bot.respond_interaction(int_id, int_token, content="🕵️ ปุ่มนี้สงวนสิทธิ์เฉพาะ **แอล (L)** เท่านั้นครับ!", ephemeral=True)
                    return
                if s.get("l_scanned_target"):
                    t_uid = s["l_scanned_target"]
                    verdict = "🍎 **เป็นคิระ (KIRA)!**" if t_uid == s["kira_id"] else "🚓 **ผู้บริสุทธิ์ (ไม่ใช่คิระ)**"
                    self._bot.respond_interaction(int_id, int_token, content=f"🔎 คุณใช้สิทธิ์สืบสวนไปแล้วครับ: ผลตรวจ <@{t_uid}> → {verdict}", ephemeral=True)
                    return
                targets = [(u, nm) for u, nm in s["players"].items() if u != uid]
                btns = [
                    {"type": 2, "style": 1, "label": f"🔎 ตรวจ {nm[:18]}", "custom_id": f"jarvis:kira:{gid}:scan:{u}"}
                    for u, nm in targets[:12]
                ]
                self._bot.respond_interaction(
                    int_id,
                    int_token,
                    content="🔍 **โหมดลับของ L:** เลือก 1 คนที่ต้องการสืบสวนประวัติ (ใช้ได้ครั้งเดียวในรอบนี้!)",
                    components=_chunk_rows(btns, per_row=4),
                    ephemeral=True,
                )
                return

            if action == "scan" and arg:
                if uid != s["l_id"] or s["phase"] != "playing":
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ ไม่มีสิทธิ์สืบสวนในรอบนี้ครับ", ephemeral=True)
                    return
                if s.get("l_scanned_target"):
                    self._bot.respond_interaction(int_id, int_token, content="⏳ คุณใช้สิทธิ์สืบสวนครบแล้วครับ", ephemeral=True)
                    return
                if arg not in s["players"]:
                    return
                s["l_scanned_target"] = arg
                verdict = "🍎 **แจ็กพอต! คนนี้คือ คิระ (KIRA) ตัวจริง!**" if arg == s["kira_id"] else "🚓 **คนนี้เป็นผู้บริสุทธิ์ (ไม่ใช่คิระ)**"
                self._bot.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,
                    content=f"🔍 **ผลสืบสวนลับของ L:** <@{arg}> ({s['players'][arg]}) → {verdict}",
                    components=[],
                )
                return

            if action == "vote_open":
                if s["phase"] != "playing":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ ตอนนี้ไม่ได้อยู่ในช่วงสืบสวนครับ", ephemeral=True)
                    return
                if uid not in s["players"] and not self._bot._is_owner(uid):
                    self._bot.respond_interaction(int_id, int_token, content="👀 เฉพาะผู้เล่นในเกมที่เปิดโหวตได้ครับ", ephemeral=True)
                    return
                s["phase"] = "voting"
                s["votes"] = {}
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "vote" and arg:
                if s["phase"] != "voting":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ ปิดโหวตไปแล้วครับ", ephemeral=True)
                    return
                if uid not in s["players"] or arg not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="👀 เฉพาะผู้เล่นในเกมที่โหวตได้ครับ", ephemeral=True)
                    return
                s["votes"][uid] = arg
                if len(s["votes"]) >= len(s["players"]):
                    self._finish_kira_unlocked(s, force_reveal=False)
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action in ("vote_close", "reveal"):
                if s["phase"] == "finished":
                    return
                if uid != s["host_id"] and not self._bot._is_owner(uid) and uid not in s["players"]:
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะผู้เล่นในเกมหรือ Headmaster ที่เฉลยได้ครับ", ephemeral=True)
                    return
                self._finish_kira_unlocked(s, force_reveal=(action == "reveal"))
                embed, comps = self._render_kira(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

    # ==================== 3. KAHOOT TIMED TRIVIA HELPER ====================

    def schedule_kahoot_reveal(self, tid: str, int_token: str, duration_sec: float = KAHOOT_DURATION_SEC) -> None:
        def _on_timeout() -> None:
            self.finish_kahoot_round(tid, int_token=int_token)

        t = threading.Timer(max(1.0, float(duration_sec)), _on_timeout)
        t.daemon = True
        with self._lock:
            old = self._kahoot_timers.pop(tid, None)
            if old:
                old.cancel()
            self._kahoot_timers[tid] = t
        t.start()

    def finish_kahoot_round(self, tid: str, int_token: Optional[str] = None) -> Optional[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
        with self._lock:
            old = self._kahoot_timers.pop(tid, None)
            if old:
                old.cancel()
        with self._bot._lock:
            s = self._bot._trivias.get(tid)
            if not s or s.get("solved"):
                return None
            s["solved"] = True
            answers: Dict[str, Tuple[int, float, str]] = dict(s.get("kahoot_answers") or {})
            correct_list = sorted(
                [(uid, ts, nm) for uid, (choice, ts, nm) in answers.items() if choice == s["answer"]],
                key=lambda x: x[1],
            )
            winners_summary: List[str] = []
            for rank, (uid, _ts, nm) in enumerate(correct_list):
                bonus = 5 if rank == 0 else 0
                gain = 10 + bonus
                e = self._bot._scores.setdefault(uid, {"name": nm, "points": 0, "correct": 0})
                e["name"] = nm
                e["points"] = int(e.get("points", 0)) + gain
                e["correct"] = int(e.get("correct", 0)) + 1
                tag = f"⚡ **+{gain} แต้ม** *(ไวสุด!)*" if bonus else f"**+{gain} แต้ม**"
                winners_summary.append(f"• <@{uid}> {tag} (สะสม `{e['points']}` แต้ม)")
            if correct_list:
                s["winner_id"] = correct_list[0][0]
                self._bot._save_state_unlocked()
            s["kahoot_winners_lines"] = winners_summary
            embed, comps = self._bot._render_trivia(s)
            tok = int_token or str(s.get("int_token") or "")

        if tok:
            try:
                self._bot.edit_interaction_response(tok, embed=embed, components=comps)
            except Exception as exc:
                logger.warning(f"[GAMES-KAHOOT] Failed to edit reveal card: {exc}")
        return embed, comps

    # ==================== 4. WIZARD SPELL DUEL (/duel) ====================

    def create_duel(
        self,
        channel_id: str,
        challenger_id: str,
        challenger_name: str,
        opponent_id: str,
        opponent_name: str,
        bet: int = 10,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]], Optional[List[Dict[str, Any]]]]:
        c_uid, o_uid = str(challenger_id), str(opponent_id)
        if not o_uid or o_uid == c_uid:
            return False, "🪄 ท้าดวลตัวเองไม่ได้ครับ เลือกแท็กเพื่อนอีกคนได้เลย!", None, None
        if o_uid == str(getattr(self._bot, "_bot_user_id", "") or ""):
            return False, "🤖 อย่าท้าดวลกับระบบเลยครับ เดี๋ยวจะแพ้ตั้งแต่ยังไม่ชักไม้กายสิทธิ์ — ท้าเพื่อนในเซิร์ฟเวอร์แทนนะ!", None, None

        bet_val = max(0, min(100, int(bet)))
        if bet_val > 0:
            c_pts = self._get_points(c_uid)
            o_pts = self._get_points(o_uid)
            if c_pts < bet_val:
                return False, f"🪙 แต้มของคุณไม่พอเดิมพันครับ (มี `{c_pts}` แต้ม, ต้องการ `{bet_val}` — ลองใส่ `bet:0` ดวลขำ ๆ หรือเล่น `/trivia` สะสมแต้มก่อนนะ!)", None, None
            if o_pts < bet_val:
                return False, f"🪙 แต้มของ <@{o_uid}> ไม่พอเดิมพันครับ (มี `{o_pts}` แต้ม, ต้องการ `{bet_val}` — ลองลด `bet` หรือใส่ `bet:0` ดวลฟรีได้ครับ!)", None, None

        did = uuid.uuid4().hex[:8]
        d = {
            "id": did,
            "channel_id": channel_id,
            "challenger_id": c_uid,
            "challenger_name": self._display_name(c_uid, challenger_name),
            "opponent_id": o_uid,
            "opponent_name": self._display_name(o_uid, opponent_name),
            "bet": bet_val,
            "phase": "pending",
            "picks": {},
            "winner_id": None,
            "is_draw": False,
            "battle_log": "",
            "created_at": time.time(),
        }
        with self._lock:
            self._duels[did] = d
            self._prune(self._duels)
            embed, comps = self._render_duel(d)
        return True, "", embed, comps

    def _render_duel(self, d: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        did = d["id"]
        c_uid, o_uid = d["challenger_id"], d["opponent_id"]
        bet = int(d["bet"])
        stake_txt = f"🪙 เดิมพัน **`{bet}` แต้ม**" if bet > 0 else "✨ **ดวลกระชับมิตร (0 แต้ม)**"
        phase = d["phase"]

        if phase == "pending":
            embed = {
                "title": "🪄 Hogwarts Spell Duel — คำท้าดวล 15 คาถา!",
                "description": (
                    f"<@{c_uid}> ท้าดวลคาถาตัวต่อตัวกับ <@{o_uid}>!\n"
                    f"{stake_txt}\n\n"
                    "📜 **กติกา 3 สายสี (รวม 15 คาถาฮอกวอตส์):**\n"
                    "• 🔵 **สายความเร็ว/ปลดอาวุธ** (5 คาถา) ชนะ 🔴 **สายโจมตี/คำสาป**\n"
                    "• 🔴 **สายโจมตี/คำสาป** (5 คาถา) เจาะทะลุ 🟢 **สายป้องกัน/สะท้อน**\n"
                    "• 🟢 **สายป้องกัน/สะท้อน** (5 คาถา) สะท้อน 🔵 **สายความเร็ว/ปลดอาวุธ**\n"
                    "• *ถ้าออกสีเดียวกัน ระบบจะตัดสินแพ้ทางกันภายในสายนั้น!*"
                ),
                "color": COLOR_DUEL,
                "footer": {"text": f"รอคุณ {d['opponent_name']} กดรับคำท้า..."},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "⚔️ รับคำท้า!", "custom_id": f"jarvis:duel:{did}:accept"},
                    {"type": 2, "style": 4, "label": "🏃 ปฏิเสธ", "custom_id": f"jarvis:duel:{did}:decline"},
                    {"type": 2, "style": 2, "label": "📖 คู่มือ 15 คาถา", "custom_id": f"jarvis:duel:{did}:guide"},
                ],
            }]
            return embed, comps

        if phase == "casting":
            picks = d["picks"]
            c_state = "✅ ล็อกคาถาแล้ว!" if c_uid in picks else "⏳ กำลังเลือกคาถา..."
            o_state = "✅ ล็อกคาถาแล้ว!" if o_uid in picks else "⏳ กำลังเลือกคาถา..."
            embed = {
                "title": "⚔️ Hogwarts Spell Duel — เลือกร่าย 1 ใน 15 คาถาลับ!",
                "description": (
                    f"{stake_txt}\n\n"
                    f"• <@{c_uid}>: {c_state}\n"
                    f"• <@{o_uid}>: {o_state}\n\n"
                    "🔵 **แถว 1 (ความเร็ว)** ชนะ 🔴 **แถว 3 (โจมตี)** ชนะ 🟢 **แถว 2 (ป้องกัน)** ชนะ 🔵 **แถว 1**\n"
                    "*กดเลือกคาถาลับด้านล่าง (อีกฝ่ายจะไม่เห็นจนกว่าจะกดครบทั้งคู่!)*"
                ),
                "color": COLOR_KAHOOT,
                "footer": {"text": "ทุกคาถาสมดุล 7 ชนะ / 7 แพ้ • กด 🎲 สุ่มคาถา หรือ 📖 ดูคู่มือได้"},
            }
            rows: List[Dict[str, Any]] = []
            for school_key in ("speed", "shield", "heavy"):
                st = DUEL_SCHOOL_META[school_key]["style"]
                s_btns = [
                    {"type": 2, "style": st, "label": sp["short"], "custom_id": f"jarvis:duel:{did}:cast:{sp['key']}"}
                    for sp in DUEL_SPELL_LIST
                    if sp["school"] == school_key
                ]
                rows.append({"type": 1, "components": s_btns})
            rows.append({
                "type": 1,
                "components": [
                    {"type": 2, "style": 2, "label": "🎲 สุ่มคาถาให้เลย!", "custom_id": f"jarvis:duel:{did}:cast:random"},
                    {"type": 2, "style": 2, "label": "📖 คู่มือ 15 คาถา", "custom_id": f"jarvis:duel:{did}:guide"},
                ],
            })
            return embed, rows

        # finished
        embed = {
            "title": "🏆 Hogwarts Spell Duel — ผลการดวล!",
            "description": d.get("battle_log", ""),
            "color": COLOR_WIN if not d.get("is_draw") else COLOR_SPY,
            "footer": {"text": "กด 🔁 ดวลแก้มือ เพื่อเปิดศึกใหม่ทันที!"},
        }
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 1, "label": "🔁 ดวลแก้มืออีกรอบ", "custom_id": f"jarvis:duel:{did}:rematch"},
                {"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"},
            ],
        }]
        return embed, comps

    def handle_duel_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str, src_mid: str = "", cid: str = "") -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        did, action = parts[2], parts[3]
        arg = parts[4] if len(parts) >= 5 else ""

        with self._lock:
            d = self._duels.get(did)
            if not d:
                self._bot.respond_interaction(int_id, int_token, content="⏳ การ์ดดวลคาถานี้หมดอายุแล้วครับ พิมพ์ `/duel @เพื่อน` ใหม่ได้เลย!", ephemeral=True)
                return

            c_uid, o_uid = d["challenger_id"], d["opponent_id"]

            if action == "accept":
                if d["phase"] != "pending":
                    return
                if uid != o_uid:
                    self._bot.respond_interaction(int_id, int_token, content=f"🛡️ รอให้ <@{o_uid}> เป็นคนกดรับคำท้าครับ!", ephemeral=True)
                    return
                d["phase"] = "casting"
                d["picks"] = {}
                embed, comps = self._render_duel(d)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "decline":
                if d["phase"] != "pending":
                    return
                if uid not in (c_uid, o_uid):
                    self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะคู่ดวลที่ยกเลิกได้ครับ", ephemeral=True)
                    return
                self._duels.pop(did, None)
                self._bot.respond_interaction(
                    int_id,
                    int_token,
                    response_type=7,
                    content=f"🏃 <@{uid}> ขอถอนตัวจากการดวลคาถาครั้งนี้แล้วครับ!",
                    embed=None,
                    components=[],
                )
                return

            if action == "guide":
                guide_lines = [
                    "📖 **คู่มือ 15 คาถาฮอกวอตส์ (ทุกคาถาสมดุล 7 ชนะ / 7 แพ้):**",
                    "• 🔵 **ความเร็ว/ปลดอาวุธ** ชนะ 🔴 **โจมตี/คำสาป** ทุกคาถา",
                    "• 🔴 **โจมตี/คำสาป** เจาะทะลุ 🟢 **ป้องกัน/สะท้อน** ทุกคาถา",
                    "• 🟢 **ป้องกัน/สะท้อน** สะท้อน 🔵 **ความเร็ว/ปลดอาวุธ** ทุกคาถา",
                    "",
                    "**ถ้าออกสายเดียวกัน (คาถาหน้าชนะ 2 คาถาถัดไปแบบวนรอบ):**",
                    "• 🔵 `⚡Expelliarmus > ❄️Petrificus > 🌀Confundo > 🪶Leviosa > 🤫Silencio` (วนกลับ)",
                    "• 🟢 `🛡️Protego > 🦌Patronum > 🌊Aguamenti > ✨Finite > 👻พรางตัว` (วนกลับ)",
                    "• 🔴 `💥Stupefy > 🔥Incendio > 💣Bombarda > ⚔️Sectumsempra > ☠️Avada Kedavra` (วนกลับ)",
                ]
                self._bot.respond_interaction(int_id, int_token, content="\n".join(guide_lines), ephemeral=True)
                return

            if action == "cast" and (arg in DUEL_SPELLS or arg == "random"):
                if d["phase"] != "casting":
                    self._bot.respond_interaction(int_id, int_token, content="⏳ การดวลจบไปแล้วครับ", ephemeral=True)
                    return
                if uid not in (c_uid, o_uid):
                    self._bot.respond_interaction(int_id, int_token, content="👀 คู่นี้เขาตึงกันอยู่ 2 คนครับ รอดูผลได้เลย!", ephemeral=True)
                    return
                if uid in d["picks"]:
                    self._bot.respond_interaction(int_id, int_token, content=f"🔒 คุณล็อกคาถา **{DUEL_SPELLS[d['picks'][uid]]['name']}** ไปแล้วครับ รออีกฝ่ายร่าย!", ephemeral=True)
                    return

                chosen_key = _RNG.choice(list(DUEL_SPELLS.keys())) if arg == "random" else arg
                d["picks"][uid] = chosen_key
                if len(d["picks"]) < 2:
                    embed, comps = self._render_duel(d)
                    rnd_note = " *(สุ่มได้)*" if arg == "random" else ""
                    self._bot.respond_interaction(
                        int_id,
                        int_token,
                        content=f"🪄 ล็อกคาถาลับ **{DUEL_SPELLS[chosen_key]['name']}**{rnd_note} เรียบร้อย! รออีกฝ่ายร่ายคาถา...",
                        ephemeral=True,
                    )
                    if cid and src_mid:
                        self._bot._rest("PATCH", f"/channels/{cid}/messages/{src_mid}", payload={"embeds": [embed], "components": comps})
                    return

                # Both players have cast! Resolve clash via 15-spell balanced resolver!
                c_spell_k = d["picks"][c_uid]
                o_spell_k = d["picks"][o_uid]
                c_spell = DUEL_SPELLS[c_spell_k]
                o_spell = DUEL_SPELLS[o_spell_k]
                bet = int(d["bet"])
                d["phase"] = "finished"

                outcome, lore_flavor = resolve_duel_clash(c_spell_k, o_spell_k)
                if outcome == 0:
                    d["is_draw"] = True
                    d["winner_id"] = None
                    d["battle_log"] = (
                        f"• <@{c_uid}> ร่าย **{c_spell['name']}**\n"
                        f"• <@{o_uid}> ร่าย **{o_spell['name']}**\n\n"
                        f"⚡ **{lore_flavor}** ไม่มีใครเสียแต้ม กดดวลแก้มือได้เลย!"
                    )
                else:
                    if outcome > 0:
                        w_uid, w_name, l_uid, l_name = c_uid, d["challenger_name"], o_uid, d["opponent_name"]
                    else:
                        w_uid, w_name, l_uid, l_name = o_uid, d["opponent_name"], c_uid, d["challenger_name"]
                    d["is_draw"] = False
                    d["winner_id"] = w_uid
                    pts_note = ""
                    if bet > 0:
                        w_pts = self._award_points(w_uid, w_name, bet, count_correct=True)
                        l_pts = self._award_points(l_uid, l_name, -bet, count_correct=False)
                        pts_note = f"\n🪙 <@{w_uid}> รับ **+{bet} แต้ม** (รวม `{w_pts}`) • <@{l_uid}> เสีย `-{bet}` แต้ม (เหลือ `{l_pts}`)"
                    d["battle_log"] = (
                        f"• <@{c_uid}> ร่าย **{c_spell['name']}**\n"
                        f"• <@{o_uid}> ร่าย **{o_spell['name']}**\n\n"
                        f"✨ **<@{w_uid}> ชนะการดวล!** {lore_flavor}{pts_note}"
                    )

                embed, comps = self._render_duel(d)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "rematch":
                if uid not in (c_uid, o_uid):
                    self._bot.respond_interaction(int_id, int_token, content="👀 เฉพาะคู่ดวลที่กดแก้มือได้ครับ", ephemeral=True)
                    return
                bet = int(d["bet"])
                if bet > 0 and (self._get_points(c_uid) < bet or self._get_points(o_uid) < bet):
                    bet = 0
                d["bet"] = bet
                d["phase"] = "casting"
                d["picks"] = {}
                d["winner_id"] = None
                d["is_draw"] = False
                d["battle_log"] = ""
                embed, comps = self._render_duel(d)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

    # ==================== 5. GUESS THE SONG (/guesssong) ====================

    def _get_cached_quiz_track(self, title: str) -> Optional[Any]:
        with self._lock:
            tr = self._quiz_track_cache.get(title)
            if tr is not None and getattr(tr, "is_stream_fresh", False):
                return tr
        return None

    def _is_live_yt_extractor(self, music_mgr: Any) -> bool:
        try:
            ext = getattr(music_mgr, "_extract", None)
            return getattr(ext, "__name__", "") == "extract_tracks_ytdlp"
        except Exception:
            return False

    def _refill_ai_songs_sync(
        self,
        scope_key: str,
        concept_label: str,
        count: int = 8,
        gkey: str = "mix",
        clean_concept: str = "",
        use_yt_discovery: bool = False,
    ) -> List[Dict[str, Any]]:
        with self._lock:
            recent = list(self._recent_songs.get(scope_key, []))
            queued = [str(x.get("title") or "") for x in self._ai_song_queues.get(scope_key, [])]
        batch: List[Dict[str, Any]] = []
        if use_yt_discovery:
            batch = discover_youtube_songs_for_concept(
                concept_label,
                gkey=gkey,
                recent_titles=recent + queued,
                clean_concept=clean_concept,
            )
        if not batch:
            llm_fn = getattr(self._bot, "_llm_fn", None)
            if callable(llm_fn):
                batch = generate_ai_song_quiz_batch(llm_fn, concept_label, recent_titles=recent + queued, count=count)
        if not batch:
            return []
        with self._lock:
            q = self._ai_song_queues.setdefault(scope_key, [])
            existing = {str(x.get("title") or "").lower() for x in q} | {r.lower() for r in recent}
            added = [s for s in batch if str(s.get("title") or "").lower() not in existing]
            q.extend(added)
            if len(q) > 24:
                del q[:-24]
            return added

    def _trigger_ai_song_refill_async(
        self,
        scope_key: str,
        concept_label: str,
        gkey: str = "mix",
        clean_concept: str = "",
        use_yt_discovery: bool = False,
    ) -> None:
        llm_fn = getattr(self._bot, "_llm_fn", None)
        if not use_yt_discovery and not callable(llm_fn):
            return
        with self._lock:
            if scope_key in self._ai_song_refill_busy:
                return
            self._ai_song_refill_busy.add(scope_key)

        def _bg() -> None:
            try:
                added = self._refill_ai_songs_sync(
                    scope_key,
                    concept_label,
                    count=8,
                    gkey=gkey,
                    clean_concept=clean_concept,
                    use_yt_discovery=use_yt_discovery,
                )
                if added:
                    with self._lock:
                        excl = list(self._recent_songs.get(scope_key, []))
                    self.prewarm_quiz_tracks(genre=gkey, count=2, exclude_titles=excl, scope_key=scope_key)
            finally:
                with self._lock:
                    self._ai_song_refill_busy.discard(scope_key)

        threading.Thread(target=_bg, daemon=True, name="jarvis_gsong_ai_refill").start()

    def prewarm_quiz_tracks(
        self,
        genre: str = "mix",
        count: int = 2,
        exclude_titles: Optional[List[str]] = None,
        scope_key: str = "",
    ) -> None:
        """Background-fetches yt-dlp stream URLs for upcoming /guesssong rounds so 'Next Song' plays instantly (0s extract)."""
        voice_mgr = getattr(self._bot, "_voice_mgr", None)
        music_mgr = getattr(voice_mgr, "music", None) if voice_mgr is not None else None
        if music_mgr is None:
            return
        excl = set(exclude_titles or [])
        gkey = genre if genre in SONG_GENRE_NAMES else "mix"
        pool: List[Dict[str, Any]] = []
        if scope_key:
            with self._lock:
                pool.extend([s for s in self._ai_song_queues.get(scope_key, []) if s["title"] not in excl])
        if gkey in ("mix", "thai", "anime", "inter"):
            bank_pool = [s for s in SONG_QUIZ_BANK if (gkey == "mix" or s["genre"] == gkey) and s["title"] not in excl]
            if not pool:
                pool = bank_pool or [s for s in SONG_QUIZ_BANK if s["title"] not in excl] or SONG_QUIZ_BANK
        candidates = [s for s in pool if self._get_cached_quiz_track(s["title"]) is None]
        if not candidates:
            return
        if not scope_key or not self._ai_song_queues.get(scope_key):
            _RNG.shuffle(candidates)
        picks = candidates[:max(1, min(int(count), 3))]

        def _worker() -> None:
            for s in picks:
                try:
                    tracks = music_mgr._extract(s["query"], requester_id="prewarm", requester_name="J.A.R.V.I.S.", max_playlist=1)
                    if tracks and tracks[0].stream_url:
                        tr0 = tracks[0]
                        wurl = str(getattr(tr0, "webpage_url", "") or "").lower()
                        if ("youtube.com" in wurl or "youtu.be" in wurl) and not _is_youtube_title_match(s["title"], tr0.title):
                            logger.warning(f"[GAMES-GSONG] Prewarm title mismatch rejected: '{s['title']}' != '{tr0.title}'")
                            continue
                        with self._lock:
                            self._quiz_track_cache[s["title"]] = tr0
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True, name="jarvis_gsong_prewarm").start()

    def start_guesssong_round(
        self,
        channel_id: str,
        guild_id: Optional[str],
        uid: str,
        uname: str,
        genre: str = "mix",
        concept: str = "",
    ) -> Tuple[bool, str, Optional[Dict[str, Any]], Optional[List[Dict[str, Any]]]]:
        voice_mgr = getattr(self._bot, "_voice_mgr", None)
        music_mgr = getattr(voice_mgr, "music", None) if voice_mgr is not None else None
        if voice_mgr is None or music_mgr is None:
            return False, "🎵 โมดูลเสียงและเพลงยังไม่พร้อมครับ", None, None

        # Join (or re-join) user's voice channel if bot isn't live-connected or is in another VC
        vc_obj = getattr(voice_mgr, "_vc", None)
        is_vc_live = (
            vc_obj is not None
            and (bool(vc_obj.is_connected()) if callable(getattr(vc_obj, "is_connected", None)) else True)
        )
        target_vc = ""
        if guild_id:
            with self._bot._lock:
                target_vc = str((self._bot._voice_states.get(str(guild_id)) or {}).get(str(uid)) or "")
        if not is_vc_live or (target_vc and getattr(voice_mgr, "active_channel_id", None) and target_vc != voice_mgr.active_channel_id):
            if not target_vc or not guild_id:
                return False, "🎧 กรุณาเข้าห้องเสียงก่อนแล้วค่อยพิมพ์ `/guesssong` นะครับ เดี๋ยวผมเข้าไปเปิดเพลงให้ทาย!", None, None
            ok_j, msg_j = voice_mgr.join_channel(str(guild_id), target_vc, text_channel_id=channel_id, play_chime=False)
            if not ok_j:
                return False, f"⚠️ {msg_j}", None, None

        clean_concept = re.sub(r"[\r\n`]", " ", (concept or "").strip())[:80]
        gkey = genre if genre in SONG_GENRE_NAMES else "mix"
        if clean_concept:
            concept_label = clean_concept
            scope_key = f"{guild_id or channel_id}:concept:{clean_concept.lower()}"
            requires_ai = True
        else:
            concept_label = SONG_GENRE_NAMES.get(gkey, "เพลงยอดนิยม")
            scope_key = f"{guild_id or channel_id}:{gkey}"
            requires_ai = gkey not in ("mix", "thai", "anime", "inter")

        bank_pool = (
            [s for s in SONG_QUIZ_BANK if gkey == "mix" or s["genre"] == gkey]
            if gkey in ("mix", "thai", "anime", "inter") and not clean_concept
            else []
        )

        is_live_yt = self._is_live_yt_extractor(music_mgr)

        # Build prioritized candidate list:
        # 1) Fresh queue for this concept/genre (prefer pre-warmed first)
        # 2) Pre-warmed bank track (0.00s startup, then discovers fresh YouTube/AI songs in background)
        # 3) On-demand YouTube-grounded discovery (live) or AI generation (mocked/fallback)
        # 4) Concept-pure fallback bank / main bank fallback
        def _pop_next_candidates() -> List[Dict[str, Any]]:
            with self._lock:
                recent = self._recent_songs.setdefault(scope_key, [])
                ai_q = self._ai_song_queues.setdefault(scope_key, [])
                # Drop any queued items already played recently
                ai_q[:] = [s for s in ai_q if s["title"] not in recent]
                if ai_q:
                    warm_ai = [s for s in ai_q if self._get_cached_quiz_track(s["title"]) is not None]
                    ordered = warm_ai + [s for s in ai_q if s not in warm_ai]
                    return ordered

                if not requires_ai and bank_pool:
                    fresh_bank = [s for s in bank_pool if s["title"] not in recent]
                    warm_bank = [s for s in fresh_bank if self._get_cached_quiz_track(s["title"]) is not None]
                    if warm_bank:
                        _RNG.shuffle(warm_bank)
                        return warm_bank

            # Need fresh song discovery/generation now!
            ai_added = self._refill_ai_songs_sync(
                scope_key,
                concept_label,
                count=8,
                gkey=gkey,
                clean_concept=clean_concept,
                use_yt_discovery=is_live_yt,
            )
            if ai_added:
                return list(ai_added)

            # Fallback if AI was unavailable / empty
            with self._lock:
                recent = self._recent_songs.setdefault(scope_key, [])
                if clean_concept:
                    tokens = [tok.lower() for tok in re.split(r"[\s,/|]+", clean_concept) if len(tok) >= 2]
                    all_bank = list(SONG_QUIZ_BANK)
                    for lst in CONCEPT_FALLBACK_BANK.values():
                        all_bank.extend(lst)
                    matched = [
                        s for s in all_bank
                        if any(tok in s["title"].lower() or tok in s["artist"].lower() for tok in tokens)
                        and s["title"] not in recent
                    ]
                    if matched:
                        _RNG.shuffle(matched)
                        return matched
                    return []
                if requires_ai:
                    concept_bank = list(CONCEPT_FALLBACK_BANK.get(gkey) or [])
                    if not concept_bank:
                        return []
                    fresh_cb = [s for s in concept_bank if s["title"] not in recent]
                    if not fresh_cb:
                        keep_n = max(1, len(concept_bank) - max(2, len(concept_bank) // 2))
                        del recent[:-keep_n]
                        fresh_cb = [s for s in concept_bank if s["title"] not in recent] or concept_bank
                    _RNG.shuffle(fresh_cb)
                    return list(fresh_cb)
                fallback_pool = bank_pool or SONG_QUIZ_BANK
                fresh = [s for s in fallback_pool if s["title"] not in recent]
                if not fresh:
                    keep_n = max(1, len(fallback_pool) - max(3, len(fallback_pool) // 2))
                    del recent[:-keep_n]
                    fresh = [s for s in fallback_pool if s["title"] not in recent] or list(fallback_pool)
                _RNG.shuffle(fresh)
                return list(fresh)

        candidates = _pop_next_candidates()
        if not candidates:
            return (
                False,
                f"⚠️ ตอนนี้สุ่มเพลงตามคอนเซปต์ **{concept_label}** ยังไม่สำเร็จครับ ลองกดใหม่อีกทีหรือเปลี่ยนคอนเซปต์ดูนะครับ!",
                None,
                None,
            )

        target: Optional[Dict[str, Any]] = None
        track: Optional[Any] = None
        last_err = ""
        tried_ai_refresh = False

        # Try up to 4 candidates so a single failed YouTube extract or 1-hour compilation never breaks the round
        attempt_idx = 0
        while attempt_idx < 4:
            if not candidates and not tried_ai_refresh:
                tried_ai_refresh = True
                candidates = self._refill_ai_songs_sync(
                    scope_key,
                    concept_label,
                    count=8,
                    gkey=gkey,
                    clean_concept=clean_concept,
                    use_yt_discovery=is_live_yt,
                )
            if not candidates:
                break
            cand = candidates.pop(0)
            attempt_idx += 1
            with self._lock:
                ai_q = self._ai_song_queues.get(scope_key, [])
                if cand in ai_q:
                    ai_q.remove(cand)

            tr = self._get_cached_quiz_track(cand["title"])
            if tr is None:
                try:
                    tracks = music_mgr._extract(cand["query"], requester_id=str(uid), requester_name=uname, max_playlist=1)
                except Exception as exc:
                    last_err = str(exc)
                    continue
                if not tracks or not getattr(tracks[0], "stream_url", None):
                    continue
                tr = tracks[0]
                dur = float(getattr(tr, "duration", 0) or 0)
                if dur > 900 or (0 < dur < 15):
                    continue
                wurl = str(getattr(tr, "webpage_url", "") or "").lower()
                if ("youtube.com" in wurl or "youtu.be" in wurl) and not _is_youtube_title_match(cand["title"], tr.title):
                    logger.warning(f"[GAMES-GSONG] Rejected mismatched YouTube video: expected '{cand['title']}', got '{tr.title}'")
                    continue
                with self._lock:
                    self._quiz_track_cache[cand["title"]] = tr

            target = cand
            track = tr
            break

        if target is None or track is None:
            detail = f": {last_err}" if last_err else ""
            return False, f"⚠️ หาสตรีมเสียงเพลงตามคอนเซปต์ **{concept_label}** ไม่พบในรอบนี้{detail} ลองกดใหม่ดูนะครับ!", None, None

        with self._lock:
            recent = self._recent_songs.setdefault(scope_key, [])
            if target["title"] in recent:
                recent.remove(target["title"])
            recent.append(target["title"])
            if len(recent) > 60:
                del recent[:-60]

        seek_sec = (
            min(90.0, max(32.0, float(track.duration) * 0.35))
            if (track.duration or 0) > 65
            else (min(20.0, float(track.duration) * 0.25) if (track.duration or 0) > 30 else 0.0)
        )
        try:
            music_mgr.play_quiz_clip(track, seek_sec=seek_sec, duration_sec=16.0)
        except Exception as exc:
            return False, f"⚠️ เล่นคลิปเสียงทายเพลงไม่สำเร็จ: {exc}", None, None

        # Pre-warm upcoming tracks AND top up AI queue in background if running low!
        with self._lock:
            excl_list = list(self._recent_songs.get(scope_key, []))
            q_len = len(self._ai_song_queues.get(scope_key, []))
        if q_len <= 3:
            self._trigger_ai_song_refill_async(
                scope_key,
                concept_label,
                gkey=gkey,
                clean_concept=clean_concept,
                use_yt_discovery=is_live_yt,
            )
        self.prewarm_quiz_tracks(genre=gkey, count=2, exclude_titles=excl_list, scope_key=scope_key)

        # Pick 3 plausible wrong choices (preferring AI same-concept distractors, then AI batch, then bank)
        t_low = target["title"].strip().lower()
        distractors: List[Dict[str, Any]] = []
        used_titles = {t_low}
        for d in (target.get("distractors") or []):
            dt = str(d.get("title") or "").strip()
            if dt and dt.lower() not in used_titles:
                used_titles.add(dt.lower())
                distractors.append(d)
            if len(distractors) >= 3:
                break
        if len(distractors) < 3:
            with self._lock:
                extra_ai = list(self._ai_song_queues.get(scope_key, []))
            _RNG.shuffle(extra_ai)
            for s_extra in extra_ai:
                et = str(s_extra.get("title") or "").strip()
                if et and et.lower() not in used_titles:
                    used_titles.add(et.lower())
                    distractors.append(s_extra)
                if len(distractors) >= 3:
                    break
        if len(distractors) < 3:
            if gkey in CONCEPT_FALLBACK_BANK and not clean_concept:
                cb_pool = [s for s in CONCEPT_FALLBACK_BANK[gkey] if s["title"].lower() not in used_titles]
                _RNG.shuffle(cb_pool)
                for scb in cb_pool:
                    used_titles.add(scb["title"].lower())
                    distractors.append(scb)
                    if len(distractors) >= 3:
                        break
        if len(distractors) < 3 and not clean_concept and not requires_ai:
            same_genre = [s for s in SONG_QUIZ_BANK if s["title"].lower() not in used_titles and (gkey == "mix" or s["genre"] == target.get("genre"))]
            other_pool = [s for s in SONG_QUIZ_BANK if s["title"].lower() not in used_titles and s not in same_genre]
            _RNG.shuffle(same_genre)
            _RNG.shuffle(other_pool)
            distractors.extend((same_genre + other_pool)[: 3 - len(distractors)])
        if len(distractors) < 3:
            # Keep distractors cleanly within-concept (never leak unrelated Thai pop into custom concept or OST)
            for fallback_d in [{"title": f"เพลงลับ {concept_label} #{k}", "artist": target.get("artist") or "OST"} for k in range(1, 5)]:
                if fallback_d["title"].lower() not in used_titles:
                    used_titles.add(fallback_d["title"].lower())
                    distractors.append(fallback_d)
                if len(distractors) >= 3:
                    break

        options = [target] + distractors[:3]
        _RNG.shuffle(options)
        ans_idx = next(i for i, o in enumerate(options) if o["title"] == target["title"])

        qid = uuid.uuid4().hex[:8]
        s = {
            "id": qid,
            "channel_id": channel_id,
            "guild_id": str(guild_id or ""),
            "genre": gkey,
            "concept": clean_concept,
            "concept_label": concept_label,
            "is_ai_song": bool(target.get("ai_generated")),
            "target": target,
            "track": track,
            "seek_sec": seek_sec,
            "options": options,
            "answer": ans_idx,
            "solved": False,
            "gave_up": False,
            "next_used": False,
            "winner_id": None,
            "attempted": set(),
            "created_at": time.time(),
        }
        with self._lock:
            self._song_quizzes[qid] = s
            self._prune(self._song_quizzes)
            embed, comps = self._render_guesssong(s)
        return True, "", embed, comps

    def _render_guesssong(self, s: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        concept_txt = s.get("concept") or ""
        base_lbl = f"✨ คอนเซปต์: {concept_txt}" if concept_txt else SONG_GENRE_NAMES.get(s["genre"], "🎵 Music Quiz")
        target = s["target"]
        track = s["track"]
        if target.get("yt_discovered"):
            ai_tag = " • 🌐 สุ่มเพลงจริงสด"
        elif s.get("is_ai_song"):
            ai_tag = " • 🤖 AI สุ่มเพลงสด"
        else:
            ai_tag = ""
        genre_lbl = f"{base_lbl}{ai_tag}"
        lines = []
        for i, opt in enumerate(s["options"]):
            tag = "  ✅ **(คำตอบที่ถูก!)**" if s["solved"] and i == s["answer"] else ""
            lines.append(f"**{CHOICE_LABELS[i]}.** {opt['title']} — *{opt['artist']}*{tag}")

        if s["solved"]:
            if s.get("winner_id"):
                pts = self._get_points(s["winner_id"])
                status_txt = f"\n\n🎉 **หูทองคำ!** คุณ <@{s['winner_id']}> ทายถูกคนแรก รับ **+15 แต้ม** (สะสม `{pts}` แต้ม)"
            else:
                status_txt = "\n\n💡 **เปิดเฉลยเพลงนี้!** (ไม่มีใครได้แต้มในข้อนี้)"
            embed: Dict[str, Any] = {
                "title": f"🎵 เฉลย: {target['title']} — {target['artist']}",
                "description": "\n".join(lines) + status_txt + f"\n🔗 [ฟังเต็มเพลงบน YouTube]({track.webpage_url})",
                "color": COLOR_WIN,
                "footer": {"text": f"{genre_lbl} • กด 🎵 เพลงถัดไป เพื่อทายต่อได้เลย!"},
            }
            if track.thumbnail:
                embed["thumbnail"] = {"url": track.thumbnail}
            next_used = bool(s.get("next_used"))
            next_btn: Dict[str, Any] = {
                "type": 2,
                "style": 2 if next_used else 3,
                "label": "✅ เปิดเพลงถัดไปแล้ว" if next_used else "🎵 เพลงถัดไป",
                "custom_id": f"jarvis:gsong:{s['id']}:next",
            }
            if next_used:
                next_btn["disabled"] = True
            return embed, [{"type": 1, "components": [
                next_btn,
                {"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"},
            ]}]

        desc = (
            "🔊 **ฟังเสียงในห้องเสียง 16 วินาที แล้วรีบกดเลือกชื่อเพลงให้ถูกคนแรก!**\n\n"
            + "\n".join(lines)
        )
        row1 = [{"type": 2, "style": 1, "label": CHOICE_LABELS[i], "custom_id": f"jarvis:gsong:{s['id']}:ans:{i}"} for i in range(4)]
        row1.append({"type": 2, "style": 2, "label": "🏆 อันดับ", "custom_id": "jarvis:leaderboard"})
        row2 = [
            {"type": 2, "style": 2, "label": "🔊 ฟังอีกรอบ", "custom_id": f"jarvis:gsong:{s['id']}:replay"},
            {"type": 2, "style": 4, "label": "💡 ยอมแพ้ / เฉลยเพลงนี้", "custom_id": f"jarvis:gsong:{s['id']}:giveup"},
        ]
        return {
            "title": "🎧 J.A.R.V.I.S. Guess the Song!",
            "description": desc,
            "color": COLOR_QUIZ_MUSIC,
            "footer": {"text": f"{genre_lbl} • ทายถูกคนแรกรับ +15 แต้ม (กดได้คนละ 1 ครั้ง/เพลง)"},
        }, [{"type": 1, "components": row1}, {"type": 1, "components": row2}]

    def handle_guesssong_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str, cid: str = "", src_mid: str = "") -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        qid, action = parts[2], parts[3]
        arg = parts[4] if len(parts) >= 5 else ""
        disp = self._display_name(uid, uname)
        voice_mgr = getattr(self._bot, "_voice_mgr", None)
        music_mgr = getattr(voice_mgr, "music", None) if voice_mgr is not None else None

        if action == "next":
            with self._lock:
                prev = self._song_quizzes.get(qid)
                if not prev:
                    self._bot.respond_interaction(int_id, int_token, content="⏳ เพลงนี้หมดอายุแล้วครับ พิมพ์ `/guesssong` ใหม่ได้เลย!", ephemeral=True)
                    return
                if prev.get("next_used"):
                    self._bot.respond_interaction(int_id, int_token, content="⏳ กดเปิดเพลงถัดไปแล้วครับ เลื่อนลงไปทายข้อล่าสุดด้านล่างได้เลย!", ephemeral=True)
                    return
                prev["next_used"] = True
                prev_embed, prev_comps = self._render_guesssong(prev)
                genre = prev.get("genre", "mix")
                concept = prev.get("concept", "")
                gid = prev.get("guild_id") or None
                use_cid = cid or prev.get("channel_id") or ""
            self._bot.respond_interaction(int_id, int_token, response_type=5)
            if use_cid and src_mid:
                self._bot._rest("PATCH", f"/channels/{use_cid}/messages/{src_mid}", payload={"embeds": [prev_embed], "components": prev_comps})
            ok_g, err_g, emb_g, comp_g = self.start_guesssong_round(use_cid, gid, uid, disp, genre=genre, concept=concept)
            if not ok_g:
                self._bot.edit_interaction_response(int_token, content=err_g)
            else:
                self._bot.edit_interaction_response(int_token, embed=emb_g, components=comp_g)
            return

        with self._lock:
            s = self._song_quizzes.get(qid)
            if not s:
                self._bot.respond_interaction(int_id, int_token, content="⏳ ข้อนี้หมดอายุแล้วครับ พิมพ์ `/guesssong` ใหม่ได้เลย!", ephemeral=True)
                return

            if action == "replay":
                if s["solved"]:
                    self._bot.respond_interaction(int_id, int_token, content="⚡ เพลงนี้เฉลยไปแล้วครับ กด **🎵 เพลงถัดไป** ได้เลย!", ephemeral=True)
                    return
                if music_mgr is None or getattr(voice_mgr, "_vc", None) is None:
                    self._bot.respond_interaction(int_id, int_token, content="🔇 บอทยังไม่ได้อยู่ในห้องเสียงครับ", ephemeral=True)
                    return
                self._bot.respond_interaction(int_id, int_token, content="🔊 กำลังเปิดท่อนเดิมให้ฟังซ้ำอีกรอบครับ!", ephemeral=True)
                try:
                    music_mgr.play_quiz_clip(s["track"], seek_sec=float(s["seek_sec"]), duration_sec=16.0)
                except Exception:
                    pass
                return

            if action == "giveup":
                if s["solved"]:
                    self._bot.respond_interaction(int_id, int_token, content="⚡ เพลงนี้เฉลยไปแล้วครับ", ephemeral=True)
                    return
                s["solved"] = True
                s["gave_up"] = True
                s["winner_id"] = None
                if music_mgr is not None:
                    music_mgr.stop_quiz_clip()
                embed, comps = self._render_guesssong(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "ans" and arg.isdigit():
                idx = int(arg)
                if s["solved"]:
                    self._bot.respond_interaction(int_id, int_token, content="⚡ เพลงนี้มีคนตอบถูกแล้วครับ กด **🎵 เพลงถัดไป** ได้เลย!", ephemeral=True)
                    return
                if uid in s["attempted"]:
                    self._bot.respond_interaction(int_id, int_token, content="⏳ คุณทายเพลงนี้ไปแล้วครับ", ephemeral=True)
                    return
                s["attempted"].add(uid)
                if idx == s["answer"]:
                    s["solved"] = True
                    s["winner_id"] = uid
                    self._award_points(uid, disp, 15, count_correct=True)
                    if music_mgr is not None:
                        music_mgr.stop_quiz_clip()
                    embed, comps = self._render_guesssong(s)
                    self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                    return
                self._bot.respond_interaction(int_id, int_token, content=f"❌ ตัวเลือก **{CHOICE_LABELS[idx]}** ยังไม่ใช่ครับคุณ {disp} — ให้เพื่อนทายต่อได้เลย!", ephemeral=True)
                return

    # ==================== 6. AKINATOR 20-QUESTIONS (/akinator) ====================

    def _akinator_llm_step(self, s: Dict[str, Any], force_guess: bool = False) -> Dict[str, Any]:
        cat_desc = {
            "all": "บุคคล ตัวละคร เกม อนิเมะ หนัง หรือสิ่งใดก็ได้ในโลก",
            "anime": "ตัวละครอนิเมะ มังงะ หรือเกมยอดนิยม",
            "marvel_hp": "ตัวละครใน Harry Potter, Marvel หรือ Death Note",
            "real": "บุคคลมีชื่อเสียง ดารา นักร้อง สตรีมเมอร์ หรือคนดังจริง",
        }.get(s["category"], "ตัวละครหรือบุคคลใดก็ได้")

        hist_lines = [f"{i + 1}. ถาม: {h['q']} -> คำตอบผู้เล่น: {h['a']}" for i, h in enumerate(s["history"])]
        hist_text = "\n".join(hist_lines) if hist_lines else "(เพิ่งเริ่มเกม ยังไม่ได้ถาม)"
        rej_text = ", ".join(s["rejected_guesses"]) if s["rejected_guesses"] else "ไม่มี"
        q_count = len(s["history"])
        mode_rule = (
            "ตอนนี้ครบเกณฑ์ต้องทายแล้ว ให้ส่ง action='guess' พร้อมชื่อที่มั่นใจที่สุด!"
            if (force_guess or q_count >= 18)
            else "ถ้ายังไม่มั่นใจ >= 85% ให้ส่ง action='ask' พร้อมคำถามใช่/ไม่ใช่ที่คัดแยกขอบเขตได้แคบลงเร็วที่สุด 1 ข้อ (ห้ามถามซ้ำกับข้อที่ผ่านมา) — ถ้ามั่นใจ >= 85% แล้วให้ส่ง action='guess'"
        )
        prompt = (
            f"คุณคือ J.A.R.V.I.S. กำลังเล่นเกมทายใจ 20 คำถาม (Akinator) หมวด: {cat_desc}\n"
            f"ประวัติคำถาม-คำตอบ ({q_count}/20 ข้อ):\n{hist_text}\n"
            f"ชื่อที่เคยทายผิดแล้ว (ห้ามทายซ้ำเด็ดขาด): {rej_text}\n"
            f"คำสั่ง: {mode_rule}\n"
            "ตอบเป็น JSON อย่างเดียวเท่านั้น:\n"
            '{"action": "ask" หรือ "guess", "question": "คำถามสั้นๆ ภาษาไทย", "guess": "ชื่อตัวละคร/บุคคลที่ทาย", "reason": "เหตุผลสั้นๆ 1 ประโยค", "confidence": 0-100}'
        )
        msgs = [
            {"role": "system", "content": "You are a sharp Thai Akinator deduction engine. Return ONLY valid JSON."},
            {"role": "user", "content": prompt},
        ]
        try:
            try:
                raw = self._bot._llm_fn(msgs, timeout=14.0, max_rounds=1)
            except TypeError:
                raw = self._bot._llm_fn(msgs)
            m = re.search(r"\{[\s\S]*\}", raw or "")
            if m:
                obj = json.loads(m.group(0))
                if isinstance(obj, dict):
                    return obj
        except Exception as exc:
            logger.warning(f"[GAMES-AKINATOR] LLM step error: {exc}")
        return {"action": "ask", "question": "ตัวละครหรือคนนี้มาจากฝั่งเอเชีย (ญี่ปุ่น/ไทย/เกาหลี) ใช่ไหมครับ?", "guess": "", "reason": "", "confidence": 30}

    def start_akinator(self, channel_id: str, uid: str, uname: str, category: str = "all") -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        aid = uuid.uuid4().hex[:8]
        disp = self._display_name(uid, uname)
        cat = category if category in ("all", "anime", "marvel_hp", "real") else "all"
        s: Dict[str, Any] = {
            "id": aid,
            "channel_id": channel_id,
            "uid": str(uid),
            "uname": disp,
            "category": cat,
            "history": [],
            "rejected_guesses": [],
            "phase": "asking",
            "current_q": "",
            "guess_name": "",
            "guess_reason": "",
            "win_msg": "",
            "created_at": time.time(),
        }
        step = self._akinator_llm_step(s, force_guess=False)
        s["current_q"] = str(step.get("question") or "บุคคลหรือตัวละครที่คุณนึกไว้เป็นตัวละครสมมติ (ไม่ได้มีตัวตนจริง) ใช่ไหมครับ?").strip()
        with self._lock:
            self._akinators[aid] = s
            self._prune(self._akinators)
            return self._render_akinator(s)

    def _render_akinator(self, s: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        aid = s["id"]
        q_num = len(s["history"]) + 1
        phase = s["phase"]

        if phase == "asking":
            recent_log = "\n".join(f"`Q{i + 1}:` {h['q']} → **{h['a']}**" for i, h in enumerate(s["history"][-4:]))
            hist_block = f"\n\n**ข้อมูลล่าสุด:**\n{recent_log}" if recent_log else ""
            embed = {
                "title": f"🔮 J.A.R.V.I.S. Akinator — คำถามที่ {q_num}/20",
                "description": (
                    f"ผู้เล่น: <@{s['uid']}> *(นึกชื่อไว้ในใจให้มั่นแล้วกดตอบได้เลย!)*\n\n"
                    f"### ❓ {s['current_q']}"
                    + hist_block
                ),
                "color": COLOR_AKINATOR,
                "footer": {"text": "ถ้าผมทายผิดครบ 20 คำถาม คุณรับ +15 แต้ม Leaderboard!"},
            }
            row1 = {
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "✅ ใช่", "custom_id": f"jarvis:akin:{aid}:ans:yes"},
                    {"type": 2, "style": 4, "label": "❌ ไม่ใช่", "custom_id": f"jarvis:akin:{aid}:ans:no"},
                    {"type": 2, "style": 1, "label": "🔸 ค่อนข้างใช่", "custom_id": f"jarvis:akin:{aid}:ans:probably"},
                    {"type": 2, "style": 2, "label": "🔹 ไม่น่าใช่", "custom_id": f"jarvis:akin:{aid}:ans:unlikely"},
                ],
            }
            row2 = {
                "type": 1,
                "components": [
                    {"type": 2, "style": 2, "label": "🤔 ไม่แน่ใจ", "custom_id": f"jarvis:akin:{aid}:ans:unknown"},
                    {"type": 2, "style": 1, "label": "⚡ ทายเลยตอนนี้!", "custom_id": f"jarvis:akin:{aid}:guess_now"},
                    {"type": 2, "style": 4, "label": "🛑 เลิกเล่น", "custom_id": f"jarvis:akin:{aid}:quit"},
                ],
            }
            return embed, [row1, row2]

        if phase == "guessing":
            embed = {
                "title": "🔮 J.A.R.V.I.S. ขอฟันธงคำตอบ!",
                "description": (
                    f"จากเบาะแส `{len(s['history'])}` ข้อ ผมมั่นใจว่าคุณ <@{s['uid']}> กำลังนึกถึง...\n\n"
                    f"## 🎯 **{s['guess_name']}**\n"
                    + (f"💡 *{s['guess_reason']}*" if s.get("guess_reason") else "")
                ),
                "color": COLOR_KAHOOT,
                "footer": {"text": "ตอบตามจริงนะครับ — ผมอ่านใจถูกหรือเปล่า?"},
            }
            comps = [{
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": "🎯 ถูกเป๊ะ! อ่านใจออกได้ไง!", "custom_id": f"jarvis:akin:{aid}:win_jarvis"},
                    {"type": 2, "style": 4, "label": "😜 ผิด! ถามต่ออีกนิด", "custom_id": f"jarvis:akin:{aid}:wrong_guess"},
                ],
            }]
            return embed, comps

        # finished
        embed = {
            "title": "🔮 J.A.R.V.I.S. Akinator — ปิดจ๊อบ!",
            "description": s.get("win_msg", "จบเกมแล้วครับ!"),
            "color": COLOR_WIN,
            "footer": {"text": "พิมพ์ /akinator เพื่อลองทายใจรอบใหม่ได้เลยครับ!"},
        }
        return embed, [{"type": 1, "components": [{"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"}]}]

    def handle_akinator_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        aid, action = parts[2], parts[3]
        arg = parts[4] if len(parts) >= 5 else ""

        ans_labels = {
            "yes": "ใช่",
            "no": "ไม่ใช่",
            "probably": "ค่อนข้างใช่",
            "unlikely": "ไม่น่าใช่",
            "unknown": "ไม่แน่ใจ / ข้าม",
        }

        with self._lock:
            s = self._akinators.get(aid)
            if not s:
                self._bot.respond_interaction(int_id, int_token, content="⏳ เกมทายใจรอบนี้หมดอายุแล้วครับ พิมพ์ `/akinator` ใหม่ได้เลย!", ephemeral=True)
                return
            if uid != s["uid"] and not self._bot._is_owner(uid):
                self._bot.respond_interaction(int_id, int_token, content=f"🔮 รอบนี้เป็นตาของคุณ <@{s['uid']}> กดตอบครับ พิมพ์ `/akinator` เปิดรอบของคุณเองได้เลย!", ephemeral=True)
                return
            if s["phase"] == "finished":
                self._bot.respond_interaction(int_id, int_token, content="⚡ เกมรอบนี้จบไปแล้วครับ", ephemeral=True)
                return

            if action == "quit":
                s["phase"] = "finished"
                s["win_msg"] = f"🛑 คุณ <@{s['uid']}> จบเกมก่อนครบ 20 คำถามครับ"
                embed, comps = self._render_akinator(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "win_jarvis":
                s["phase"] = "finished"
                s["win_msg"] = (
                    f"😎 **เสร็จ J.A.R.V.I.S.!** ผมอ่านใจคุณ <@{s['uid']}> ทะลุปรุโปร่งใน `{len(s['history'])}` คำถาม!\n"
                    f"🎯 คำตอบ: **{s['guess_name']}**"
                )
                embed, comps = self._render_akinator(s)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "wrong_guess":
                if s.get("guess_name") and s["guess_name"] not in s["rejected_guesses"]:
                    s["rejected_guesses"].append(s["guess_name"])
                if len(s["history"]) >= 20:
                    s["phase"] = "finished"
                    pts = self._award_points(s["uid"], s["uname"], 15, count_correct=True)
                    s["win_msg"] = (
                        f"🏳️ **ยอมแพ้เลยครับ!** คุณ <@{s['uid']}> นึกตัวตึงที่ J.A.R.V.I.S. ทายไม่ออกครบ 20 คำถาม!\n"
                        f"🏆 คุณ <@{s['uid']}> รับรางวัลชนะบอท **+15 แต้ม** (สะสม `{pts}` แต้ม)"
                    )
                    embed, comps = self._render_akinator(s)
                    self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                    return

            elif action == "ans" and arg in ans_labels:
                if s["phase"] != "asking":
                    return
                s["history"].append({"q": s["current_q"], "a": ans_labels[arg]})

        # Outside lock while calling LLM -> defer update message cleanly (type=6)
        force_g = action == "guess_now" or len(s["history"]) >= 20
        self._bot.respond_interaction(int_id, int_token, response_type=6)
        step = self._akinator_llm_step(s, force_guess=force_g)

        with self._lock:
            act = str(step.get("action") or "ask").lower()
            guess_val = str(step.get("guess") or "").strip()
            if (act == "guess" or force_g) and guess_val and guess_val not in s["rejected_guesses"]:
                s["phase"] = "guessing"
                s["guess_name"] = guess_val[:100]
                s["guess_reason"] = str(step.get("reason") or "").strip()[:220]
            else:
                if len(s["history"]) >= 20:
                    s["phase"] = "finished"
                    pts = self._award_points(s["uid"], s["uname"], 15, count_correct=True)
                    s["win_msg"] = (
                        f"🏳️ **ครบ 20 คำถามแล้วครับ!** ยอมรับเลยว่าคุณ <@{s['uid']}> ปั่นสมอง J.A.R.V.I.S. สำเร็จ!\n"
                        f"🏆 รับรางวัล **+15 แต้ม** (สะสม `{pts}` แต้ม)"
                    )
                else:
                    s["phase"] = "asking"
                    s["current_q"] = str(step.get("question") or "ตัวละครนี้มีพลังพิเศษหรืออาวุธประจำตัวไหมครับ?").strip()[:220]
            embed, comps = self._render_akinator(s)
        self._bot.edit_interaction_response(int_token, embed=embed, components=comps)

    # ==================== 7. SMART REMINDERS (/remind & VOICE) ====================

    def export_reminders(self) -> List[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            return [dict(r) for r in self._reminders.values() if float(r.get("due_at", 0.0)) > now]

    def load_and_reschedule_reminders(self, items: List[Dict[str, Any]]) -> None:
        now = time.time()
        for raw in (items or []):
            if not isinstance(raw, dict):
                continue
            rid = str(raw.get("id") or "").strip()
            due_at = float(raw.get("due_at") or 0.0)
            if not rid or due_at <= now:
                continue
            delay = max(1.0, due_at - now)
            item = dict(raw)
            with self._lock:
                self._reminders[rid] = item
                old = self._reminder_timers.pop(rid, None)
                if old:
                    old.cancel()
                t = threading.Timer(delay, self._fire_reminder, args=(rid,))
                t.daemon = True
                self._reminder_timers[rid] = t
            t.start()

    def create_reminder(
        self,
        channel_id: str,
        guild_id: Optional[str],
        uid: str,
        uname: str,
        seconds: int,
        message: str,
        speak_voice: bool = True,
    ) -> Tuple[Dict[str, Any], Dict[str, Any], List[Dict[str, Any]]]:
        sec = max(5, min(7 * 86400, int(seconds)))
        rid = uuid.uuid4().hex[:8]
        disp = self._display_name(uid, uname)
        due_at = time.time() + sec
        clean_msg = re.sub(r"[\r\n]", " ", (message or "ครบกำหนดเวลาที่ตั้งไว้แล้ว")).strip()[:200]
        item = {
            "id": rid,
            "channel_id": str(channel_id),
            "guild_id": str(guild_id or ""),
            "uid": str(uid),
            "uname": disp,
            "message": clean_msg,
            "seconds": sec,
            "due_at": due_at,
            "voice": bool(speak_voice),
        }
        with self._lock:
            self._reminders[rid] = item
            t = threading.Timer(float(sec), self._fire_reminder, args=(rid,))
            t.daemon = True
            self._reminder_timers[rid] = t
        with self._bot._lock:
            self._bot._reminders_data = self.export_reminders()
            self._bot._save_state_unlocked()
        t.start()

        due_ts = int(due_at)
        dur_txt = format_duration_thai(sec)
        embed = {
            "title": "⏰ ตั้งเตือนความจำเรียบร้อย!",
            "description": (
                f"• **ผู้ตั้งเตือน:** <@{uid}> (**{disp}**)\n"
                f"• **เรื่อง:** {clean_msg}\n"
                f"• **อีก:** `{dur_txt}` (<t:{due_ts}:R> • <t:{due_ts}:t>)\n"
                + ("• **เสียงเตือน:** 🔊 จะพูดเตือนออกห้องเสียงด้วย (ถ้าบอทอยู่ในห้อง)" if speak_voice else "")
            ),
            "color": COLOR_REMIND,
            "footer": {"text": f"Reminder ID: {rid} • บันทึกข้ามการรีสตาร์ทอัตโนมัติ"},
        }
        comps = [{"type": 1, "components": [{"type": 2, "style": 4, "label": "🗑️ ยกเลิกเตือนนี้", "custom_id": f"jarvis:remind:{rid}:cancel"}]}]
        return item, embed, comps

    def _fire_reminder(self, rid: str) -> None:
        with self._lock:
            item = self._reminders.pop(rid, None)
            self._reminder_timers.pop(rid, None)
        if not item:
            return
        try:
            with self._bot._lock:
                self._bot._reminders_data = self.export_reminders()
                self._bot._save_state_unlocked()
        except Exception:
            pass

        cid = str(item.get("channel_id") or "")
        gid = str(item.get("guild_id") or "")
        uid = str(item.get("uid") or "")
        disp = self._display_name(uid, str(item.get("uname") or "เพื่อน"))
        msg = str(item.get("message") or "")
        dur_txt = format_duration_thai(int(item.get("seconds") or 60))

        embed = {
            "title": "🔔 ครบเวลาที่ตั้งเตือนไว้แล้วครับ!",
            "description": f"ถึงเวลาของ <@{uid}> (**{disp}**) แล้ว!\n\n### 📌 **{msg}**\n*(ตั้งเตือนไว้เมื่อ `{dur_txt}` ที่แล้ว)*",
            "color": COLOR_KAHOOT,
            "footer": {"text": "J.A.R.V.I.S. Smart Reminder"},
        }
        if cid and hasattr(self._bot, "send_message"):
            try:
                self._bot.send_message(cid, content=f"⏰ <@{uid}>", embed=embed)
            except Exception as exc:
                logger.warning(f"[REMIND] Failed sending text reminder: {exc}")

        if item.get("voice"):
            voice_mgr = getattr(self._bot, "_voice_mgr", None)
            if voice_mgr is not None and getattr(voice_mgr, "_vc", None) is not None:
                active_gid = str(getattr(voice_mgr, "_active_guild_id", "") or "")
                if not gid or not active_gid or gid == active_gid:
                    is_owner_fn = getattr(self._bot, "_is_owner", None)
                    is_owner = bool(is_owner_fn(uid)) if callable(is_owner_fn) else False
                    spoken = (
                        f"แจ้งเตือนครับท่าน ครบเวลาเรื่อง {msg} แล้วครับท่าน"
                        if is_owner
                        else f"แจ้งเตือนคุณ {disp} ครับ ครบเวลาเรื่อง {msg} แล้วครับ"
                    )
                    if hasattr(voice_mgr, "announce_tts"):
                        try:
                            voice_mgr.announce_tts(spoken)
                        except Exception as exc:
                            logger.warning(f"[REMIND] Voice announce error: {exc}")

    def handle_remind_button(self, custom_id: str, int_id: str, int_token: str, uid: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        rid, action = parts[2], parts[3]
        if action != "cancel":
            return
        with self._lock:
            item = self._reminders.get(rid)
            if not item:
                self._bot.respond_interaction(int_id, int_token, content="⏳ การแจ้งเตือนนี้จบลงหรือถูกยกเลิกไปแล้วครับ", ephemeral=True)
                return
            if uid != str(item.get("uid")) and not self._bot._is_owner(uid):
                self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะคนตั้งเตือนหรือ Headmaster ที่ยกเลิกได้ครับ", ephemeral=True)
                return
            self._reminders.pop(rid, None)
            t = self._reminder_timers.pop(rid, None)
            if t:
                t.cancel()
        with self._bot._lock:
            self._bot._reminders_data = self.export_reminders()
            self._bot._save_state_unlocked()
        self._bot.respond_interaction(
            int_id,
            int_token,
            response_type=7,
            content=f"🗑️ ยกเลิกการแจ้งเตือน **{item.get('message')}** เรียบร้อยแล้วครับ",
            embed=None,
            components=[],
        )

    # ==================== 8. PUBG DROP ROULETTE (/pubg) ====================

    def _pick_pubg_drop(self, map_key: str, style: str = "any") -> Tuple[str, str, str]:
        mkey = map_key if map_key in PUBG_MAPS else _RNG.choice(list(PUBG_MAPS.keys()))
        mdata = PUBG_MAPS[mkey]
        if style in ("hot", "balanced", "safe"):
            tier = style
        else:
            tier = _RNG.choice(["hot", "hot", "balanced", "balanced", "safe"])
        spot = _RNG.choice(mdata[tier])
        return mkey, tier, spot

    def create_pubg_roulette(
        self,
        uid: str,
        uname: str,
        map_key: str = "random",
        style: str = "any",
        with_challenge: bool = True,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        pid = uuid.uuid4().hex[:8]
        mkey, tier, spot = self._pick_pubg_drop(map_key, style)
        chal = _RNG.choice(PUBG_CHALLENGES) if with_challenge else "🏆 ไม่มีภารกิจเสริม — เล่นเต็มที่คว้ากินไก่!"
        state = {
            "id": pid,
            "host_id": str(uid),
            "host_name": self._display_name(uid, uname),
            "map_key": mkey,
            "style": style if style in ("any", "hot", "balanced", "safe") else "any",
            "tier": tier,
            "spot": spot,
            "challenge": chal,
            "with_challenge": bool(with_challenge),
            "rerolls": 0,
            "created_at": time.time(),
        }
        with self._lock:
            self._pubgs[pid] = state
            self._prune(self._pubgs)
            return self._render_pubg(state)

    def _render_pubg(self, p: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        mdata = PUBG_MAPS[p["map_key"]]
        tier_badge = {
            "hot": "🔥 **HOT DROP (เดือดจัด!)**",
            "balanced": "⚖️ **BALANCED (ฟาร์มไว บวกกำลังดี)**",
            "safe": "🌿 **SAFE FARM (ลงชิล เน้นเข้าวงท้าย)**",
        }.get(p["tier"], "⚖️ BALANCED")
        embed = {
            "title": f"🪂 PUBG Drop Roulette • {mdata['emoji']} {mdata['name']}",
            "description": (
                f"### 📍 จุดโดดร่ม: **`{p['spot']}`**\n"
                f"• **ความเดือด:** {tier_badge}\n"
                f"• **ภารกิจประจำตา:** {p['challenge']}\n"
                f"• **สุ่มโดย:** <@{p['host_id']}> (**{p['host_name']}**)"
            ),
            "color": COLOR_PUBG,
            "footer": {"text": f"แคมป์ PUBG • รีโรลแล้ว {p['rerolls']} ครั้ง • ขอให้ได้กินไก่ครับ!"},
        }
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 1, "label": "🪂 สุ่มจุดโดดใหม่", "custom_id": f"jarvis:pubg:{p['id']}:drop"},
                {"type": 2, "style": 2, "label": "🎯 เปลี่ยนภารกิจ", "custom_id": f"jarvis:pubg:{p['id']}:chal"},
                {"type": 2, "style": 3, "label": "🗺️ สุ่มแมพใหม่หมด", "custom_id": f"jarvis:pubg:{p['id']}:all"},
            ],
        }]
        return embed, comps

    def handle_pubg_button(self, custom_id: str, int_id: str, int_token: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        pid, action = parts[2], parts[3]
        with self._lock:
            p = self._pubgs.get(pid)
            if not p:
                self._bot.respond_interaction(int_id, int_token, content="⏳ วงล้อ PUBG นี้หมดอายุแล้วครับ พิมพ์ `/pubg` ใหม่ได้เลย!", ephemeral=True)
                return
            if action == "drop":
                _, tier, spot = self._pick_pubg_drop(p["map_key"], p["style"])
                # Try once to avoid identical spot
                if spot == p["spot"]:
                    _, tier, spot = self._pick_pubg_drop(p["map_key"], p["style"])
                p["tier"], p["spot"] = tier, spot
                p["rerolls"] += 1
            elif action == "chal":
                pool = [c for c in PUBG_CHALLENGES if c != p["challenge"]] or PUBG_CHALLENGES
                p["challenge"] = _RNG.choice(pool)
                p["with_challenge"] = True
                p["rerolls"] += 1
            elif action == "all":
                other_maps = [k for k in PUBG_MAPS.keys() if k != p["map_key"]]
                mkey, tier, spot = self._pick_pubg_drop(_RNG.choice(other_maps), p["style"])
                p["map_key"], p["tier"], p["spot"] = mkey, tier, spot
                if p.get("with_challenge", True):
                    p["challenge"] = _RNG.choice(PUBG_CHALLENGES)
                p["rerolls"] += 1
            else:
                return
            embed, comps = self._render_pubg(p)
        self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)

    # ==================== 9. STREAMER PREDICTION TABLE (/bet) ====================

    def create_bet_table(
        self,
        channel_id: str,
        host_id: str,
        host_name: str,
        question: str,
        label_a: str = "",
        label_b: str = "",
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        bid = uuid.uuid4().hex[:8]
        q_clean = re.sub(r"[\r\n]+", " ", (question or "").strip())[:180]
        la = re.sub(r"[\r\n]+", " ", (label_a or "").strip())[:32] or "ได้ / ใช่"
        lb = re.sub(r"[\r\n]+", " ", (label_b or "").strip())[:32] or "ไม่ได้ / ไม่ใช่"
        b = {
            "id": bid,
            "channel_id": channel_id,
            "host_id": str(host_id),
            "host_name": self._display_name(host_id, host_name),
            "question": q_clean,
            "label_a": la,
            "label_b": lb,
            "status": "open",  # open -> locked -> settled / cancelled
            "bets_a": {},      # uid -> total staked int
            "bets_b": {},      # uid -> total staked int
            "names": {},       # uid -> display name
            "winner_side": None,
            "summary": "",
            "created_at": time.time(),
        }
        with self._lock:
            self._bets[bid] = b
            self._prune(self._bets)
            return self._render_bet(b)

    def _render_bet(self, b: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        pool_a = sum(b["bets_a"].values())
        pool_b = sum(b["bets_b"].values())
        total = pool_a + pool_b
        odds_a = f"x{total / pool_a:.2f}" if pool_a > 0 and pool_b > 0 else "x1.00"
        odds_b = f"x{total / pool_b:.2f}" if pool_b > 0 and pool_a > 0 else "x1.00"

        def _fmt_bettors(side_map: Dict[str, int]) -> str:
            if not side_map:
                return "*(ยังไม่มีใครลงฝั่งนี้)*"
            parts = [f"<@{u}> (`{amt}`)" for u, amt in sorted(side_map.items(), key=lambda kv: -kv[1])[:8]]
            if len(side_map) > 8:
                parts.append(f"...+{len(side_map) - 8}")
            return ", ".join(parts)

        status = b["status"]
        if status == "open":
            st_line = "🟢 **กำลังเปิดรับแทง!** กดปุ่มลงแต้มด้านล่างได้เลย"
            color = COLOR_BET
        elif status == "locked":
            st_line = "🔒 **ปิดรับแทงแล้ว!** รอจบเกมแล้วเจ้าของโต๊ะกดเฉลยผล"
            color = COLOR_KAHOOT
        elif status == "settled":
            win_lbl = b["label_a"] if b["winner_side"] == "a" else b["label_b"]
            st_line = f"🏁 **สรุปผลแล้ว — ฝั่งที่ชนะคือ `{win_lbl}`!**\n{b['summary']}"
            color = COLOR_WIN
        else:
            st_line = f"↩️ **ยกเลิกโต๊ะแล้ว** — {b['summary']}"
            color = 0x64748B

        embed = {
            "title": "🎰 J.A.R.V.I.S. Prediction Table — โต๊ะทายผลตี้เกม",
            "description": (
                f"### ❓ {b['question']}\n"
                f"{st_line}\n\n"
                f"🟢 **ฝั่ง A — {b['label_a']}** • รวม `{pool_a}` แต้ม (อัตราจ่าย `{odds_a}`)\n"
                f"└ {_fmt_bettors(b['bets_a'])}\n\n"
                f"🔴 **ฝั่ง B — {b['label_b']}** • รวม `{pool_b}` แต้ม (อัตราจ่าย `{odds_b}`)\n"
                f"└ {_fmt_bettors(b['bets_b'])}\n\n"
                f"💰 **เงินกองกลางรวม:** `{total}` แต้ม • เปิดโต๊ะโดย <@{b['host_id']}>"
            ),
            "color": color,
            "footer": {"text": "ใช้แต้ม Leaderboard จริง • ฝั่งชนะรับกองกลางหารตามสัดส่วนที่ลง!"},
        }

        if status in ("settled", "cancelled"):
            return embed, [{"type": 1, "components": [
                {"type": 2, "style": 2, "label": "🏆 ดูอันดับคะแนน", "custom_id": "jarvis:leaderboard"},
            ]}]

        la_short = b["label_a"][:12]
        lb_short = b["label_b"][:12]
        rows: List[Dict[str, Any]] = []
        if status == "open":
            rows.append({
                "type": 1,
                "components": [
                    {"type": 2, "style": 3, "label": f"🟢 {la_short} +10", "custom_id": f"jarvis:bet:{b['id']}:place:a:10"},
                    {"type": 2, "style": 3, "label": f"🟢 {la_short} +25", "custom_id": f"jarvis:bet:{b['id']}:place:a:25"},
                    {"type": 2, "style": 4, "label": f"🔴 {lb_short} +10", "custom_id": f"jarvis:bet:{b['id']}:place:b:10"},
                    {"type": 2, "style": 4, "label": f"🔴 {lb_short} +25", "custom_id": f"jarvis:bet:{b['id']}:place:b:25"},
                ],
            })
        ctrl_btns: List[Dict[str, Any]] = []
        if status == "open":
            ctrl_btns.append({"type": 2, "style": 2, "label": "🔒 ปิดรับแทง", "custom_id": f"jarvis:bet:{b['id']}:lock"})
        ctrl_btns.extend([
            {"type": 2, "style": 1, "label": "🏆 ฝั่ง A ชนะ", "custom_id": f"jarvis:bet:{b['id']}:win:a"},
            {"type": 2, "style": 1, "label": "🏆 ฝั่ง B ชนะ", "custom_id": f"jarvis:bet:{b['id']}:win:b"},
            {"type": 2, "style": 2, "label": "↩️ ยกเลิก/คืนแต้ม", "custom_id": f"jarvis:bet:{b['id']}:cancel"},
        ])
        rows.append({"type": 1, "components": ctrl_btns})
        return embed, rows

    def handle_bet_button(self, custom_id: str, int_id: str, int_token: str, uid: str, uname: str) -> None:
        parts = custom_id.split(":")
        if len(parts) < 4:
            return
        bid, action = parts[2], parts[3]
        arg1 = parts[4] if len(parts) >= 5 else ""
        arg2 = parts[5] if len(parts) >= 6 else ""
        disp = self._display_name(uid, uname)

        with self._lock:
            b = self._bets.get(bid)
            if not b:
                self._bot.respond_interaction(int_id, int_token, content="⏳ โต๊ะทายผลนี้หมดอายุแล้วครับ พิมพ์ `/bet` เปิดใหม่ได้เลย!", ephemeral=True)
                return

            if action == "place" and arg1 in ("a", "b") and arg2.isdigit():
                if b["status"] != "open":
                    self._bot.respond_interaction(int_id, int_token, content="🔒 โต๊ะนี้ปิดรับแทงไปแล้วครับ!", ephemeral=True)
                    return
                stake = max(5, min(200, int(arg2)))
                other_map = b["bets_b"] if arg1 == "a" else b["bets_a"]
                if uid in other_map:
                    other_lbl = b["label_b"] if arg1 == "a" else b["label_a"]
                    self._bot.respond_interaction(
                        int_id,
                        int_token,
                        content=f"⚠️ คุณลงฝั่ง **{other_lbl}** ไปแล้วครับ (ลงซ้ำได้เฉพาะฝั่งเดิมเพื่อเพิ่มเดิมพันครับ)",
                        ephemeral=True,
                    )
                    return
                cur_pts = self._get_points(uid)
                if cur_pts < stake:
                    self._bot.respond_interaction(
                        int_id,
                        int_token,
                        content=f"💸 แต้มไม่พอครับคุณ {disp} (ตอนนี้มี `{cur_pts}` แต้ม ต้องการ `{stake}` แต้ม — สะสมแต้มได้จาก `/trivia`, `/guesssong` หรือสิงห้องเสียงครับ)",
                        ephemeral=True,
                    )
                    return
                # Deduct stake immediately to prevent double-spending across tables
                self._award_points(uid, disp, -stake, count_correct=False)
                side_map = b["bets_a"] if arg1 == "a" else b["bets_b"]
                side_map[uid] = int(side_map.get(uid, 0)) + stake
                b["names"][uid] = disp
                embed, comps = self._render_bet(b)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            # Host / Founder management actions
            is_host = (str(uid) == str(b["host_id"])) or bool(self._bot._is_owner(uid))
            if not is_host:
                self._bot.respond_interaction(int_id, int_token, content="🛡️ เฉพาะเจ้าของโต๊ะหรือ Headmaster ที่คุม/เฉลยโต๊ะนี้ได้ครับ", ephemeral=True)
                return

            if b["status"] in ("settled", "cancelled"):
                self._bot.respond_interaction(int_id, int_token, content="🏁 โต๊ะนี้ปิดจบไปแล้วครับ", ephemeral=True)
                return

            if action == "lock":
                b["status"] = "locked"
                embed, comps = self._render_bet(b)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "cancel":
                b["status"] = "cancelled"
                refunded = 0
                for side_map in (b["bets_a"], b["bets_b"]):
                    for u_id, amt in side_map.items():
                        if amt > 0:
                            self._award_points(u_id, b["names"].get(u_id, u_id), amt, count_correct=False)
                            refunded += amt
                b["summary"] = f"คืนแต้มทั้งหมด `{refunded}` แต้มให้ผู้เล่นทุกคนเรียบร้อยครับ"
                embed, comps = self._render_bet(b)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return

            if action == "win" and arg1 in ("a", "b"):
                b["status"] = "settled"
                b["winner_side"] = arg1
                win_map = b["bets_a"] if arg1 == "a" else b["bets_b"]
                lose_map = b["bets_b"] if arg1 == "a" else b["bets_a"]
                win_pool = sum(win_map.values())
                lose_pool = sum(lose_map.values())
                total_pool = win_pool + lose_pool

                if win_pool == 0:
                    b["summary"] = "ไม่มีใครทายฝั่งชนะเลย! กองกลางหายเข้าคลังฮอกวอตส์ 💸"
                elif lose_pool == 0:
                    for u_id, amt in win_map.items():
                        self._award_points(u_id, b["names"].get(u_id, u_id), amt, count_correct=False)
                    b["summary"] = "ไม่มีคนแทงฝั่งตรงข้าม ระบบคืนแต้มเต็มจำนวนให้ฝั่งที่ชนะทุกคนครับ"
                else:
                    payout_lines: List[str] = []
                    for u_id, amt in sorted(win_map.items(), key=lambda kv: -kv[1]):
                        payout = max(amt, int(round(total_pool * (amt / win_pool))))
                        profit = payout - amt
                        self._award_points(u_id, b["names"].get(u_id, u_id), payout, count_correct=True)
                        payout_lines.append(f"<@{u_id}> รับ **`+{payout}`** *(กำไร +{profit})*")
                    b["summary"] = "🎉 " + ", ".join(payout_lines[:6])
                embed, comps = self._render_bet(b)
                self._bot.respond_interaction(int_id, int_token, response_type=7, embed=embed, components=comps)
                return
