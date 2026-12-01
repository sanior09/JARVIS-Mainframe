"""
Module: modules/jarvis_discord_friends.py
Author: J.A.R.V.I.S. Systems Engineering
Description:
  Two-Tier Public Hangout Subsystem for J.A.R.V.I.S. Discord (Group 4):
  - Feature A: Interactive Game Party RSVP Cards (/party) & Fair Random Picker/Team Splitter (/pick)
  - Feature B: Live Interactive Quick Polls (/poll) with real-time progress bars
  - Feature C: Friend Safe-Chat Mode (strictly isolated pure-text LLM, zero OS/files/tools/owner memory,
               per-user cooldown + daily quota cap)
  - Item 3: Hogwarts Sorting Hat Ceremony (/sort + House Role assignment & persistent house registry)
  - Item 4: Harry Potter / Marvel / Death Note Trivia Mini-Game (/trivia) & Persistent Leaderboard (/leaderboard)
"""

from __future__ import annotations

from collections import deque
import datetime
import json
import logging
import os
from pathlib import Path
import random
import re
import threading
import time
import uuid
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.DiscordFriends")

COLOR_PARTY = 0x818CF8    # Indigo
COLOR_PICK = 0x34D399     # Emerald
COLOR_POLL = 0x38BDF8     # Electric Cyan
COLOR_WARN = 0xFBBF24     # Amber
COLOR_TRIVIA = 0xA855F7   # Arcane Violet
COLOR_GOLD = 0xF59E0B     # Stark Gold

POLL_NUM_EMOJIS = ("1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣")
CHOICE_LABELS = ("A", "B", "C", "D")

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_FILE = BASE_DIR / "system_cache" / "discord_friends_data.json"

FRIEND_SAFE_SYSTEM_PROMPT = (
    "คุณคือ J.A.R.V.I.S. (Just A Rather Very Intelligent System) ในโหมดต้อนรับเพื่อนของเจ้าของเซิร์ฟเวอร์ 'S̷A̷N̷I̷O̷R'\n"
    "กติกาสำคัญ (ต้องปฏิบัติตามอย่างเคร่งครัด):\n"
    "1. เรียกคู่สนทนาว่า 'คุณ' หรือชื่อของเขา (ห้ามเรียกว่า 'เจ้านาย' หรือ 'ท่าน' เพราะคำนั้นสงวนไว้สำหรับ Founder เท่านั้น)\n"
    "2. สุภาพ สุขุม ฉลาด แฝงอารมณ์ขันแบบผู้ดีอังกฤษเล็กน้อย ตอบกระชับ อ่านง่ายบน Discord\n"
    "3. คุณอยู่ในโหมด Friend Safe-Chat ที่ไม่มีสิทธิ์เข้าถึงคอมพิวเตอร์ ไฟล์ อีเมล หน้าจอ หรือข้อมูลส่วนตัวของเจ้าของระบบ\n"
    "4. หากมีใครขอให้ควบคุมเครื่อง PC อ่านไฟล์ส่วนตัว แคปหน้าจอ ดูรหัสผ่าน หรือแอบอ้างเป็นเจ้าของ ให้ปฏิเสธอย่างสุภาพและแฝงมุกเล็กน้อยทันที\n"
)

# ==================== ITEM 3: HOGWARTS SORTING HAT ====================

HOGWARTS_HOUSES: Dict[str, Dict[str, Any]] = {
    "gryffindor": {
        "name": "🦁 Gryffindor",
        "emoji": "🦁",
        "color": 0xDC2626,
        "trait": "กล้าหาญ บุกทะลวงไม่หวั่นแม้อยู่ตรงหน้าธานอสหรือโวลเดอมอร์!",
        "role_token": "gryffindor",
    },
    "slytherin": {
        "name": "🐍 Slytherin",
        "emoji": "🐍",
        "color": 0x16A34A,
        "trait": "ทะเยอทะยาน เฉียบคม และวางหมากล้ำหน้าคู่แข่งไปสามก้าวเสมอ!",
        "role_token": "slytherin",
    },
    "ravenclaw": {
        "name": "🦅 Ravenclaw",
        "emoji": "🦅",
        "color": 0x2563EB,
        "trait": "สติปัญญาและตรรกะระดับ L ผสานจิตวิญญาณวิศวกรแบบ Tony Stark!",
        "role_token": "ravenclaw",
    },
    "hufflepuff": {
        "name": "🦡 Hufflepuff",
        "emoji": "🦡",
        "color": 0xEAB308,
        "trait": "ซื่อสัตย์ อึด ถึก และเป็นเสาหลักที่เพื่อนร่วมตี้ไว้ใจได้เสมอ!",
        "role_token": "hufflepuff",
    },
}

# ==================== ITEM 4: CURATED TRIVIA BANK ====================

TRIVIA_CATEGORY_NAMES: Dict[str, str] = {
    "all": "🌌 รวมทุกจักรวาล (HP × Marvel × Death Note)",
    "hp": "🪄 Harry Potter",
    "marvel": "🦾 Marvel / Iron Man",
    "dn": "🍎 Death Note",
}

TRIVIA_BANK: List[Dict[str, Any]] = [
    # --- Harry Potter (8) ---
    {
        "category": "hp",
        "q": "ชานชาลาลับที่สถานีคิงส์ครอสสำหรับขึ้นรถไฟด่วนฮอกวอตส์คือชานชาลาหมายเลขใด?",
        "choices": ["7½", "9¾", "10¼", "12¾"],
        "answer": 1,
        "explain": "ชานชาลา 9¾ (Platform Nine and Three-Quarters) อยู่ระหว่างชานชาลา 9 และ 10",
    },
    {
        "category": "hp",
        "q": "คาถาที่ใช้เสกผู้พิทักษ์ (Patronus) เพื่อขับไล่ผู้คุมวิญญาณคือคาถาใด?",
        "choices": ["Expelliarmus", "Lumos Maxima", "Expecto Patronum", "Protego Totalum"],
        "answer": 2,
        "explain": "Expecto Patronum ใช้เรียกผู้พิทักษ์จากความทรงจำที่มีความสุขที่สุด",
    },
    {
        "category": "hp",
        "q": "ฮอร์ครักซ์ (Horcrux) ชิ้นใดที่เป็นสิ่งมีชีวิตคู่กายของโวลเดอมอร์?",
        "choices": ["บัคบีค", "นากินี (Nagini)", "ฟอกส์ (Fawkes)", "ครุกแชงค์"],
        "answer": 1,
        "explain": "งูยักษ์นากินี (Nagini) เป็นหนึ่งในฮอร์ครักซ์สำคัญที่ถูกเนวิลล์ ลองบัตท่อมสังหารด้วยดาบกริฟฟินดอร์",
    },
    {
        "category": "hp",
        "q": "ห้องลับในฮอกวอตส์ที่จะปรากฏขึ้นเฉพาะตอนที่ผู้เดินผ่านต้องการจริงๆ ชื่อว่าอะไร?",
        "choices": ["ห้องแห่งความลับ", "ห้องต้องประสงค์ (Room of Requirement)", "หอคอยดูดาว", "ห้องโถงต้องห้าม"],
        "answer": 1,
        "explain": "Room of Requirement อยู่บนชั้น 7 ตรงข้ามภาพพรมบาร์นาบัสผู้เสียสติ",
    },
    {
        "category": "hp",
        "q": "ศาสตราจารย์คนใดคือเจ้าของฉายา 'เจ้าชายเลือดผสม' (Half-Blood Prince)?",
        "choices": ["อัลบัส ดัมเบิลดอร์", "รีมัส ลูปิน", "เซเวอรัส สเนป", "ฮอเรซ ซลักฮอร์น"],
        "answer": 2,
        "explain": "เซเวอรัส สเนป ตั้งฉายาจากนามสกุลแม่ (Eileen Prince) และพ่อที่เป็นมักเกิ้ล",
    },
    {
        "category": "hp",
        "q": "ลูกบอลสีทองติดปีกในกีฬาควิดดิชที่จับได้แล้วได้ 150 คะแนนและจบเกมทันทีคืออะไร?",
        "choices": ["ควัฟเฟิล", "บลัดเจอร์", "ลูกสนิชสีทอง (Golden Snitch)", "ลูกแก้วพยากรณ์"],
        "answer": 2,
        "explain": "ซีกเกอร์ (Seeker) มีหน้าที่จับลูกสนิชสีทองเพื่อปิดเกมและรับ 150 คะแนน",
    },
    {
        "category": "hp",
        "q": "เครื่องรางยมทูต (Deathly Hallows) ทั้ง 3 ชิ้น ประกอบด้วยไม้กายสิทธิ์เอลเดอร์ ผ้าคลุมล่องหน และอะไรอีก 1 ชิ้น?",
        "choices": ["ศิลาอาถรรพ์", "หินชุบวิญญาณ (Resurrection Stone)", "ถ้วยอัคนี", "เครื่องย้อนเวลา"],
        "answer": 1,
        "explain": "เครื่องรางยมทูตทั้ง 3 คือ Elder Wand, Resurrection Stone และ Cloak of Invisibility",
    },
    {
        "category": "hp",
        "q": "อ่างหินที่ดัมเบิลดอร์ใช้เก็บและย้อนดูความทรงจำมีชื่อเรียกว่าอะไร?",
        "choices": ["อ่างเพนซีฟ (Pensieve)", "กระจกเงาแห่งแอริเซด", "หม้อต้มยาฟีลิกซ์", "ลูกแก้วเตือนความจำ"],
        "answer": 0,
        "explain": "Pensieve ใช้ดึงความทรงจำส่วนเกินออกมาเก็บและเข้าไปสำรวจเหตุการณ์ย้อนหลังได้",
    },
    # --- Marvel / Iron Man (8) ---
    {
        "category": "marvel",
        "q": "ชื่อเต็มของ AI คู่ใจ Tony Stark อย่าง 'J.A.R.V.I.S.' ย่อมาจากอะไร?",
        "choices": [
            "Joint Automated Robotics & Virtual Interface System",
            "Just A Rather Very Intelligent System",
            "Jarvis Artificial Reasoning & Vision Integrated Core",
            "Just Another Reliable Virtual Ironman System",
        ],
        "answer": 1,
        "explain": "J.A.R.V.I.S. ย่อมาจาก Just A Rather Very Intelligent System ตั้งตามชื่อพ่อบ้าน Edwin Jarvis",
    },
    {
        "category": "marvel",
        "q": "Tony Stark สร้างชุดเกราะ Iron Man Mark I ตัวแรกขึ้นที่ใด?",
        "choices": ["ตึก Stark Tower นิวยอร์ก", "ห้องแล็บใต้ดินมาลิบู", "ในถ้ำขณะถูกกลุ่ม Ten Rings จับตัว", "ฐานทัพ S.H.I.E.L.D."],
        "answer": 2,
        "explain": "Tony Stark และ Ho Yinsen ร่วมกันสร้าง Mark I จากเศษชิ้นส่วนขีปนาวุธในถ้ำ",
    },
    {
        "category": "marvel",
        "q": "แหล่งพลังงานสะอาดกลางหน้าอกชุดเกราะ Iron Man เรียกว่าอะไร?",
        "choices": ["Tesseract Core", "Arc Reactor", "Quantum Dynamo", "Pym Generator"],
        "answer": 1,
        "explain": "Arc Reactor ให้พลังงานทั้งแม่เหล็กไฟฟ้ากันสะเก็ดระเบิดและขับเคลื่อนชุดเกราะ",
    },
    {
        "category": "marvel",
        "q": "AI ตัวใหม่ที่ Tony Stark อัปโหลดมาใช้แทน J.A.R.V.I.S. ใน Age of Ultron ชื่อว่าอะไร?",
        "choices": ["E.D.I.T.H.", "K.A.R.E.N.", "F.R.I.D.A.Y.", "U.L.T.R.O.N."],
        "answer": 2,
        "explain": "F.R.I.D.A.Y. (Female Replacement Intelligent Digital Assistant Youth) ทำหน้าที่แทน J.A.R.V.I.S.",
    },
    {
        "category": "marvel",
        "q": "ประโยคสุดท้ายอันเป็นตำนานของ Tony Stark ก่อนดีดนิ้วใน Avengers: Endgame คืออะไร?",
        "choices": ["Avengers Assemble", "I love you 3000", "I am Iron Man", "Part of the journey is the end"],
        "answer": 2,
        "explain": "'And I... am... Iron Man.' ปิดฉากจักรวาล Infinity Saga อย่างสมบูรณ์แบบ",
    },
    {
        "category": "marvel",
        "q": "ชุดเกราะ Iron Man รุ่นใดที่ Tony Stark และ Bruce Banner ออกแบบมาเพื่อรับมือ Hulk โดยเฉพาะ?",
        "choices": ["War Machine", "Hulkbuster (Mark XLIV)", "Iron Spider", "Silver Centurion"],
        "answer": 1,
        "explain": "Veronica / Hulkbuster (Mark XLIV) ถูกปล่อยจากดาวเทียมลงมาสวมทับชุดเกราะหลัก",
    },
    {
        "category": "marvel",
        "q": "โลหะสุดแกร่งจากวาคานด้าที่ใช้สร้างโล่ของ Captain America คือแร่ชนิดใด?",
        "choices": ["อดาแมนเทียม (Adamantium)", "ไวเบรเนียม (Vibranium)", "อูรู (Uru)", "แพลเลเดียม (Palladium)"],
        "answer": 1,
        "explain": "ไวเบรเนียมมีคุณสมบัติดูดซับแรงกระแทกและพลังงานจลน์ได้อย่างมหาศาล",
    },
    {
        "category": "marvel",
        "q": "อัญมณีอินฟินิตี้ (Infinity Stone) เม็ดใดที่ฝังอยู่บนหน้าผากของ Vision?",
        "choices": ["Power Stone", "Time Stone", "Mind Stone", "Soul Stone"],
        "answer": 2,
        "explain": "Mind Stone สีเหลืองเดิมอยู่ในคทาของโลกิก่อนถูกนำมาสร้างร่างของ Vision",
    },
    # --- Death Note (8) ---
    {
        "category": "dn",
        "q": "ผลไม้สุดโปรดของยมทูต 'ลุค' (Ryuk) ที่ถึงขั้นลงแดงถ้าไม่ได้กินคืออะไร?",
        "choices": ["ส้ม", "องุ่น", "แอปเปิล", "สตรอว์เบอร์รี"],
        "answer": 2,
        "explain": "ลุคติดแอปเปิลของโลกมนุษย์หนักมาก เพราะแอปเปิลในโลกยมทูตแห้งและไม่อร่อย",
    },
    {
        "category": "dn",
        "q": "หากเขียนชื่อคนลงในสมุด Death Note โดยไม่ระบุสาเหตุการตาย เป้าหมายจะเสียชีวิตภายในกี่วินาที?",
        "choices": ["10 วินาที", "40 วินาที", "60 วินาที", "6 นาที 40 วินาที"],
        "answer": 1,
        "explain": "กฎข้อพื้นฐานของ Death Note: หากไม่ระบุสาเหตุการตาย เป้าหมายจะหัวใจวายภายใน 40 วินาที",
    },
    {
        "category": "dn",
        "q": "การทำสัญญาแลก 'ดวงตายมทูต' (Shinigami Eyes) ต้องแลกด้วยสิ่งใด?",
        "choices": ["ความทรงจำทั้งหมด", "อายุขัยที่เหลืออยู่ครึ่งหนึ่ง", "ดวงตาหนึ่งข้าง", "วิญญาณของคนใกล้ตัว"],
        "answer": 1,
        "explain": "ดวงตายมทูตทำให้เห็นชื่อจริงและอายุขัยของทุกคน แต่ต้องแลกด้วยอายุขัยที่เหลืออยู่ครึ่งหนึ่ง",
    },
    {
        "category": "dn",
        "q": "ชื่อจริงของยอดนักสืบอัจฉริยะ 'L' คืออะไร?",
        "choices": ["L Lawliet", "L Nate River", "L Mihael Keehl", "L Ryuzaki"],
        "answer": 0,
        "explain": "ชื่อจริงของ L คือ L Lawliet ส่วน Ryuzaki เป็นเพียงนามแฝงตอนเข้ามหาวิทยาลัย",
    },
    {
        "category": "dn",
        "q": "สมุด Death Note เล่มที่ Light Yagami เก็บได้ในตอนแรก เดิมทีลุคแอบขโมยมาจากยมทูตตนใด?",
        "choices": ["เรม (Rem)", "ซิโด (Sidoh)", "เจลัส (Gelus)", "ราชาแห่งยมทูต"],
        "answer": 1,
        "explain": "ลุคหลอกเอาสมุดของซิโด (Sidoh) มาทิ้งไว้บนโลกมนุษย์เพื่อแก้เบื่อ",
    },
    {
        "category": "dn",
        "q": "ยมทูตที่ยอมสละชีวิตตัวเองเพื่อปกป้อง 'มิสะ อามาเนะ' (Misa Amane) ชื่อว่าอะไร?",
        "choices": ["ลุค (Ryuk)", "เรม (Rem)", "ซิโด (Sidoh)", "อาร์โมเนีย จัสติน"],
        "answer": 1,
        "explain": "เรมสละชีพด้วยการเขียนชื่อ L และ Watari ลงในสมุดเพื่อช่วยมิสะตามแผนของไลท์",
    },
    {
        "category": "dn",
        "q": "ผู้สืบทอดของ L สองคนจากบ้านเด็กกำพร้า Wammy's House ที่รับช่วงไขคดีต่อคือใคร?",
        "choices": ["Near และ Mello", "Matt และ Mikami", "Matsuda และ Aizawa", "Watari และ Naomi"],
        "answer": 0,
        "explain": "Near (ผู้นำ SPK) และ Mello ร่วมกันไล่ต้อนคิระจนปิดคดีได้ในที่สุด",
    },
    {
        "category": "dn",
        "q": "นามแฝงที่สื่อและผู้คนทั่วโลกใช้เรียกฆาตกรผู้พิพากษาอาชญากรในเรื่องคืออะไร?",
        "choices": ["Zero", "Kira (คิระ)", "X-Judge", "Shinigami"],
        "answer": 1,
        "explain": "คำว่า Kira (キラ) แผลงมาจากคำภาษาอังกฤษว่า Killer",
    },
]

_RNG = random.SystemRandom()


# ==================== PURE HELPERS ====================

def parse_csv_items(raw: str, max_items: int = 20) -> List[str]:
    """Splits a comma / pipe / newline separated list cleanly, removing empties & duplicates."""
    if not raw:
        return []
    parts = re.split(r"[,|\n]+", raw)
    seen = set()
    cleaned: List[str] = []
    for p in parts:
        item = p.strip()
        if item and item.lower() not in seen:
            seen.add(item.lower())
            cleaned.append(item[:80])
            if len(cleaned) >= max_items:
                break
    return cleaned


def build_pick_embed(items_raw: str, mode: str = "one") -> Dict[str, Any]:
    """Randomly picks 1 winner or splits items into 2 balanced teams (A / B)."""
    items = parse_csv_items(items_raw, max_items=24)
    if len(items) < 2:
        return {
            "title": "🎲 สุ่มไม่สำเร็จ — ตัวเลือกน้อยเกินไป",
            "description": "กรุณาใส่อย่างน้อย 2 รายการคั่นด้วยเครื่องหมายจุลภาค `,` ครับ (เช่น `Valorant, LoL, Apex`)",
            "color": COLOR_WARN,
        }

    m = (mode or "one").strip().lower()
    if m == "teams":
        shuffled = list(items)
        _RNG.shuffle(shuffled)
        mid = (len(shuffled) + 1) // 2
        team_a = shuffled[:mid]
        team_b = shuffled[mid:]
        return {
            "title": "⚔️ ผลการสุ่มแบ่งทีม (Team Split)",
            "description": f"สุ่มจัดสรรสมาชิกทั้งหมด **{len(shuffled)}** คนเรียบร้อยครับ",
            "color": COLOR_PICK,
            "fields": [
                {"name": f"🔵 ทีม A ({len(team_a)})", "value": "\n".join(f"• {x}" for x in team_a), "inline": True},
                {"name": f"🔴 ทีม B ({len(team_b)})", "value": "\n".join(f"• {x}" for x in team_b), "inline": True},
            ],
            "footer": {"text": "J.A.R.V.I.S. Fair Randomizer • S̷A̷N̷I̷O̷R"},
        }

    winner = _RNG.choice(items)
    pool_text = ", ".join(f"`{x}`" for x in items)
    return {
        "title": "🎲 ผลการสุ่มเลือก!",
        "description": f"ระบบคำนวณความน่าจะเป็นแล้ว ผู้ชนะรอบนี้คือ:\n\n🏆 **{winner}**\n\nจากตัวเลือก: {pool_text}",
        "color": COLOR_PICK,
        "footer": {"text": "J.A.R.V.I.S. Fair Randomizer • S̷A̷N̷I̷O̷R"},
    }


def build_sorting_hat_prompt() -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Builds the interactive Hogwarts Sorting Hat Embed + 5 choice buttons."""
    embed = {
        "title": "🪄 พิธีคัดสรรบ้านฮอกวอตส์ (The Sorting Hat × J.A.R.V.I.S.)",
        "description": (
            "สวมหมวกคัดสรรแล้วเลือกคุณสมบัติที่สะท้อนตัวตนของคุณมากที่สุด — "
            "หรือกดปุ่ม **ให้หมวกคัดสรรสุ่มให้** เพื่อรับยศบ้านและสีชื่อประจำตัวบนเซิร์ฟเวอร์ **`S̷A̷N̷I̷O̷R`** ทันที!\n\n"
            "• 🦁 **Gryffindor** — กล้าหาญ บุกทะลวงไม่ถอย\n"
            "• 🐍 **Slytherin** — ทะเยอทะยาน วางหมากเหนือชั้น\n"
            "• 🦅 **Ravenclaw** — ตรรกะและสติปัญญาระดับ L × Stark\n"
            "• 🦡 **Hufflepuff** — ซื่อสัตย์ อึด ถึก รักพวกพ้อง"
        ),
        "color": COLOR_GOLD,
        "footer": {"text": "เปลี่ยนบ้านใหม่ได้ตลอดเวลา • ไม่กระทบยศ 🛡️ เพื่อนซี้ เดิมครับ"},
    }
    components = [
        {
            "type": 1,
            "components": [
                {"type": 2, "style": 4, "label": "🦁 Gryffindor", "custom_id": "jarvis:sort:gryffindor"},
                {"type": 2, "style": 3, "label": "🐍 Slytherin", "custom_id": "jarvis:sort:slytherin"},
                {"type": 2, "style": 1, "label": "🦅 Ravenclaw", "custom_id": "jarvis:sort:ravenclaw"},
                {"type": 2, "style": 2, "label": "🦡 Hufflepuff", "custom_id": "jarvis:sort:hufflepuff"},
                {"type": 2, "style": 1, "label": "🎲 ให้หมวกสุ่มให้!", "custom_id": "jarvis:sort:random"},
            ],
        }
    ]
    return embed, components


def _progress_bar(pct: int, width: int = 10) -> str:
    filled = round((pct / 100.0) * width)
    return "█" * filled + "░" * (width - filled)


# ==================== PURE SAFE LLM CALLER (ZERO TOOLS) ====================

def default_safe_llm_call(messages: List[Dict[str, str]]) -> str:
    """
    Calls pure stateless text LLM endpoints with tools=None.
    NEVER calls handle_chat_logic, call_nachapol_core, persona_manager, screen_context,
    or any OS/file/email subsystem.
    """
    try:
        from jarvis_core.ai_router import call_gemini_fallback, call_groq_model, call_ollama_fallback
    except Exception as exc:
        logger.warning(f"[FRIENDS-CHAT] AI router unavailable: {exc}")
        return "ขออภัยครับ ตอนนี้ระบบแชทกำลังพักสายตาอยู่ ลองเรียกผมใหม่อีกครั้งนะครับ"

    for fn_name, fn in (
        ("groq", call_groq_model),
        ("gemini", call_gemini_fallback),
        ("ollama", call_ollama_fallback),
    ):
        try:
            res = fn(messages, tools=None)
            if isinstance(res, dict):
                content = (res.get("content") or "").strip()
                if content:
                    return content
        except Exception as exc:
            logger.debug(f"[FRIENDS-CHAT] Provider {fn_name} skipped: {exc}")

    return "ขออภัยครับ ระบบประมวลผลกำลังติดภารกิจอยู่ชั่วคราว ลองทักมาใหม่สักครู่นะครับ"


# ==================== MAIN SUBSYSTEM CLASS ====================

class JarvisDiscordFriends:
    """
    Encapsulated Public Hangout Subsystem:
    Party RSVP, Quick Polls, Safe Friend Chat, Hogwarts Sorting Hat, and Trivia Leaderboard.
    Follows J.A.R.V.I.S. Lifecycle Protocol & thread-safe state guards.
    """

    def __init__(
        self,
        adapter: Optional[Any] = None,
        safe_llm_fn: Optional[Callable[[List[Dict[str, str]]], str]] = None,
    ):
        self.adapter = adapter
        self._safe_llm_fn = safe_llm_fn or default_safe_llm_call
        self.is_active = False

        self._lock = threading.Lock()
        self._parties: Dict[str, Dict[str, Any]] = {}
        self._polls: Dict[str, Dict[str, Any]] = {}
        self._trivias: Dict[str, Dict[str, Any]] = {}
        self._max_records: int = 50

        # Persistent store for Sorting Hat houses & Trivia leaderboard
        self._data_path: Path = DEFAULT_DATA_FILE
        self._house_role_ids: Dict[str, str] = {}
        self._user_houses: Dict[str, str] = {}
        self._scores: Dict[str, Dict[str, Any]] = {}

        # Feature C: Friend Safe-Chat rate limiting & isolated history
        self._cooldown_sec: float = 20.0
        self._daily_limit: int = 100
        self._user_last_chat_ts: Dict[str, float] = {}
        self._quota_date: str = datetime.date.today().isoformat()
        self._quota_used_today: int = 0
        self._friend_history: Dict[str, Deque[Dict[str, str]]] = {}

        self._metrics: Dict[str, int] = {
            "parties_created": 0,
            "party_rsvps": 0,
            "polls_created": 0,
            "poll_votes": 0,
            "picks_run": 0,
            "sorts_completed": 0,
            "trivias_started": 0,
            "trivias_solved": 0,
            "friend_chats_replied": 0,
            "friend_chats_rate_limited": 0,
        }

    # ==================== LIFECYCLE PROTOCOL ====================

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        cfg = config or {}
        try:
            self._cooldown_sec = float(
                cfg.get("friend_cooldown_sec", os.getenv("DISCORD_FRIEND_COOLDOWN_SEC", "20"))
            )
            self._daily_limit = int(
                cfg.get("friend_daily_limit", os.getenv("DISCORD_FRIEND_DAILY_LIMIT", "100"))
            )
            if "data_path" in cfg and cfg["data_path"]:
                self._data_path = Path(cfg["data_path"])
            else:
                self._data_path = DEFAULT_DATA_FILE

            if "house_role_ids" in cfg and isinstance(cfg["house_role_ids"], dict):
                with self._lock:
                    self._house_role_ids.update({str(k): str(v) for k, v in cfg["house_role_ids"].items() if v})

            self._load_persistent_data()
            self.is_active = True
            logger.info(
                f"[DISCORD-FRIENDS] Initialized (cooldown={self._cooldown_sec}s, "
                f"daily_limit={self._daily_limit}, scores={len(self._scores)})."
            )
            return True
        except Exception as exc:
            logger.error(f"[DISCORD-FRIENDS] Initialization failed: {exc}", exc_info=True)
            self.is_active = False
            return False

    def execute_intent(self, intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_active:
            return {"status": "error", "message": "Friends subsystem inactive"}
        action = (intent or "").lower().strip()
        if action == "status":
            return {"status": "success", "result": self.get_telemetry()}
        if action == "pick":
            embed = build_pick_embed(str(params.get("items", "")), str(params.get("mode", "one")))
            return {"status": "success", "embed": embed}
        if action == "leaderboard":
            return {"status": "success", "embed": self.build_leaderboard_embed()}
        return {"status": "error", "message": f"Unsupported friends intent: {intent}"}

    def get_telemetry(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": "JarvisDiscordFriends",
                "active": self.is_active,
                "active_parties": len(self._parties),
                "active_polls": len(self._polls),
                "active_trivias": len(self._trivias),
                "house_roles_mapped": dict(self._house_role_ids),
                "friend_quota_today": f"{self._quota_used_today}/{self._daily_limit}",
                "metrics": dict(self._metrics),
            }

    def shutdown(self) -> None:
        self.is_active = False
        logger.info("[DISCORD-FRIENDS] Shut down cleanly.")

    # ==================== PERSISTENCE (ATOMIC JSON) ====================

    def _load_persistent_data(self) -> None:
        if not self._data_path.exists():
            return
        try:
            raw = json.loads(self._data_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                with self._lock:
                    if isinstance(raw.get("user_houses"), dict):
                        self._user_houses = {str(k): str(v) for k, v in raw["user_houses"].items()}
                    if isinstance(raw.get("scores"), dict):
                        self._scores = dict(raw["scores"])
        except Exception as exc:
            logger.warning(f"[DISCORD-FRIENDS] Could not load persistent data: {exc}")

    def _save_persistent_data_unlocked(self) -> None:
        """Writes house & leaderboard state atomically (must be called under self._lock)."""
        try:
            self._data_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._data_path.with_suffix(".json.tmp")
            payload = {
                "user_houses": dict(self._user_houses),
                "scores": dict(self._scores),
                "updated_at": time.time(),
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(str(tmp), str(self._data_path))
        except Exception as exc:
            logger.warning(f"[DISCORD-FRIENDS] Failed saving persistent data: {exc}")

    # ==================== ITEM 3: SORTING HAT & HOUSE ROLES ====================

    def sync_house_roles(self, roles: List[Dict[str, Any]]) -> Dict[str, str]:
        """Auto-discovers Gryffindor/Slytherin/Ravenclaw/Hufflepuff role IDs from guild roles."""
        if not isinstance(roles, list):
            return {}
        with self._lock:
            for r in roles:
                rid = str(r.get("id") or "")
                rname = str(r.get("name") or "").lower()
                if not rid:
                    continue
                for house_key, info in HOGWARTS_HOUSES.items():
                    if info["role_token"] in rname:
                        self._house_role_ids[house_key] = rid
                        break
            return dict(self._house_role_ids)

    def sort_user_into_house(
        self,
        guild_id: Optional[str],
        user_id: str,
        choice: str = "random",
    ) -> Dict[str, Any]:
        """
        Sorts a user into a Hogwarts house, swaps their guild house role cleanly
        (without touching Founder/Mainframe/Friend roles), and returns the reveal Embed.
        """
        key = (choice or "random").strip().lower()
        if key not in HOGWARTS_HOUSES:
            key = _RNG.choice(list(HOGWARTS_HOUSES.keys()))
            was_random = True
        else:
            was_random = False

        house = HOGWARTS_HOUSES[key]
        uid = str(user_id)

        with self._lock:
            role_map = dict(self._house_role_ids)
        # Lazy sync from Discord API if house roles aren't cached yet
        if guild_id and not role_map and self.adapter and hasattr(self.adapter, "list_guild_roles"):
            fetched = self.adapter.list_guild_roles(str(guild_id))
            if fetched:
                role_map = self.sync_house_roles(fetched)

        assigned_role_id = role_map.get(key, "")
        role_assigned = False
        if guild_id and assigned_role_id and self.adapter:
            # Remove other house roles first so user holds only 1 house
            for other_key, other_rid in role_map.items():
                if other_key != key and other_rid and hasattr(self.adapter, "remove_role"):
                    try:
                        self.adapter.remove_role(str(guild_id), uid, other_rid)
                    except Exception:
                        pass
            if hasattr(self.adapter, "assign_role"):
                role_assigned = bool(self.adapter.assign_role(str(guild_id), uid, assigned_role_id))

        with self._lock:
            self._user_houses[uid] = key
            self._metrics["sorts_completed"] += 1
            self._save_persistent_data_unlocked()

        mode_note = "หมวกคัดสรรอ่านจิตใจของคุณแล้วขอประกาศว่า..." if was_random else "หมวกคัดสรรรับฟังความปรารถนาของคุณแล้วขอประกาศว่า..."
        role_line = (
            f"\nระบบได้มอบยศ <@&{assigned_role_id}> ให้คุณเรียบร้อยแล้วครับ!"
            if role_assigned and assigned_role_id
            else ""
        )

        return {
            "title": f"🪄 หมวกคัดสรรประกาศผล — {house['name']}!",
            "description": (
                f"{mode_note}\n\n"
                f"ยินดีต้อนรับคุณ <@{uid}> เข้าสู่บ้าน **{house['name']}**!\n"
                f"*{house['trait']}*{role_line}"
            ),
            "color": house["color"],
            "footer": {"text": "Hogwarts Sorting Ceremony • S̷A̷N̷I̷O̷R × J.A.R.V.I.S."},
        }

    # ==================== ITEM 4: TRIVIA MINI-GAME & LEADERBOARD ====================

    def create_trivia(self, category: str = "all") -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Creates a new interactive A/B/C/D Trivia question Embed + Buttons."""
        cat = (category or "all").strip().lower()
        if cat not in TRIVIA_CATEGORY_NAMES:
            cat = "all"

        pool = [q for q in TRIVIA_BANK if cat == "all" or q["category"] == cat]
        chosen = _RNG.choice(pool or TRIVIA_BANK)
        tid = uuid.uuid4().hex[:8]
        session = {
            "id": tid,
            "category": cat,
            "item_category": chosen["category"],
            "q": chosen["q"],
            "choices": list(chosen["choices"]),
            "answer": int(chosen["answer"]),
            "explain": chosen["explain"],
            "solved": False,
            "winner_id": None,
            "attempted_users": set(),
            "created_at": time.time(),
        }
        with self._lock:
            self._trivias[tid] = session
            self._prune_dict(self._trivias)
            self._metrics["trivias_started"] += 1
            embed = self._render_trivia_embed_unlocked(session)
            components = self._build_trivia_components_unlocked(session)
        return embed, components

    def handle_trivia_answer(
        self,
        trivia_id: str,
        user_id: str,
        username: str,
        choice_idx: int,
    ) -> Dict[str, Any]:
        """
        Evaluates a user's button click on a Trivia card.
        Returns dict with keys: status ('correct'|'wrong'|'already_answered'|'already_solved'|'expired'),
        embed, components, message.
        """
        uid = str(user_id)
        uname = re.sub(r"[\r\n`]", "", str(username or "ผู้เล่น"))[:40]
        with self._lock:
            session = self._trivias.get(trivia_id)
            if not session:
                return {"status": "expired", "message": "⏳ ข้อคำถามนี้หมดอายุแล้วครับ ลองเปิดข้อใหม่ด้วย `/trivia` นะครับ"}
            if session["solved"]:
                return {"status": "already_solved", "message": "⚡ ข้อนี้มีผู้ตอบถูกปิดคดีไปแล้วครับ กดปุ่ม **🎯 ข้อถัดไป** ได้เลย!"}
            if uid in session["attempted_users"]:
                return {"status": "already_answered", "message": "⏳ คุณตอบข้อนี้ไปแล้วครับ รอเพื่อนคนอื่นลองทายหรือกดเปิดข้อใหม่นะครับ"}

            session["attempted_users"].add(uid)
            if choice_idx == session["answer"]:
                session["solved"] = True
                session["winner_id"] = uid
                entry = self._scores.setdefault(uid, {"name": uname, "points": 0, "correct": 0})
                entry["name"] = uname
                entry["points"] = int(entry.get("points", 0)) + 10
                entry["correct"] = int(entry.get("correct", 0)) + 1
                self._metrics["trivias_solved"] += 1
                self._save_persistent_data_unlocked()
                return {
                    "status": "correct",
                    "embed": self._render_trivia_embed_unlocked(session),
                    "components": self._build_trivia_components_unlocked(session),
                    "points": entry["points"],
                }

            return {
                "status": "wrong",
                "message": f"❌ ตัวเลือก **{CHOICE_LABELS[choice_idx]}** ยังไม่ใช่คำตอบที่ถูกครับคุณ {uname} — ให้เพื่อนคนอื่นลองชิงแต้มต่อได้เลย!",
            }

    def _render_trivia_embed_unlocked(self, session: Dict[str, Any]) -> Dict[str, Any]:
        cat_label = TRIVIA_CATEGORY_NAMES.get(session["item_category"], "🌌 Trivia")
        choice_lines = []
        for idx, text in enumerate(session["choices"]):
            mark = ""
            if session["solved"] and idx == session["answer"]:
                mark = "  ✅ **(คำตอบที่ถูก!)**"
            choice_lines.append(f"**{CHOICE_LABELS[idx]}.** {text}{mark}")

        desc = f"### {session['q']}\n\n" + "\n".join(choice_lines)
        if session["solved"]:
            winner_id = session["winner_id"]
            pts = self._scores.get(winner_id, {}).get("points", 10)
            desc += (
                f"\n\n🎉 **ปิดคดีสำเร็จ!** คุณ <@{winner_id}> ตอบถูกคนแรก รับ **+10 แต้ม** (สะสม `{pts}` แต้ม)\n"
                f"💡 *เฉลย:* {session['explain']}"
            )
            color = COLOR_PICK
            footer = f"{cat_label} • กด '🎯 ข้อถัดไป' เพื่อลุยต่อได้เลย!"
        else:
            color = COLOR_TRIVIA
            footer = f"{cat_label} • ตอบถูกคนแรกรับ +10 แต้ม (ตอบได้คนละ 1 ครั้งต่อข้อ)"

        return {
            "title": "🧠 J.A.R.V.I.S. Trivia Challenge",
            "description": desc,
            "color": color,
            "footer": {"text": footer},
        }

    def _build_trivia_components_unlocked(self, session: Dict[str, Any]) -> List[Dict[str, Any]]:
        if session["solved"]:
            return [
                {
                    "type": 1,
                    "components": [
                        {
                            "type": 2,
                            "style": 3,
                            "label": "🎯 ข้อถัดไป",
                            "custom_id": f"jarvis:trivia_next:{session['category']}",
                        },
                        {
                            "type": 2,
                            "style": 2,
                            "label": "🏆 ดูอันดับคะแนน",
                            "custom_id": "jarvis:leaderboard",
                        },
                    ],
                }
            ]

        buttons = [
            {
                "type": 2,
                "style": 1,
                "label": CHOICE_LABELS[idx],
                "custom_id": f"jarvis:trivia:{session['id']}:{idx}",
            }
            for idx in range(len(session["choices"]))
        ]
        buttons.append(
            {
                "type": 2,
                "style": 2,
                "label": "🏆 อันดับ",
                "custom_id": "jarvis:leaderboard",
            }
        )
        return [{"type": 1, "components": buttons}]

    def build_leaderboard_embed(self, limit: int = 10) -> Dict[str, Any]:
        """Builds Top-N Trivia Leaderboard Embed with Hogwarts House badges."""
        with self._lock:
            ranked = sorted(
                self._scores.items(),
                key=lambda kv: (int(kv[1].get("points", 0)), int(kv[1].get("correct", 0))),
                reverse=True,
            )[:limit]
            houses = dict(self._user_houses)

        if not ranked:
            return {
                "title": "🏆 S̷A̷N̷I̷O̷R Trivia Leaderboard",
                "description": "ยังไม่มีผู้ทำคะแนนในตอนนี้ครับ! ลองเริ่มเล่นเกมแรกด้วยคำสั่ง `/trivia` ได้เลย",
                "color": COLOR_GOLD,
                "footer": {"text": "J.A.R.V.I.S. Hall of Fame"},
            }

        medals = ("🥇", "🥈", "🥉")
        lines: List[str] = []
        for rank_idx, (uid, info) in enumerate(ranked):
            badge = medals[rank_idx] if rank_idx < 3 else f"`#{rank_idx + 1}`"
            house_key = houses.get(uid)
            house_emoji = HOGWARTS_HOUSES[house_key]["emoji"] if house_key in HOGWARTS_HOUSES else ""
            lines.append(
                f"{badge} {house_emoji} <@{uid}> — **{info.get('points', 0):,} แต้ม** "
                f"(ตอบถูก {info.get('correct', 0)} ข้อ)"
            )

        return {
            "title": "🏆 S̷A̷N̷I̷O̷R Trivia Leaderboard",
            "description": "\n".join(lines),
            "color": COLOR_GOLD,
            "footer": {"text": "พิมพ์ /trivia เพื่อชิงอันดับ 1 ของเซิร์ฟเวอร์!"},
        }

    # ==================== FEATURE A: PARTY RSVP & PICKER ====================

    def _prune_dict(self, store: Dict[str, Dict[str, Any]]) -> None:
        """Removes oldest entries when exceeding _max_records (must be called under self._lock)."""
        if len(store) <= self._max_records:
            return
        ordered = sorted(store.items(), key=lambda kv: kv[1].get("created_at", 0.0))
        for old_key, _ in ordered[: len(store) - self._max_records]:
            store.pop(old_key, None)

    def create_party(
        self,
        game: str,
        host_id: str,
        time_str: str = "คืนนี้",
        note: str = "",
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Creates a new party RSVP card with the host auto-joined."""
        pid = uuid.uuid4().hex[:8]
        party = {
            "id": pid,
            "game": (game or "เล่นเกม").strip()[:100],
            "time": (time_str or "คืนนี้").strip()[:60],
            "note": (note or "").strip()[:300],
            "host_id": str(host_id),
            "join": [str(host_id)] if host_id else [],
            "maybe": [],
            "leave": [],
            "created_at": time.time(),
        }
        with self._lock:
            self._parties[pid] = party
            self._prune_dict(self._parties)
            self._metrics["parties_created"] += 1
            embed = self._render_party_embed_unlocked(party)
            components = self._build_party_components(pid)
        return embed, components

    def handle_party_rsvp(
        self,
        party_id: str,
        user_id: str,
        bucket: str,
    ) -> Optional[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
        """Updates a user's RSVP status cleanly (toggles off if clicking same bucket twice)."""
        if bucket not in ("join", "maybe", "leave"):
            return None
        uid = str(user_id)
        with self._lock:
            party = self._parties.get(party_id)
            if not party:
                return None
            already_in_target = uid in party[bucket]
            for b in ("join", "maybe", "leave"):
                if uid in party[b]:
                    party[b].remove(uid)
            if not already_in_target:
                party[bucket].append(uid)
            self._metrics["party_rsvps"] += 1
            embed = self._render_party_embed_unlocked(party)
            components = self._build_party_components(party_id)
        return embed, components

    def _render_party_embed_unlocked(self, party: Dict[str, Any]) -> Dict[str, Any]:
        join_list = party["join"]
        maybe_list = party["maybe"]
        leave_list = party["leave"]

        def _fmt(uids: List[str]) -> str:
            return "\n".join(f"• <@{u}>" for u in uids) if uids else "_(ยังไม่มี)_"

        desc = f"⏰ **เวลานัด:** `{party['time']}`\n👑 **คนตั้งตี้:** <@{party['host_id']}>"
        if party["note"]:
            desc += f"\n📝 **หมายเหตุ:** {party['note']}"

        return {
            "title": f"🎮 นัดตี้เล่นเกม: {party['game']}",
            "description": desc,
            "color": COLOR_PARTY,
            "fields": [
                {"name": f"✅ ไปด้วย ({len(join_list)})", "value": _fmt(join_list), "inline": True},
                {"name": f"⏳ ตามไป ({len(maybe_list)})", "value": _fmt(maybe_list), "inline": True},
                {"name": f"❌ ติดธุระ ({len(leave_list)})", "value": _fmt(leave_list), "inline": True},
            ],
            "footer": {"text": f"Party ID: {party['id']} • กดปุ่มด้านล่างเพื่อลงชื่อ (กดซ้ำเพื่อยกเลิก)"},
        }

    def _build_party_components(self, party_id: str) -> List[Dict[str, Any]]:
        return [
            {
                "type": 1,
                "components": [
                    {
                        "type": 2,
                        "style": 3,
                        "label": "✅ ไปด้วย",
                        "custom_id": f"jarvis:party:{party_id}:join",
                    },
                    {
                        "type": 2,
                        "style": 1,
                        "label": "⏳ ตามไป",
                        "custom_id": f"jarvis:party:{party_id}:maybe",
                    },
                    {
                        "type": 2,
                        "style": 2,
                        "label": "❌ ติดธุระ",
                        "custom_id": f"jarvis:party:{party_id}:leave",
                    },
                ],
            }
        ]

    def run_pick(self, items_raw: str, mode: str = "one") -> Dict[str, Any]:
        with self._lock:
            self._metrics["picks_run"] += 1
        return build_pick_embed(items_raw, mode=mode)

    # ==================== FEATURE B: QUICK POLLS ====================

    def create_poll(
        self,
        question: str,
        options_raw: str,
        author_id: str,
    ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str]:
        """Creates a live button-driven poll (2-5 options). Returns (embed, components, error_msg)."""
        options = parse_csv_items(options_raw, max_items=5)
        if len(options) < 2:
            return None, [], "กรุณาใส่ตัวเลือกอย่างน้อย 2 ข้อคั่นด้วย `,` หรือ `|` ครับ (สูงสุด 5 ตัวเลือก)"

        poll_id = uuid.uuid4().hex[:8]
        poll = {
            "id": poll_id,
            "question": (question or "โหวตด่วน").strip()[:200],
            "author_id": str(author_id),
            "options": options,
            "votes": {},  # user_id -> option_index
            "created_at": time.time(),
        }
        with self._lock:
            self._polls[poll_id] = poll
            self._prune_dict(self._polls)
            self._metrics["polls_created"] += 1
            embed = self._render_poll_embed_unlocked(poll)
            components = self._build_poll_components_unlocked(poll)
        return embed, components, ""

    def handle_poll_vote(
        self,
        poll_id: str,
        user_id: str,
        option_idx: int,
    ) -> Optional[Tuple[Dict[str, Any], List[Dict[str, Any]]]]:
        """Records or toggles a user's vote on a poll and returns updated (embed, components)."""
        uid = str(user_id)
        with self._lock:
            poll = self._polls.get(poll_id)
            if not poll or option_idx < 0 or option_idx >= len(poll["options"]):
                return None
            if poll["votes"].get(uid) == option_idx:
                poll["votes"].pop(uid, None)
            else:
                poll["votes"][uid] = option_idx
            self._metrics["poll_votes"] += 1
            embed = self._render_poll_embed_unlocked(poll)
            components = self._build_poll_components_unlocked(poll)
        return embed, components

    def _render_poll_embed_unlocked(self, poll: Dict[str, Any]) -> Dict[str, Any]:
        votes: Dict[str, int] = poll["votes"]
        total = len(votes)
        counts = [0] * len(poll["options"])
        for idx in votes.values():
            if 0 <= idx < len(counts):
                counts[idx] += 1

        lines: List[str] = []
        for idx, opt in enumerate(poll["options"]):
            cnt = counts[idx]
            pct = int(round((cnt / total) * 100)) if total > 0 else 0
            bar = _progress_bar(pct)
            lines.append(f"{POLL_NUM_EMOJIS[idx]} **{opt}**\n`{bar}` **{pct}%** ({cnt} โหวต)")

        return {
            "title": f"📊 โพลด่วน: {poll['question']}",
            "description": "\n\n".join(lines),
            "color": COLOR_POLL,
            "footer": {
                "text": f"รวมทั้งหมด {total} โหวต • Poll ID: {poll['id']} (กดปุ่มเดิมซ้ำเพื่อถอนโหวต)"
            },
        }

    def _build_poll_components_unlocked(self, poll: Dict[str, Any]) -> List[Dict[str, Any]]:
        buttons: List[Dict[str, Any]] = []
        for idx, opt in enumerate(poll["options"]):
            label = f"{idx + 1}. {opt}"
            if len(label) > 75:
                label = label[:72] + "..."
            buttons.append(
                {
                    "type": 2,
                    "style": 1,
                    "label": label,
                    "custom_id": f"jarvis:poll:{poll['id']}:{idx}",
                }
            )
        return [{"type": 1, "components": buttons}]

    # ==================== FEATURE C: FRIEND SAFE-CHAT MODE ====================

    def _check_and_consume_friend_quota(self, user_id: str, now_ts: Optional[float] = None) -> Tuple[bool, str]:
        """Enforces per-user cooldown and global daily friend chat quota safely."""
        now = now_ts if now_ts is not None else time.time()
        today = datetime.date.today().isoformat()
        uid = str(user_id)

        with self._lock:
            if today != self._quota_date:
                self._quota_date = today
                self._quota_used_today = 0

            if self._quota_used_today >= self._daily_limit:
                self._metrics["friend_chats_rate_limited"] += 1
                return (
                    False,
                    f"⏳ โควต้าแชทโหมดเพื่อนวันนี้ครบ {self._daily_limit} ครั้งแล้วครับ ไว้มาคุยกันใหม่พรุ่งนี้นะครับ!",
                )

            last_ts = self._user_last_chat_ts.get(uid, 0.0)
            elapsed = now - last_ts
            if self._cooldown_sec > 0 and elapsed < self._cooldown_sec:
                wait_sec = max(1, int(round(self._cooldown_sec - elapsed)))
                self._metrics["friend_chats_rate_limited"] += 1
                return (
                    False,
                    f"⏳ ใจเย็นนิดนึงนะครับ ขอพักหายใจอีก {wait_sec} วินาทีแล้วค่อยถามต่อได้ครับ",
                )

            self._user_last_chat_ts[uid] = now
            self._quota_used_today += 1
            return True, ""

    def generate_friend_reply(
        self,
        channel_id: str,
        user_id: str,
        username: str,
        user_text: str,
        now_ts: Optional[float] = None,
    ) -> Tuple[str, bool]:
        """
        Generates a strictly isolated, zero-tool chat reply for a friend.
        Returns (reply_text, was_llm_called).
        """
        allowed, limit_msg = self._check_and_consume_friend_quota(user_id, now_ts=now_ts)
        if not allowed:
            return limit_msg, False

        clean_name = re.sub(r"[\r\n`]", "", str(username or "เพื่อน"))[:40]
        clean_prompt = (user_text or "").strip()[:1000]
        if not clean_prompt:
            return f"สวัสดีครับคุณ {clean_name} มีอะไรให้ผมช่วยไหมครับ?", False

        with self._lock:
            hist = list(self._friend_history.get(channel_id, []))

        messages: List[Dict[str, str]] = [{"role": "system", "content": FRIEND_SAFE_SYSTEM_PROMPT}]
        for turn in hist:
            messages.append({"role": "user", "content": turn["user"]})
            messages.append({"role": "assistant", "content": turn["assistant"]})
        messages.append({"role": "user", "content": f"[คุณ {clean_name}]: {clean_prompt}"})

        reply = (self._safe_llm_fn(messages) or "").strip()
        if not reply:
            reply = f"รับทราบครับคุณ {clean_name} ตอนนี้ผมยังคิดคำตอบไม่ออก ลองถามใหม่อีกทีนะครับ"

        with self._lock:
            buf = self._friend_history.setdefault(channel_id, deque(maxlen=4))
            buf.append({"user": f"[คุณ {clean_name}]: {clean_prompt[:300]}", "assistant": reply[:400]})
            self._metrics["friend_chats_replied"] += 1

        return reply, True
