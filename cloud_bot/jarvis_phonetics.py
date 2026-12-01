"""
J.A.R.V.I.S. Thai Phonetic Dictionary & Prosody Helper (Standalone)
====================================================================
Extracted from C:\\JARVIS\\modules\\local_engine.py for portable cloud/voice use.
Covers Tech, AI, Coding, Hardware, Gaming, Smart Home, Sci-Fi, Thai music
artists, and musical chords, with a pre-compiled module-level regex.
"""

from __future__ import annotations

import re
from typing import Dict

PHONETIC_REPLACEMENTS: Dict[str, str] = {
    # --- Numbers & Symbols ---
    "144hz": "หนึ่งร้อยสี่สิบสี่เฮิรตซ์", "240hz": "สองร้อยสี่สิบเฮิรตซ์",

    # --- A ---
    "acceleration": "แอกเซลเลอเรชัน", "accept": "แอ็กเซปต์", "accepted": "แอ็กเซปเต็ด",
    "access": "แอ็กเซส", "access point": "แอคเซสพอยต์", "accordion": "แอคคอร์เดียน",
    "account": "แอคเคานต์", "ace": "เอซ", "action": "แอ็กชัน",
    "activate": "แอคติเวต", "activating": "แอคติเวตติ้ง", "activity": "แอกทิวิตี",
    "actuator": "แอกทูเอเตอร์", "ad": "แอด", "add": "แอด",
    "address": "แอดเดรส", "admin": "แอดมิน", "administrator": "แอดมินิสเตรเตอร์",
    "aether": "อีเทอร์", "afk": "เอเอฟเค", "agent": "เอเจนต์",
    "agentic": "เอเจนติก", "agents": "เอเจนต์", "agile": "เอไจล์", "agoda": "อโกด้า",
    "agree": "อะกรี", "ai": "เอไอ", "aim": "เอม",
    "airbnb": "แอร์บีเอ็นบี", "airpods": "แอร์พอดส์", "airtag": "แอร์แท็ก",
    "alarm": "อะลาร์ม", "alert": "อะเลิร์ต", "algorithm": "อัลกอริทึม",
    "allow": "อะลาว", "almond": "อะเมิ่น", "alpha": "อัลฟ่า", "alt": "อัลต์",
    "alter": "อัลเทอร์", "always": "ออลเวย์ส", "amazon": "แอมะซอน",
    "amazon alexa": "แอมะซอนอเล็กซ่า", "amd": "เอเอ็มดี", "analysis": "อะนาลิซิส",
    "analyzing": "อะนาไลซิง", "android": "แอนดรอยด์", "angular": "แองกูลาร์",
    "animation": "แอนิเมชัน", "ansible": "แอนซิเบิล", "apache": "อาปาเช่",
    "apex": "เอเปกส์", "apex legends": "เอเปกส์เลเจนดส์", "api": "เอพีไอ",
    "app": "แอป", "apple": "แอปเปิล", "apple homekit": "แอปเปิลโฮมคิต",
    "apple music": "แอปเปิลมิวสิก", "apple vision pro": "แอปเปิลวิชันโปร", "apple watch": "แอปเปิลวอตช์",
    "application": "แอปพลิเคชัน", "approve": "แอพพรูฟ", "ar": "เออาร์",
    "arc": "อาร์ค", "arc reactor": "อาร์ครีแอ็กเตอร์", "arc reactor core": "อาร์ครีแอ็กเตอร์คอร์",
    "architecture": "อาร์คิเทคเจอร์", "archive": "อาร์ไคฟ์", "arduino": "อาร์ดูอิโน",
    "argument": "อาร์กิวเมนต์", "arguments": "อาร์กิวเมนต์", "armor": "อาร์เมอร์",
    "array": "อาร์เรย์", "article": "อาร์ทิเคิล", "artificial intelligence": "อาร์ติฟิเชียลอินเทลลิเจนซ์",
    "ascii": "แอสกี", "aside": "อะไซด์", "ask": "อาสก์", "assert": "แอสเสิร์ต",
    "assign": "แอสไซน์", "async": "อะซิงก์", "asynchronous": "อะซิงโครนัส",
    "attribute": "แอตทริบิวต์", "attributes": "แอตทริบิวต์", "audio": "ออดิโอ",
    "auth0": "ออธซีโร่", "authentic": "ออเทนติค", "authenticate": "ออเทนทิเคต",
    "authentication": "ออเทนติเคชั่น", "authorization": "ออธอไรเซชัน", "authorize": "ออทอไรซ์",
    "auto": "ออโต้", "automatic": "ออโตเมติค", "automation": "ออโตเมชั่น",
    "autonomous agent": "ออโตโนมัสเอเจนต์", "avengers": "อเวนเจอร์ส", "avg": "แอฟเวอเรจ",
    "await": "อะเวต", "aws": "เอดับเบิลยูเอส", "azure": "อาชัวร์",

    # --- B ---
    "backend": "แบ็กเอนด์", "background": "แบ็คกราวด์", "backlog": "แบ็กล็อก",
    "backup": "แบ็คอัพ", "backward": "แบ็คเวิร์ด", "bad": "แบด",
    "bad gateway": "แบดเกตเวย์", "bad request": "แบดรีเควสต์", "badge": "แบดจ์",
    "ban": "แบน", "bandwidth": "แบนด์วิดท์", "banner": "แบนเนอร์",
    "barcode": "บาร์โค้ด", "barge-in": "บาร์จอิน", "barn door protocol": "บาร์นดอร์โปรโตคอล", "base64": "เบสซิกซ์ตี้โฟร์",
    "bash": "แบช", "battery": "แบตเตอรี่", "battle royale": "แบทเทิลรอยัล",
    "benchmark": "เบนช์มาร์ก", "best": "เบสต์", "beta": "เบต้า",
    "better": "เบ็ตเทอร์", "bias": "ไบแอส", "binary": "ไบนารี",
    "bios": "ไบออส", "bitbucket": "บิตบักเก็ต", "blend": "เบลนด์",
    "block": "บล็อก", "blocking": "บล็อกกิง", "blue screen": "บลูสกรีน",
    "blue team": "บลูทีม", "bluetooth": "บลูทูธ", "board": "บอร์ด",
    "body": "บอดี้", "boolean": "บูลีน", "boost": "บูสท์",
    "bootstrap": "บูตสแตรป", "border": "บอร์เดอร์", "bottom": "บอตทอม",
    "box": "บ็อกซ์", "branch": "แบรนช์", "break": "เบรก",
    "browser": "เบราว์เซอร์", "brute force": "บรูทฟอร์ซ", "bsod": "บีเอสโอดี",
    "bucket": "บักเก็ต", "buff": "บัฟ", "buffer overflow": "บัฟเฟอร์โอเวอร์โฟลว์",
    "bug": "บั๊ก", "build": "บิลด์", "bun": "บัน",
    "business": "บิสซิเนส", "button": "บัตทอน",

    # --- C ---
    "c": "ซี", "c#": "ซีชาร์ป", "c++": "ซีพลัสพลัส",
    "cable": "เคเบิล", "cache": "แคช", "caddy": "แคดดี",
    "calendar": "แคเลนดาร์", "call": "คอล", "call of duty": "คอลออฟดิวตี้",
    "callback": "คอลแบ็ก", "camera": "กล้อง", "cancel": "แคนเซิล",
    "canvas": "แคนวาส", "capacity": "คาพาซิตี", "carousel": "คารูเซล",
    "carry": "แครี่", "case": "เคส", "catch": "แคช",
    "category": "แคทิกอรี", "cause": "คอส", "center": "เซ็นเตอร์",
    "certificate": "เซอร์ทิฟิเคต", "championship": "แชมเปียนชิป", "charge": "ชาร์จ",
    "charging": "ชาร์จจิ้ง", "chat": "แชท", "chatbot": "แชตบอต",
    "chatgpt": "แชตจีพีที", "check": "เช็ค", "checkbox": "เช็กบ็อกซ์",
    "chipset": "ชิปเซ็ต", "chromadb": "โครมาดีบี", "chrome": "โครม",
    "ci/cd": "ซีไอซีดี", "class": "คลาส", "classes": "คลาส",
    "claude": "คล็อด", "claude 3": "คล็อดสาม", "claude 3 haiku": "คล็อดสามไฮกุ",
    "claude 3 opus": "คล็อดสามโอปุส", "claude 3.5 sonnet": "คล็อดสามจุดห้าซอนเนต", "clean slate protocol": "คลีนสเลตโปรโตคอล",
    "clear": "เคลียร์", "clerk": "เคลิร์ก", "click": "คลิก",
    "client": "ไคลเอนต์", "clock": "คล็อก", "close": "โคลส",
    "clothes": "โคลธส์", "closure": "โคลสเชอร์", "cloud": "คลาวด์", "cloudflare": "คลาวด์แฟลร์",
    "cluster": "คลัสเตอร์", "clutch": "คลัตช์", "cmd": "ซีเอ็มดี",
    "co-op": "โคออป", "code": "โค้ด", "color": "คัลเลอร์",
    "column": "คอลัมน์", "com port": "คอมพอร์ต", "command": "คอมมานด์",
    "command line": "คอมมานด์ไลน์", "command prompt": "คอมมานด์พรอมต์", "comment": "คอมเมนต์",
    "commit": "คอมมิต", "company": "คอมพานี", "compile": "คอมไพล์",
    "compile time": "คอมไพล์ไทม์", "compiler": "คอมไพเลอร์", "complete": "คอมพลีท",
    "component": "คอมโพเนนต์", "compose": "คอมโพส", "compress": "คอมเพรส",
    "compute": "คอมพิวต์", "computer": "คอมพิวเตอร์", "computer vision": "คอมพิวเตอร์วิชัน",
    "concept": "คอนเซปต์", "concurrency": "คอนเคอเรนซี", "conda": "คอนดา",
    "condition": "คอนดิชัน", "conference": "คอนเฟอเรนซ์", "config": "คอนฟิก",
    "configmap": "คอนฟิกแมป", "configuration": "คอนฟิกกิวเรชัน", "configure": "คอนฟิกเกอร์",
    "confirm": "คอนเฟิร์ม", "conflict": "คอนฟลิกต์", "connect": "คอนเนค",
    "connected": "คอนเนคเต็ด", "connection": "คอนเนคชั่น", "constants": "คอนสแตนต์",
    "container": "คอนเทนเนอร์", "context": "คอนเท็กซ์", "context window": "คอนเทกซ์วินโดว์",
    "continue": "คอนทินิว", "continuous deployment": "คอนทินิวอัสดีพลอยเมนต์", "continuous integration": "คอนทินิวอัสอินทิเกรชัน",
    "control": "คอนโทรล", "controller": "คอนโทรลเลอร์", "cookie": "คุกกี้",
    "cookies": "คุกกี้", "cooldown": "คูลดาวน์", "cooler": "คูลเลอร์",
    "cooling": "คูลลิง", "coordinate": "โคออร์ดิเนต", "copy": "ก็อปปี้",
    "cors": "คอร์ส", "count": "เคานต์", "counter strike": "เคาน์เตอร์สไตรก์",
    "cpu": "ซีพียู", "crash": "แครช", "create": "ครีเอต",
    "created": "ครีเอตเต็ด", "credential": "ครีเดนเชียล", "critical": "คริติคอล",
    "cross join": "ครอสจอยน์", "cross site scripting": "ครอสไซต์สคริปติง", "cryptography": "คริปโตกราฟี",
    "css": "ซีเอสเอส", "csv": "ซีเอสวี", "cupboard": "เคอะเบิด", "current": "เคอร์เรนต์",
    "cut": "คัต", "cyberpunk": "ไซเบอร์พังก์", "cyberpunk 2077": "ไซเบอร์พังก์สองศูนย์เจ็ดเจ็ด",
    "cybersecurity": "ไซเบอร์ซีเคียวริตี้",

    # --- D ---
    "dall-e": "ดอลลี่", "dall-e 3": "ดอลลี่ทรี", "danger": "แดนเจอร์",
    "dart": "ดาร์ต", "data": "เดต้า", "database": "ดาต้าเบส",
    "datadog": "ดาต้าด็อก", "dataset": "ดาต้าเซ็ต", "date": "เดต",
    "day": "เดย์", "deactivate": "ดีแอคติเวต", "deafen": "เดฟเฟน",
    "debt": "เด็ท", "debug": "ดีบัก", "debugger": "ดีบักเกอร์", "decline": "ดีไคลน์",
    "decode": "ดีโค้ด", "decoder": "ดีโค้ดเดอร์", "decrypt": "ดีคริปต์", "decryption": "ดีคริปชัน",
    "decryptor": "ดีคริปเตอร์", "deep": "ดีป", "deep learning": "ดีปเลิร์นนิง",
    "deepseek": "ดีพซีค", "deepseek r1": "ดีพซีคอาร์วัน", "deepseek v3": "ดีพซีควีสาม",
    "default": "ดีฟอลต์", "defense system": "ดีเฟนส์ซิสเต็ม", "delete": "ดีลีต",
    "deno": "ดีโน่", "deny": "ดีนาย", "dependency": "ดีเพนเดนซี่",
    "deploy": "ดีพลอย", "deployment": "ดีพลอยเมนต์", "desert": "เดสเสิร์ท",
    "deserialize": "ดีซีเรียลไลซ์", "design": "ดีไซน์", "dessert": "ดิสเซิร์ท",
    "desktop": "เดสก์ท็อป", "detect": "ดีเทค",
    "detected": "ดีเทคเต็ด", "developer": "ดีเวลลอปเปอร์", "development": "ดีเวลลอปเมนต์",
    "device": "ดีไวซ์", "diablo": "ดิอาโบล", "diagnostic": "ไดแอกนอสติก",
    "dialog": "ไดอะล็อก", "dictionary": "ดิกชันนารี", "dimension": "ไดเมนชัน",
    "directory": "ไดเรกทอรี", "disagree": "ดิสอะกรี", "disconnect": "ดิสคอนเนค",
    "discord": "ดิสคอร์ด", "disk": "ดิสก์", "dislike": "ดิสไลก์",
    "disney plus": "ดิสนีย์พลัส", "disney+": "ดิสนีย์พลัส", "display": "ดิสเพลย์",
    "displayport": "ดิสเพลย์พอร์ต", "django": "จังโก้", "dlss": "ดีแอลเอสเอส",
    "dlss 3": "ดีแอลเอสเอสทรี", "dns": "ดีเอ็นเอส", "docker": "ด็อกเกอร์",
    "dockerfile": "ด็อกเกอร์ไฟล์", "domain": "โดเมน", "done": "ดัน",
    "dota": "โดต้า", "dota 2": "โดต้าทู", "downgrade": "ดาวน์เกรด",
    "download": "ดาวน์โหลด", "downtime": "ดาวน์ไทม์", "dps": "ดีพีเอส",
    "drag": "แดรก", "driver": "ไดรเวอร์", "drivers": "ไดรเวอร์",
    "drone": "โดรน", "drop": "ดรอป", "dropdown": "ดรอปดาวน์",
    "dynamic": "ไดนามิก", "dynamic island": "ไดนามิกไอแลนด์", "dynamic island hud": "ไดนามิกไอแลนด์ฮัด",

    # --- E ---
    "e-sports": "อี-สปอร์ต", "earphone": "เอียร์โฟน", "ec2": "อีซีทู",
    "edge": "เอดจ์", "edit": "อีดิต", "editor": "เอดิเตอร์",
    "effect": "เอฟเฟกต์", "elasticsearch": "อีลาสติกเสิร์ช", "elden ring": "เอลเดนริง",
    "elevenlabs": "อิเลเวนแล็บส์", "else": "เอลส์", "email": "อีเมล",
    "embedding": "เอมเบดดิง", "escape": "อิสเคป", "embeddings": "เอมเบดดิงส์", "empty": "เอมป์ตี",
    "encode": "เอนโค้ด", "encoder": "เอนโค้ดเดอร์", "encrypt": "เอ็นคริปท์", "encryption": "เอ็นคริปชั่น",
    "endpoint": "เอนด์พอยต์", "energy": "เอนเนอร์จี", "enter": "เอนเทอร์",
    "enterprise": "เอนเทอร์ไพรซ์", "environment": "เอนไวรอนเมนต์", "environment variable": "เอนไวรอนเมนต์แวเรียเบิล",
    "epic": "อีปิก", "epoch": "เอพ็อก", "error": "เออ-เร่อ",
    "esp32": "อีเอสพีสามสอง", "esp8266": "อีเอสพีแปดสองหกหก", "esports": "อีสปอร์ต",
    "ethernet": "อีเธอร์เน็ต", "evaluate": "อีแวลูเอต", "event": "อีเวนต์",
    "event bus": "อีเวนต์บัส", "event-driven": "อีเวนต์ดริฟเวน", "exceeded": "เอ็กซีดเด็ด",
    "except": "เอ็กเซปต์", "exception": "เอ็กเซปชัน", "execute": "เอ็กซีคิวต์",
    "execution": "เอ็กซีคิวชัน", "exit": "เอ็กซิต", "export": "เอกซ์พอร์ต",
    "express": "เอ็กซ์เพรส", "expression": "เอกซ์เพรสชัน", "extension": "เอกซ์เทนชัน",
    "extract": "เอกซ์แทรกต์", "extranet": "เอกซ์ทราเน็ต", "eye of agamotto": "อายออฟอกาม็อตโต้",

    # --- F ---
    "face recognition": "เฟสเรกคอกนิชัน", "facebook": "เฟซบุ๊ก", "fact": "แฟกต์",
    "failed": "เฟล", "false": "ฟอลส์", "fastapi": "ฟาสต์เอพีไอ",
    "fatigue": "ฟาทีก", "favicon": "แฟฟวิคอน", "feature": "ฟีเจอร์",
    "fetch": "เฟตช์", "few-shot": "ฟิวช็อต", "fiber optic": "ไฟเบอร์ออปติก", "field": "ฟิลด์",
    "file": "ไฟล์", "filter": "ฟิลเตอร์", "final": "ไฟนอล",
    "final fantasy": "ไฟนอลแฟนตาซี", "finally": "ไฟนอลลี", "find": "ไฟนด์",
    "fine-tuning": "ไฟน์ทูนนิง", "finetuning": "ไฟน์ทูนนิ่ง", "finished": "ฟินิชด์",
    "firefox": "ไฟร์ฟอกซ์", "firewall": "ไฟร์วอลล์", "first": "เฟิสต์",
    "fix": "ฟิกซ์", "flag": "แฟล็ก", "flask": "ฟลาสค์",
    "flex": "เฟล็กซ์", "float": "โฟลต", "flow": "โฟลว์",
    "flux": "ฟลักซ์", "folder": "โฟลเดอร์", "follow": "ฟอลโลว์",
    "foodpanda": "ฟู้ดแพนด้า", "footer": "ฟุตเตอร์", "forbidden": "ฟอร์บิดเดน",
    "force": "ฟอร์ซ", "foreign key": "ฟอเรนคีย์", "form": "ฟอร์ม",
    "format": "ฟอร์แมต", "formatter": "ฟอร์แมตเตอร์", "fortnite": "ฟอร์ตไนต์",
    "forward": "ฟอร์เวิร์ด", "fps": "เอฟพีเอส", "fragile": "แฟรจไจล์", "frame generation": "เฟรมเจเนอเรชัน",
    "frame rate": "เฟรมเรต", "framework": "เฟรมเวิร์ก", "free fire": "ฟรีไฟร์",
    "freesync": "ฟรีซิงก์", "friday": "ฟรายเดย์", "frontend": "ฟรอนต์เอนด์",
    "fsr": "เอฟเอสอาร์", "full join": "ฟูลจอยน์", "fullstack": "ฟูลสแต็ก",
    "function": "ฟังก์ชัน", "functions": "ฟังก์ชัน", "future": "ฟิวเจอร์",

    # --- G ---
    "g-sync": "จีซิงก์", "galaxy": "กาแล็กซี", "galaxy watch": "กาแล็กซีวอตช์",
    "game": "เกม", "gamer": "เกมเมอร์", "garbage collection": "การ์เบจคอลเลกชัน",
    "gateway": "เกตเวย์", "gateway timeout": "เกตเวย์ไทม์เอาต์", "gcp": "จีซีพี",
    "geforce": "จีฟอร์ซ", "gemini": "เจมินาย", "gemini 1.5 flash": "เจมินายหนึ่งจุดห้าแฟลช",
    "gemini 1.5 pro": "เจมินายหนึ่งจุดห้าโปร", "gemini 2.0 flash": "เจมินายสองจุดศูนย์แฟลช", "gemini 3.1 pro": "เจมินายสามจุดหนึ่งโปร",
    "gemini 3.8 flash": "เจมินายสามจุดแปดแฟลช", "gemma": "เจมม่า", "gemma 2": "เจมม่าสอง",
    "generation": "เจเนอเรชัน", "generative ai": "เจเนอเรทีฟเอไอ", "generator": "เจนเนอเรเตอร์",
    "generics": "เจนเนอริกส์", "genshin impact": "เกนชินอิมแพกต์", "gesture": "เจสเจอร์",
    "get": "เก็ต", "gg": "จีจี", "git": "กิต",
    "github": "กิตฮับ", "github actions": "กิตฮับแอ็กชันส์", "gitlab": "กิตแล็บ",
    "global": "โกลบอล", "global offensive": "โกลบอลออฟเฟนซิฟ", "go": "โก",
    "goal": "โกล", "good": "กู๊ด", "google": "กูเกิล",
    "google home": "กูเกิลโฮม", "gpt": "จีพีที", "gpt-4": "จีพีทีโฟร์",
    "gpt-4o": "จีพีทีโฟร์โอ", "gpt-4o mini": "จีพีทีโฟร์โอมินิ", "gpu": "จีพียู",
    "grab": "แกร็บ", "grade": "เกรด", "gradient": "เกรเดียนต์",
    "gradient descent": "เกรเดียนต์ดีเซนต์", "grafana": "กราฟาน่า", "grammar": "แกรมมาร์",
    "grant": "แกรนต์", "graph": "กราฟ", "graphic": "กราฟิก",
    "graphql": "กราฟคิวแอล", "grep": "เกรป", "grid": "กริด",
    "groq": "โกร็อก", "group": "กรุ๊ป", "group by": "กรุ๊ปบาย",
    "grpc": "จีอาร์พีซี", "gta": "จีทีเอ", "gta 6": "จีทีเอซิกส์",
    "gta v": "จีทีเอไฟฟ์", "gtx": "จีทีเอ็กซ์", "guest": "เกสต์",
    "gz": "จีแซด",

    # --- H ---
    "hallucination": "ฮาลูซิเนชัน", "hallucinations": "ฮาลูซิเนชัน", "handler": "แฮนด์เลอร์",
    "hardware": "ฮาร์ดแวร์", "hash": "แฮช", "hashing": "แฮชชิง",
    "having": "แฮฟวิง", "hbo go": "เอชบีโอโก", "hdd": "เอชดีดี",
    "hdmi": "เอชดีเอ็มไอ", "head": "เฮด", "header": "เฮดเดอร์",
    "headphone": "เฮดโฟน", "headshot": "เฮดช็อต", "healer": "ฮีลเลอร์",
    "health check": "เฮลธ์เช็ก", "heap": "ฮีป", "heavy": "เฮฟวี",
    "hex": "เฮกซ์", "hierarchy": "ไฮเออราร์คี", "high": "ไฮ", "hitbox": "ฮิตบ็อกซ์",
    "hologram": "โฮโลแกรม", "holographic": "โฮโลกราฟิก", "home assistant": "โฮมแอสซิสแตนต์",
    "honkai star rail": "ฮงไกสตาร์เรล", "hono": "โฮโนะ", "host": "โฮสต์",
    "hotfix": "ฮอตฟิกซ์", "hotspot": "ฮอตสปอต", "house party protocol": "เฮาส์ปาร์ตี้โปรโตคอล",
    "html": "เอชทีเอ็มแอล", "http": "เอชทีทีพี", "https": "เอชทีทีพีเอส",
    "hub": "ฮับ", "huggingface": "ฮักกิ้งเฟซ", "hulkbuster": "ฮัลค์บัสเตอร์",
    "humidity": "ฮิวมิดิตี้", "hz": "เฮิรตซ์",

    # --- I ---
    "icon": "ไอคอน", "ide": "ไอดีอี", "idea": "ไอเดีย",
    "if": "อีฟ", "ig": "ไอจี", "image": "อิมเมจ",
    "impact": "อิมแพกต์", "import": "อิมพอร์ต", "index": "อินเด็กซ์",
    "indexeddb": "อินเด็กซ์ดีบี", "inference": "อินเฟอเรนซ์", "info": "อินโฟ",
    "infrastructure": "อินฟราสตรัคเจอร์", "ingress": "อินเกรส", "initialize": "อินิชิอลไลซ์",
    "initializing": "อินิชิอลไลซิ่ง", "inner join": "อินเนอร์จอยน์", "input": "อินพุต",
    "insert": "อินเสิร์ต", "insomnia": "อินซอมเนีย", "instability": "อินสเตบิลิตี้",
    "instagram": "อินสตาแกรม", "install": "อินสตอล", "instances": "อินสแตนซ์",
    "integer": "อินทีเจอร์", "integration": "อินทิเกรชัน", "intel": "อินเทล",
    "interface": "อินเทอร์เฟซ", "interfaces": "อินเทอร์เฟซ", "internal server error": "อินเทอร์นัลเซิร์ฟเวอร์เออร์เรอร์",
    "internet": "อินเทอร์เน็ต", "internet of things": "อินเทอร์เน็ตออฟทิงส์", "interpret": "อินเทอร์พรีต",
    "interpreter": "อินเทอร์พรีเตอร์", "intersect": "อินเทอร์เซกต์", "intranet": "อินทราเน็ต",
    "invalid": "อินแวลิด", "ios": "ไอ-โอ-เอส", "iot": "ไอโอที",
    "ip": "ไอพี", "ipad": "ไอแพด", "iphone": "ไอโฟน",
    "ips": "ไอพีเอส", "iron": "ไอเอิร์น", "iron man": "ไอรอนแมน", "iron spider": "ไอรอนสไปเดอร์",
    "island": "ไอแลนด์", "island hud": "ไอแลนด์ฮัด", "island overlay": "ไอแลนด์โอเวอร์เลย์",
    "issue": "อิชชิว", "iteration": "อิเทอเรชัน", "iterator": "อิตเทอเรเตอร์",

    # --- J ---
    "j.a.r.v.i.s.": "จาร์วิส", "jarvis": "จาร์วิส", "java": "จาวา",
    "javascript": "จาวาสคริปต์", "jenkins": "เจนกินส์", "jewellery": "จิวเวลรี",
    "jewelry": "จิวเวลรี", "jitter": "จิตเตอร์",
    "job": "จ๊อบ", "joox": "จูกซ์", "js": "เจเอส",
    "json": "เจสัน", "jupyter": "จูพيتر", "jwt": "เจดับเบิลยูที",

    # --- K ---
    "k plus": "เคพลัส", "k8s": "เคแปดเอส", "kafka": "คาฟกา",
    "kanban": "คัมบัง", "keras": "เคราส", "kernel": "เคอร์เนล",
    "key": "คีย์", "keyboard": "คีย์บอร์ด", "kibana": "คิบาน่า",
    "kick": "คิก", "kind": "ไคนด์", "knowledge graph": "โนวเลจกราฟ",
    "kotlin": "คอตลิน", "kubernetes": "คูเบอร์เนตีส",

    # --- L ---
    "lag": "แล็ก", "lambda": "แลมบ์ดา", "langchain": "แลงเชน",
    "langgraph": "แลงกราฟ", "language model": "แรงกวิจโมเดล", "laptop": "แล็ปท็อป",
    "large language model": "ลาร์จแรงกวิจโมเดล", "last": "ลาสต์", "latency": "เลเทนซี",
    "later": "เลเทอร์", "latest": "เลเทสต์", "launch": "ลอนช์",
    "layout": "เลย์เอาต์", "lazada": "ลาซาด้า", "league of legends": "ลีกออฟเลเจนดส์",
    "led": "แอลอีดี", "left": "เลฟต์", "left join": "เลฟต์จอยน์",
    "level": "เลเวล", "lexical": "เล็กซิเคิล", "library": "ไลบรารี",
    "light": "ไลท์", "like": "ไลค์", "limit": "ลิมิต",
    "line": "ไลน์", "lineman": "ไลน์แมน", "link": "ลิงก์",
    "linkedin": "ลิงก์อิน", "linter": "ลินเตอร์", "linux": "ลีนุกซ์",
    "liquid cooling": "ลิควิดคูลลิ่ง", "list": "ลิสต์", "listener": "ลิสเซนเนอร์",
    "llama": "ลามะ", "llama 3": "ลามะสาม", "llama 3.1": "ลามะสามจุดหนึ่ง",
    "llama 3.2": "ลามะสามจุดสอง", "llama 3.3": "ลามะสามจุดสาม", "llm": "แอลแอลเอ็ม",
    "load": "โหลด", "load balancer": "โหลดบาลานเซอร์", "loader": "โหลดเดอร์",
    "loading": "โหลดดิง", "local": "โลคอล", "local storage": "โลคอลสตอเรจ",
    "localstorage": "โลคอลสตอเรจ", "location": "โลเคชัน", "lock": "ล็อก",
    "log": "ล็อก", "logic": "ลอจิก", "login": "ล็อกอิน",
    "logo": "โลโก้", "logout": "ล็อกเอาต์", "long": "ลอง",
    "loop": "ลูป", "loss": "ลอส", "low": "โลว์",
    "lucide": "ลูไซด์",

    # --- M ---
    "mac": "แมค", "mac address": "แม็กแอดเดรส", "macbook": "แมคบุ๊ก",
    "machine learning": "แมชชีนเลิร์นนิ่ง", "machine translation": "แมชชีนทรานสเลชัน", "macos": "แมค-โอ-เอส",
    "magsafe": "แม็กเซฟ", "main": "เมน", "mainboard": "เมนบอร์ด",
    "mainframe": "เมนเฟรม", "maintenance": "เมนทิแนนซ์", "man in the middle": "แมนอินเดอะมิดเดิล",
    "manual": "แมนนวล", "map": "แมป", "margin": "มาร์จิน",
    "mark": "มาร์ก", "mark 42": "มาร์กสี่สิบสอง", "mark 50": "มาร์กห้าสิบ",
    "mark 85": "มาร์กแปดสิบห้า", "markdown": "มาร์กดาวน์", "master": "มาสเตอร์",
    "matchmaking": "แมตช์เมกกิ้ง", "material": "แมททีเรียล", "matrix": "เมทริกซ์", "matplotlib": "แมตพลอตลิบ",
    "matter": "แมทเทอร์", "matter protocol": "แมตเทอร์โปรโตคอล", "max": "แมกซ์",
    "mayonnaise": "เมเยอเนส",
    "mediapipe": "มีเดียไปป์", "meeting": "มีตติง", "member": "เมมเบอร์",
    "memcached": "เมมแคชดี", "memory": "เมมโมรี่", "memory leak": "เมมโมรีลีค",
    "menu": "เมนู", "merge": "เมิร์จ", "message": "เมสเสจ",
    "message queue": "เมสเสจคิว", "messenger": "เมสเซนเจอร์", "meta quest": "เมตาเควสต์",
    "method": "เมทอด", "method not allowed": "เมทอดนอตอะลาวด์", "methods": "เมทอด",
    "microcontroller": "ไมโครคอนโทรลเลอร์", "microphone": "ไมโครโฟน", "microsecond": "ไมโครวินาที",
    "microservices": "ไมโครเซอร์วิส", "microsoft": "ไมโครซอฟท์", "middle": "มิดเดิล",
    "middleware": "มิดเดิลแวร์", "midjourney": "มิดเจอร์นีย์", "millisecond": "มิลลิวินาที",
    "min": "มิน", "minecraft": "มายคราฟต์",
    "mission": "มิชชัน", "mistral": "มิสตราล", "mixtral": "มิกซ์สตราล",
    "mmorpg": "เอ็มเอ็มโออาร์พีจี", "mmr": "เอ็มเอ็มอาร์", "moba": "โมบ้า",
    "mobile": "โมบายล์", "modal": "โมดัล", "mode": "โหมด",
    "modem": "โมเด็ม", "module": "โมดูล", "mongodb": "มองโกดีบี",
    "monitor": "มอนิเตอร์", "monitoring": "มอนิเตอริ่ง", "monolithic": "โมโนลิธิก",
    "monster hunter": "มอนสเตอร์ฮันเตอร์", "month": "มันท์", "motherboard": "มาเธอร์บอร์ด",
    "motion": "โมชัน", "motor": "มอเตอร์", "mouse": "เมาส์",
    "move": "มูฟ", "movement": "มูฟเมนต์", "movie": "มูฟวี่",
    "mr": "เอ็มอาร์", "multi-agent": "มัลติเอเจนต์", "multimodal": "มัลติโมดอล",
    "multiplayer": "มัลติเพลเยอร์", "multithread": "มัลติเธรด", "multithreading": "มัลติเธรดดิง",
    "multiverse": "มัลติเวิร์ส", "music": "มิวสิค", "mute": "มิวต์",

    # --- N ---
    "namespace": "เนมสเปซ", "nano gauntlet": "นาโนกอนต์เล็ต", "nanoparticle": "นาโนพาร์ทิเคิล",
    "nanosecond": "นาโนวินาที", "nanotech": "นาโนเทค", "nanotechnology": "นาโนเทคโนโลยี",
    "narrow": "แนร์โรว์", "natural language processing": "เนเชอรัลแรงกวิจโพรเซสซิง", "nav": "แนฟ",
    "navigation": "เนวิเกชัน", "nerf": "เนิร์ฟ", "netflix": "เน็ตฟลิกซ์",
    "netlify": "เนตลิฟาย", "network": "เน็ตเวิร์ก", "network interface": "เน็ตเวิร์กอินเทอร์เฟซ",
    "neural": "นิวรัล", "neural network": "นิวรัลเน็ตเวิร์ก", "never": "เนเวอร์", "new": "นิว",
    "new relic": "นิวรีลิก", "next": "เน็กซ์", "next.js": "เน็กซ์เจเอส",
    "nextjs": "เน็กซ์เจเอส", "nfc": "เอ็นเอฟซี", "nginx": "เอนจินเอ็กซ์",
    "nintendo": "นินเทนโด", "nlp": "เอ็นแอลพี", "no": "โน",
    "no content": "โนคอนเทนต์", "node": "โหนด", "nominal": "โนมินอล",
    "non-blocking": "นอนบล็อกกิง", "none": "นัน", "noob": "นู้บ",
    "not found": "นอตฟาวนด์", "not implemented": "นอตอิมพลีเมนต์เต็ด", "notification": "โนติฟิเคชั่น",
    "now": "นาว", "npm": "เอ็นพีเอ็ม", "null": "นัล",
    "number": "นัมเบอร์", "numpy": "นัมพาย", "nuxt": "นุกซ์",
    "nvidia": "เอ็นวิเดีย",

    # --- O ---
    "o1 mini": "โอวันมินิ", "o1 preview": "โอวันพรีวิว", "o1-mini": "โอวันมินิ",
    "o1-preview": "โอวันพรีวิว", "o3 mini": "โอทรีมินิ", "o3-mini": "โอทรีมินิ",
    "oauth": "โอออธ", "object": "อ็อบเจกต์", "object detection": "ออบเจกต์ดีเทกชัน",
    "objective": "ออบเจกทิฟ", "objects": "ออบเจกต์", "ocr": "โอซีอาร์",
    "off": "ออฟ", "offline": "ออฟไลน์", "offset": "ออฟเซต",
    "often": "ออฟเฟน", "ok": "โอเค", "okay": "โอเค",
    "oil": "ออยล์", "old": "โอลด์", "oled": "โอเลด", "ollama": "โอลามา",
    "on": "ออน", "online": "ออนไลน์", "onion": "ออนเยิน", "opacity": "โอพาซิตี",
    "open": "โอเพ่น", "openapi": "โอเพนเอพีไอ", "opencv": "โอเพนซีวี",
    "operand": "โอเปอแรนด์", "operator": "โอเปอเรเตอร์", "optical character recognition": "ออปติคัลแคแร็กเตอร์เรกคอกนิชัน",
    "optimal": "ออปติมอล", "optimization": "ออปติไมเซชัน", "optimize": "ออปติไมซ์",
    "option": "ออปชัน", "options": "ออปชันส์",
    "order": "ออร์เดอร์", "order by": "ออร์เดอร์บาย", "organization": "ออร์แกไนเซชัน",
    "origin": "ออริจิน", "os": "โอ-เอส", "outcome": "เอาต์คัม",
    "output": "เอาต์พุต", "overclock": "โอเวอร์คล็อก", "overdrive": "โอเวอร์ไดรฟ์", "overheating": "โอเวอร์ฮีตติง",
    "overwatch": "โอเวอร์วอตช์", "overwatch 2": "โอเวอร์วอตช์ทู", "owner": "โอนเนอร์",

    # --- P ---
    "package": "แพ็กเกจ", "packet": "แพ็กเกต", "packet loss": "แพ็กเก็ตลอส",
    "padding": "แพดดิง", "page": "เพจ", "pagination": "พาจิเนชัน",
    "pan": "แพน", "pandas": "แพนดาส", "parallelism": "พาราเลลลิซึม",
    "parameter": "พารามิเตอร์", "parameters": "พารามิเตอร์", "parse": "พาร์ส",
    "password": "พาสเวิร์ด", "past": "พาสต์", "paste": "เพสต์",
    "patch": "แพตช์", "path": "พาท", "path parameter": "พาทพารามิเตอร์",
    "path tracing": "พาทเทรซซิ่ง", "patterns": "แพตเทิร์น", "pause": "พอส",
    "payload": "เพย์โหลด", "payload too large": "เพย์โหลดทูลาร์จ", "paypal": "เพย์พาล",
    "peer": "เพียร์", "penetration testing": "เพเนเทรชันเทสติง", "performance": "เพอร์ฟอร์แมนส์",
    "perimeter": "เพอริมิเตอร์", "permission": "เพอร์มิชชัน", "perplexity": "เพอร์เพล็กซิตี้",
    "phi-3": "ฟายทรี",
    "phishing": "ฟิชชิง", "phone": "โฟน", "photo": "โฟโต้",
    "php": "พีเอชพี", "picture": "พิกเจอร์", "ping": "ปิง",
    "pinterest": "พินเทอเรสต์", "pip": "พิป", "pipeline": "ไพป์ไลน์",
    "pitch": "พิตช์", "pixel": "พิกเซล", "placeholder": "เพลซโฮลเดอร์",
    "plan": "แพลน", "platform": "แพลตฟอร์ม", "play": "เพลย์",
    "playerunknown's battlegrounds": "เพลเยอร์อันโนนส์แบทเทิลกราวดส์", "playstation": "เพลย์สเตชัน", "plug": "ปลั๊ก",
    "plugin": "ปลั๊กอิน", "pnpm": "พีเอ็นพีเอ็ม", "pod": "พ็อด",
    "pods": "พ็อดส์", "poetry": "โพเอทรี", "point": "พอยต์",
    "pointer": "พอยเตอร์", "popup": "ป็อปอัป", "port": "พอร์ต",
    "position": "โพสิชัน", "post": "โพสต์", "postman": "โพสต์แมน",
    "power": "เพาเวอร์", "power supply": "พาวเวอร์ซัปพลาย", "powerbank": "พาวเวอร์แบงก์",
    "powershell": "พาวเวอร์เชลล์", "preferences": "พรีเฟอเรนเซส", "previous": "พรีเวียส",
    "primary key": "ไพรมารีคีย์", "prime video": "ไพรม์วิดีโอ", "print": "พรินต์",
    "probably": "พรอบเบอบลี่", "procedure": "โพรซีเจอร์", "process": "โพรเซส", "processing": "โพรเซสซิ่ง",
    "processor": "โพรเซสเซอร์", "product": "โปรดักต์", "production": "โปรดักชัน",
    "profile": "โปรไฟล์", "profiler": "โพรไฟเลอร์", "program": "โปรแกรม",
    "progress": "โพรเกรส", "prometheus": "โพรมีธีอุส", "promise": "พรอมิส",
    "prompt": "พรอมต์", "prompt engineering": "พรอมต์เอนจิเนียริง", "promptpay": "พร้อมเพย์",
    "prompts": "พรอมต์", "properties": "พร็อปเพอร์ตีส์", "property": "พร็อพเพอร์ตี้",
    "protobuf": "โปรโตบัฟ", "protocol": "โปรโตคอล", "protocols": "โปรโตคอล",
    "proxy": "พร็อกซี", "psu": "พีเอสยู", "pub/sub": "ผับซับ",
    "pubg": "พับจี", "publish": "พับลิช", "pubsub": "ผับซับ",
    "pull": "พูล", "pull request": "พูลรีเควสต์", "purpose": "เพอร์โพส",
    "push": "พุช", "put": "พุต", "python": "ไพทอน",
    "pytorch": "พายทอร์ช",

    # --- Q ---
    "qr code": "คิวอาร์โค้ด", "quantum": "ควอนตัม", "quantum computing": "ควอนตัมคอมพิวติ้ง",
    "quantum realm": "ควอนตัมเรล์ม", "qubit": "คิวบิต", "query": "คิวรี",
    "query string": "คิวรีสตริง", "queue": "คิว", "quick": "ควิก",
    "quit": "ควิท", "quota": "โควตา", "qwen": "คิวเหวิน",

    # --- R ---
    "rabbitmq": "แรบบิทเอ็มคิว", "radeon": "เรเดียน", "radio": "เรดิโอ",
    "radix": "เรดิกซ์", "rag": "แร็ก", "rainbow table": "เรนโบว์เทเบิล",
    "raise": "เรส", "ram": "แรม", "rank": "แรงก์",
    "ransomware": "แรนซัมแวร์", "rapid": "แรพิด", "rarely": "แรร์ลี",
    "raspberry pi": "ราสเบอร์รีพาย", "rate limit": "เรตลิมิต", "ray tracing": "เรย์เทรซซิ่ง",
    "react": "รีแอค", "reaction": "รีแอ็กชัน", "reactor": "รีแอคเตอร์",
    "read": "รี้ด", "ready": "เรดดี้", "reason": "รีซัน",
    "receipt": "รีซีท", "receive": "รีซีฟ", "recent": "รีเซนต์", "record": "เรคคอร์ด",
    "red team": "เรดทีม", "reddit": "เรดดิต", "redis": "เรดิส",
    "reference": "เรเฟอเรนซ์", "refresh rate": "รีเฟรชเรต", "register": "รีจิสเตอร์",
    "registry": "เรจิสทรี", "reinforcement learning": "รีอินฟอร์ซเมนต์เลิร์นนิง", "reject": "รีเจกต์",
    "relay": "รีเลย์", "release": "รีลีส", "reminder": "รีไมน์เดอร์",
    "remove": "รีมูฟ", "rename": "รีเนม", "repair": "รีแพร์",
    "report": "รีพอร์ท", "repository": "รีโพสิทอรี", "repulsor": "รีพัลเซอร์",
    "repulsor cannon": "รีพัลเซอร์แคนนอน", "request": "รีเควสต์", "rescue suit": "เรสคิวสูท",
    "reset": "รีเซ็ต", "resident evil": "เรสซิเดนต์อีวิล", "resonance": "เรโซแนนซ์", "resolve": "รีโซล์ฟ",
    "resource": "รีซอร์ส", "respawn": "รีสปอว์น", "response": "เรสปอนส์",
    "rest api": "เรสต์เอพีไอ", "restart": "รีสตาร์ท", "restful": "เรสต์ฟูล",
    "restore": "รีสโตร์", "result": "รีซัลต์", "resume": "รีซูม",
    "return": "รีเทิร์น", "reverse proxy": "รีเวิร์สพร็อกซี", "revoke": "รีโวก",
    "rgb": "อาร์จีบี", "right": "ไรต์", "right join": "ไรต์จอยน์",
    "robinhood": "โรบินฮู้ด", "roblox": "โรบล็อกซ์", "robotics": "โรโบติกส์",
    "role": "โรล", "rollback": "โรลแบ็ก", "root": "รูท",
    "rotate": "โรเทต", "route": "เราต์", "router": "เราเตอร์",
    "rov": "อาร์โอวี", "row": "โรว์", "rpg": "อาร์พีจี",
    "rtx": "อาร์ทีเอ็กซ์", "ruby": "รูบี", "run": "รัน",
    "runtime": "รันไทม์", "runway": "รันเวย์", "rust": "รัสต์",
    "ryzen": "ไรเซน",

    # --- S ---
    "s3": "เอสทรี", "safari": "ซาฟารี", "safe": "เซฟ",
    "salmon": "แซเมิ่น", "salt": "ซอลต์", "samsung": "ซัมซุง", "save": "เซฟ",
    "savepoint": "เซฟพอยต์", "scale": "สเกล", "scan": "สแกน",
    "scanning": "สแกนนิ่ง", "scb easy": "เอสซีบีอีซี่", "scene": "ซีน",
    "schedule": "สเกดจูล", "schema": "สกีมา", "scikit-learn": "ไซคิตเลิร์น",
    "scope": "สโคป", "score": "สกอร์", "screen": "สกรีน",
    "script": "สคริปต์", "scripting": "สคริปติง", "scroll": "สกรอล",
    "scrum": "สครัม", "sdk": "เอสดีเค", "seaborn": "ซีบอร์น",
    "search": "เสิร์ช", "secret": "ซีเครต", "section": "เซกชัน",
    "secure": "ซีเคียว", "security": "ซีคิวริตี้", "security group": "ซีเคียวริตีกรุ๊ป",
    "segmentation fault": "เซกเมนต์เทชันฟอลต์", "select": "ซีเลกต์", "semantic": "ซีแมนติก",
    "send": "เซนด์", "sensor": "เซ็นเซอร์", "sentiment analysis": "เซนติเมนต์อะนาลิซิส",
    "sequence": "ซีเควนซ์", "serialize": "ซีเรียลไลซ์", "server": "เซิร์ฟเวอร์",
    "serverless": "เซิร์ฟเวอร์เลส", "service": "เซอร์วิส", "service unavailable": "เซอร์วิสอันอะไวเลเบิล",
    "session": "เซสชัน", "set": "เซต", "setting": "เซตติ้ง",
    "settings": "เซตติ้งส์", "shadcn": "แชดซีเอ็น", "shadow": "แชโดว์",
    "shallow": "แชลโลว์", "shape": "เชป", "share": "แชร์",
    "shell": "เชลล์", "shift": "ชิฟต์", "shopee": "ช้อปปี้",
    "short": "ชอร์ต", "shutdown": "ชัทดาวน์", "signal": "ซิกแนล",
    "signature": "ซิกเนเจอร์", "signin": "ไซน์อิน", "signout": "ไซน์เอาต์",
    "signup": "ไซน์อัป", "silent hill": "ไซเลนต์ฮิลล์", "singularity": "ซิงกูลาริตี้",
    "sir": "เซอร์", "size": "ไซส์", "skeleton": "สเกเลตัน", "skip": "สคิป",
    "sla": "เอสแอลเอ", "slider": "สไลเดอร์", "smart": "สมาร์ท",
    "smart bulb": "สมาร์ตบัลบ์", "smart camera": "สมาร์ตคาเมร่า", "smart home": "สมาร์ท-โฮม",
    "smart lock": "สมาร์ตล็อก", "smart plug": "สมาร์ตปลั๊ก", "smart ring": "สมาร์ตริง",
    "smart switch": "สมาร์ตสวิตช์", "smartwatch": "สมาร์ทวอตช์", "smurf": "สเมิร์ฟ",
    "soldier": "โซลเจอร์",
    "socket": "ซ็อกเก็ต", "software": "ซอฟต์แวร์", "sometimes": "ซัมไทม์ส",
    "sony": "โซนี่", "soon": "ซูน", "sora": "โซระ",
    "sort": "ซอร์ต", "sound": "ซาวด์", "soundcloud": "ซาวด์คลาวด์",
    "source": "ซอร์ส", "space": "สเปซ", "spawn": "สปอว์น",
    "speaker": "สปีกเกอร์", "speech": "สปีช", "speech recognition": "สปีชเรกคอกนิชัน",
    "speech synthesis": "สปีชซินทีซิส", "speech to text": "สปีชทูเท็กซ์", "speed": "สปีด",
    "spectrum": "สเปกตรัม",
    "spinner": "สปินเนอร์", "splunk": "สพลังก์", "spotify": "สปอติฟาย",
    "spring": "สปริง", "sprint": "สปรินต์", "sqlite": "เอสคิวแอลไลต์",
    "ssd": "เอส-เอส-ดี", "ssl": "เอสเอสแอล", "stability": "สเตบิลิตี้",
    "stable diffusion": "สเตเบิลดิฟฟิวชัน", "stack": "สแต็ก", "staging": "สเตจจิง",
    "standby": "สแตนด์บาย", "star": "สตาร์", "stark": "สตาร์ค",
    "stark industries": "สตาร์กอินดัสตรีส์", "start": "สตาร์ท", "startup": "สตาร์ตอัป",
    "state": "สเตต", "statement": "สเตตเมนต์", "status": "สเตตัส",
    "status code": "สเตตัสโค้ด", "steam": "สตีม", "stomach": "สโทเมิค", "stop": "สต็อป",
    "stopwatch": "สต็อปวอตช์", "strategy": "สแตรทิจี", "stream": "สตรีม",
    "streaming": "สตรีมมิ่ง", "string": "สตริง", "stripe": "สไตรป์",
    "structure": "สตรักเจอร์", "stt": "เอสทีที", "style": "สไตล์",
    "subatomic": "ซับอะตอมิก", "submit": "ซับมิต", "subnet": "ซับเน็ต", "subscribe": "ซับสไครบ์",
    "substance": "ซับสแตนซ์", "success": "ซัคเซส", "sudo": "ซูโด",
    "sum": "ซัม", "summarization": "ซัมมะไรเซชัน", "suno": "ซูโน่",
    "supervised learning": "ซูเปอร์ไวส์เลิร์นนิง", "support": "ซัพพอร์ต", "svelte": "สเวลต์",
    "svg": "เอสวีจี", "swagger": "สแวกเกอร์", "swift": "สวิฟต์",
    "swipe": "สไวป์", "switch": "สวิตช์", "symlink": "ซิมลิงก์",
    "sync": "ซิงก์", "synchronous": "ซิงโครนัส", "synonym": "ซิโนนิม",
    "syntax": "ซินแทกซ์", "synthetic": "ซินเทติก", "system": "ซิส-เต็ม",
    "sword": "ซอร์ด",

    # --- T ---
    "tab": "แท็บ", "table": "เทเบิล", "tablet": "แท็บเล็ต",
    "tag": "แท็ก", "tailwind": "เทลวินด์", "tailwindcss": "เทลวินด์ซีเอสเอส",
    "tall": "ทอล", "tank": "แทงก์", "tar": "ทาร์",
    "target": "ทาร์เก็ต", "task": "แทสก์", "task manager": "ทาสก์เมเนเจอร์",
    "tcp": "ทีซีพี", "team": "ทีม", "telegram": "เทเลแกรม",
    "telemetry": "เทเลเมทรี", "temperature": "เทมเพอเรเจอร์", "temperatures": "เทมเพอเรเจอร์ส",
    "templates": "เทมเพลต", "tensorflow": "เทนเซอร์โฟลว์", "terminal": "เทอร์มินัล",
    "terraform": "เทอร์ราฟอร์ม", "tesseract": "เทสเซอแร็กต์", "test": "เทสต์",
    "testing": "เทสติง", "text classification": "เท็กซ์คลาสซิฟิเคชัน", "text to speech": "เท็กซ์ทูสปีช",
    "textarea": "เท็กซ์แอเรีย", "texture": "เท็กซ์เจอร์", "theory": "ทฤษฎี",
    "thermal paste": "ซิลิโคนระบายความร้อน", "thermostat": "เทอร์โมสแตต", "thick": "ทิก",
    "thin": "ทิน", "thought": "ธอท", "thread": "เทรด",
    "thread protocol": "เทรดโปรโตคอล", "threshold": "เทรชโฮลด์", "through": "ธรู",
    "throughput": "ทรูพุต", "throw": "โทรว์",
    "ticket": "ทิกเก็ต", "tiktok": "ติ๊กต็อก", "time": "ไทม์",
    "timeout": "ไทม์เอ้าท์", "timer": "ไทม์เมอร์", "timestamp": "ไทม์แสตมป์",
    "tls": "ทีแอลเอส", "toast": "โทสต์", "today": "ทูเดย์",
    "token": "โทเคน", "token limit": "โทเคนลิมิต", "tokenizer": "โทเคไนเซอร์", "tokens": "โทเคน",
    "tomorrow": "ทูมอโรว์", "too many requests": "ทูเมนีรีเควสต์", "tooltip": "ทูลทิป",
    "top": "ท็อป", "top k": "ท็อปเค", "top p": "ท็อปพี",
    "top-k": "ท็อปเค", "top-p": "ท็อปพี", "touch": "ทัช",
    "tournament": "ทัวร์นาเมนต์", "transaction": "ทรานแซกชัน", "transform": "ทรานส์ฟอร์ม",
    "transformer": "ทรานส์ฟอร์เมอร์", "transition": "ทรานสิชัน", "translate": "ทรานสเลต",
    "translation": "ทรานสเลชัน", "tree": "ทรี", "trigger": "ทริกเกอร์",
    "trpc": "ทีอาร์พีซี", "true": "ทรู", "true wallet": "ทรูวอลเล็ต",
    "truemoney": "ทรูมันนี่", "truncate": "ทรูนเคต", "truth": "ทรูท",
    "try": "ไทร", "ts": "ทีเอส", "tts": "ทีทีเอส",
    "tuition": "ทูเชิ่น", "tuple": "ทูเพิล", "turborepo": "เทอร์โบริโป", "tv": "ที-วี",
    "twitch": "ทวิตช์", "twitter": "ทวิตเตอร์", "types": "ไทป์",
    "typescript": "ไทป์สคริปต์",

    # --- U ---
    "ubuntu": "อูบุนตู", "udio": "ยูดีโอ", "udp": "ยูดีพี",
    "uefi": "ยูอีเอฟไอ", "unauthorized": "อันออทอไรซ์", "unblock": "อันบล็อก",
    "undeafen": "อันเดฟเฟน", "undefined": "อันดีไฟน์", "undervolt": "อันเดอร์โวลต์",
    "unfollow": "อันฟอลโลว์", "unibeam blast": "ยูนิบีมบลาสต์", "unicode": "ยูนิโค้ด",
    "uninstall": "อันอินสตอล", "union": "ยูเนียน", "unlock": "อันล็อก",
    "unmute": "อันมิวต์", "unsubscribe": "อันซับสไครบ์", "unsupervised learning": "อันซูเปอร์ไวส์เลิร์นนิง",
    "update": "อัปเดต", "upgrade": "อัปเกรด", "upload": "อัปโหลด",
    "uptime": "อัปไทม์", "uru": "อูรู", "usage": "ยูสเสจ",
    "usb": "ยูเอสบี", "user": "ยูสเซอร์", "username": "ยูสเซอร์เนม",
    "utf-8": "ยูทีเอฟเอต",

    # --- V ---
    "vad": "วีเอดี", "valid": "แวลิด", "valorant": "วาโลแรนต์", "value": "แวลู",
    "variable": "เวเรียเบิล", "variables": "เวเรียเบิลส์", "vector": "เวกเตอร์",
    "vector database": "เวกเตอร์ดาต้าเบส", "vectors": "เวกเตอร์", "velocity": "เวโลซิตี",
    "vercel": "เวอร์เซล", "verify": "เวอริไฟ", "veronica": "เวโรนิกา",
    "version": "เวอร์ชัน", "version control": "เวอร์ชันคอนโทรล", "vertex": "เวอร์เท็กซ์",
    "vibranium": "ไวเบรเนียม", "video": "วิดีโอ", "video call": "วิดีโอคอล",
    "view": "วิว", "virtual assistant": "เวอร์ชวลแอสซิสแตนต์", "virtual machine": "เวอร์ชวลแมชชีน",
    "vision": "วิชัน", "vision pro": "วิชันโปร", "vite": "ไวต์",
    "vm": "วีเอ็ม", "voice": "วอยซ์", "voice assistant": "วอยซ์แอสซิสแตนต์",
    "voice recognition": "วอยซ์เรกคอกนิชัน", "volume": "โวลุ่ม", "vpc": "วีพีซี",
    "vpn": "วีพีเอ็น", "vr": "วีอาร์", "vsync": "วีซิงก์",
    "vue": "วิว", "vuejs": "วิวเจเอส", "vulnerability": "วัลเนอราบิลิตี้",

    # --- W ---
    "waiting": "เวตติง", "war machine": "วอร์แมชชีน", "warning": "วอร์นนิ่ง",
    "warzone": "วอร์โซน", "watch": "วอตช์", "water cooling": "วอเตอร์คูลลิ่ง",
    "way": "เวย์", "web": "เว็บ", "webcam": "เว็บแคม",
    "webhook": "เว็บฮุก", "webrtc": "เว็บอาร์ทีซี", "websocket": "เว็บซ็อกเก็ต",
    "wake word": "เวกเวิร์ด", "wakeword": "เวกเวิร์ด",
    "week": "วีก", "weights": "เวตส์", "whatsapp": "วอตส์แอปป์",
    "whisper": "วิสเปอร์", "wi-fi": "ไว-ไฟ", "wide": "ไวด์",
    "wifi": "ไว-ไฟ", "windows": "วินโดวส์", "woman": "วูเมิ่น",
    "women": "วีมิ่น", "work": "เวิร์ก",
    "world of warcraft": "เวิลด์ออฟวอร์คราฟต์", "worse": "เวิร์ส", "worst": "เวิร์สต์",
    "wrapper": "แรปเปอร์", "write": "ไรต์", "wrong": "รอง",

    # --- X ---
    "x": "เอ็กซ์", "xbox": "เอ็กซ์บ็อกซ์", "xml": "เอ็กซ์เอ็มแอล",
    "xr": "เอ็กซ์อาร์",

    # --- Y ---
    "yaml": "แยมเมิล", "yarn": "ยาร์น", "year": "เยียร์",
    "yes": "เยส", "yesterday": "เยสเตอร์เดย์", "yield": "ยีลด์",
    "youtube": "ยูทูบ",

    # --- Z ---
    "z-wave": "ซีเวฟ", "zero day": "ซีโร่เดย์", "zero-shot": "ซีโร่ช็อต", "zigbee": "ซิกบี",
    "zip": "ซิป", "zone": "โซน", "zoom": "ซูม",
    "zsh": "ซีเชลล์",

    # --- Thai Music Artists, Bands & T-Pop (ศิลปินและวงดนตรีไทยยอดนิยม) ---
    # ศิลปินเดี่ยว / ป๊อป / อาร์แอนด์บี / อินดี้
    "nont tanont": "นนท์ ธนนท์", "nont": "นนท์",
    "bowkylion": "โบกี้ไลอ้อน", "bowky lion": "โบกี้ไลอ้อน", "bowky": "โบกี้",
    "ink waruntorn": "อิงค์ วรันธร", "waruntorn": "วรันธร",
    "jeff satur": "เจฟ ซาเตอร์", "satur": "ซาเตอร์",
    "billkin": "บิวกิ้น", "billkin putthipong": "บิวกิ้น พุฒิพงศ์",
    "pp krit": "พีพี กฤษฎ์",
    "pun": "ปัน", "pun sarunviphat": "ปัน สรณวรรธน์",
    "atom chanakan": "อะตอม ชนกันต์", "chanakan": "ชนกันต์", "atom": "อะตอม",
    "violette wautier": "วิโอเลต วอเทียร์", "violette": "วิโอเลต", "wautier": "วอเทียร์",
    "milli": "มิลลิ",
    "phum viphurit": "ภูมิ วิภูริศ", "phum": "ภูมิ", "viphurit": "วิภูริศ",

    # วงดนตรี / แบนด์ / วงร็อก / อัลเทอร์เนทีฟ
    "bodyslam": "บอดี้สแลม", "body slam": "บอดี้สแลม",
    "cocktail": "ค็อกเทล",
    "three man down": "ทรีแมนดาวน์",
    "tilly birds": "ทิลลี่เบิร์ดส", "tilly bird": "ทิลลี่เบิร์ด",
    "tattoo colour": "แทททูคัลเลอร์", "tattoo color": "แทททูคัลเลอร์",
    "big ass": "บิ๊กแอส", "bigass": "บิ๊กแอส",
    "silly fools": "ซิลลี่ฟูลส์", "silly fool": "ซิลลี่ฟูล",
    "loso": "โลโซ", "sek loso": "เสก โลโซ",
    "polycat": "โพลีแคต", "poly cat": "โพลีแคต",
    "purpeech": "เปอร์พีช",
    "paper planes": "เปเปอร์เพลนส์", "paper plane": "เปเปอร์เพลน",
    "fellow fellow": "เฟลโลว์ เฟลโลว์",

    # ฮิปฮอป / แร็พ / T-Pop
    "youngohm": "ยังโอม", "young ohm": "ยังโอม",
    "f.hero": "กอล์ฟ เอฟ.ฮีโร่", "f hero": "เอฟฮีโร่", "f-hero": "เอฟฮีโร่", "fhero": "เอฟฮีโร่",
    "saran": "ศรัณย์",
    "4eve": "โฟร์อีฟ",
    "bus": "บัส", "because of you i shine": "บีคอสออฟยูไอชายน์",
    "proxie": "พร็อกซี่",

    # --- Musical Chords & Theory (คอร์ดดนตรีและทฤษฎีดนตรี) ---
    # คำศัพท์หมวดคอร์ดและทฤษฎีดนตรี
    "major chord": "คอร์ดเมเจอร์", "major chords": "คอร์ดเมเจอร์",
    "minor chord": "คอร์ดไมเนอร์", "minor chords": "คอร์ดไมเนอร์",
    "sharp chord": "คอร์ดชาร์ป", "sharp chords": "คอร์ดชาร์ป",
    "flat chord": "คอร์ดแฟลต", "flat chords": "คอร์ดแฟลต",
    "chord progression": "คอร์ดโปรเกรสชัน", "chord sheet": "คอร์ดชีต",
    "chord": "คอร์ด", "chords": "คอร์ด",

    # คอร์ดเมเจอร์และไมเนอร์แบบสะกดคำเต็ม
    "c major": "ซีเมเจอร์", "d major": "ดีเมเจอร์", "e major": "อีเมเจอร์",
    "f major": "เอฟเมเจอร์", "g major": "จีเมเจอร์", "a major": "เอเมเจอร์", "b major": "บีเมเจอร์",
    "c minor": "ซีไมเนอร์", "d minor": "ดีไมเนอร์", "e minor": "อีไมเนอร์",
    "f minor": "เอฟไมเนอร์", "g minor": "จีไมเนอร์", "a minor": "เอไมเนอร์", "b minor": "บีไมเนอร์",
    "cmaj": "ซีเมเจอร์", "dmaj": "ดีเมเจอร์", "emaj": "อีเมเจอร์",
    "fmaj": "เอฟเมเจอร์", "gmaj": "จีเมเจอร์", "amaj": "เอเมเจอร์", "bmaj": "บีเมเจอร์",
    "cmin": "ซีไมเนอร์", "dmin": "ดีไมเนอร์", "emin": "อีไมเนอร์",
    "fmin": "เอฟไมเนอร์", "gmin": "จีไมเนอร์", "amin": "เอไมเนอร์", "bmin": "บีไมเนอร์",

    # คอร์ดเมเจอร์พื้นฐาน A-G (โน้ตเดี่ยว 7 ตัวในบริบทคอร์ด)
    "a": "เอ", "b": "บี", "c": "ซี", "d": "ดี", "e": "อี", "f": "เอฟ", "g": "จี",

    # คอร์ดไมเนอร์พื้นฐาน (Minor Chords: Cm - Bm)
    "cm": "ซีไมเนอร์", "dm": "ดีไมเนอร์", "em": "อีไมเนอร์",
    "fm": "เอฟไมเนอร์", "gm": "จีไมเนอร์", "am": "เอไมเนอร์", "bm": "บีไมเนอร์",

    # คอร์ดติดชาร์ป (# - Sharp) & แฟลต (b - Flat)
    "c#": "ซีชาร์ป", "d#": "ดีชาร์ป", "f#": "เอฟชาร์ป", "g#": "จีชาร์ป", "a#": "เอชาร์ป",
    "db": "ดีแฟลต", "eb": "อีแฟลต", "gb": "จีแฟลต", "ab": "เอแฟลต", "bb": "บีแฟลต",

    # คอร์ดไมเนอร์ติดชาร์ป & แฟลต
    "c#m": "ซีชาร์ปไมเนอร์", "d#m": "ดีชาร์ปไมเนอร์", "f#m": "เอฟชาร์ปไมเนอร์", "g#m": "จีชาร์ปไมเนอร์", "a#m": "เอชาร์ปไมเนอร์",
    "dbm": "ดีแฟลตไมเนอร์", "ebm": "อีแฟลตไมเนอร์", "gbm": "จีแฟลตไมเนอร์", "abm": "เอแฟลตไมเนอร์", "bbm": "บีแฟลตไมเนอร์",

    # คอร์ด 7 (Dominant 7th)
    "c7": "ซีเซเว่น", "d7": "ดีเซเว่น", "e7": "อีเซเว่น", "f7": "เอฟเซเว่น", "g7": "จีเซเว่น", "a7": "เอเซเว่น", "b7": "บีเซเว่น",
    "c#7": "ซีชาร์ปเซเว่น", "d#7": "ดีชาร์ปเซเว่น", "f#7": "เอฟชาร์ปเซเว่น", "g#7": "จีชาร์ปเซเว่น", "a#7": "เอชาร์ปเซเว่น",
    "db7": "ดีแฟลตเซเว่น", "eb7": "อีแฟลตเซเว่น", "gb7": "จีแฟลตเซเว่น", "ab7": "เอแฟลตเซเว่น", "bb7": "บีแฟลตเซเว่น",

    # คอร์ด maj7 (Major 7th)
    "cmaj7": "ซีเมเจอร์เซเว่น", "dmaj7": "ดีเมเจอร์เซเว่น", "emaj7": "อีเมเจอร์เซเว่น",
    "fmaj7": "เอฟเมเจอร์เซเว่น", "gmaj7": "จีเมเจอร์เซเว่น", "amaj7": "เอเมเจอร์เซเว่น", "bmaj7": "บีเมเจอร์เซเว่น",
    "c#maj7": "ซีชาร์ปเมเจอร์เซเว่น", "d#maj7": "ดีชาร์ปเมเจอร์เซเว่น", "f#maj7": "เอฟชาร์ปเมเจอร์เซเว่น", "g#maj7": "จีชาร์ปเมเจอร์เซเว่น", "a#maj7": "เอชาร์ปเมเจอร์เซเว่น",
    "dbmaj7": "ดีแฟลตเมเจอร์เซเว่น", "ebmaj7": "อีแฟลตเมเจอร์เซเว่น", "gbmaj7": "จีแฟลตเมเจอร์เซเว่น", "abmaj7": "เอแฟลตเมเจอร์เซเว่น", "bbmaj7": "บีแฟลตเมเจอร์เซเว่น",

    # คอร์ด m7 (Minor 7th)
    "cm7": "ซีไมเนอร์เซเว่น", "dm7": "ดีไมเนอร์เซเว่น", "em7": "อีไมเนอร์เซเว่น",
    "fm7": "เอฟไมเนอร์เซเว่น", "gm7": "จีไมเนอร์เซเว่น", "am7": "เอไมเนอร์เซเว่น", "bm7": "บีไมเนอร์เซเว่น",
    "c#m7": "ซีชาร์ปไมเนอร์เซเว่น", "d#m7": "ดีชาร์ปไมเนอร์เซเว่น", "f#m7": "เอฟชาร์ปไมเนอร์เซเว่น", "g#m7": "จีชาร์ปไมเนอร์เซเว่น", "a#m7": "เอชาร์ปไมเนอร์เซเว่น",
    "dbm7": "ดีแฟลตไมเนอร์เซเว่น", "ebm7": "อีแฟลตไมเนอร์เซเว่น", "gbm7": "จีแฟลตไมเนอร์เซเว่น", "abm7": "เอแฟลตไมเนอร์เซเว่น", "bbm7": "บีแฟลตไมเนอร์เซเว่น",

    # คอร์ด sus4, sus2, sus (Suspended Chords)
    "csus4": "ซีซัสโฟร์", "dsus4": "ดีซัสโฟร์", "esus4": "อีซัสโฟร์",
    "fsus4": "เอฟซัสโฟร์", "gsus4": "จีซัสโฟร์", "asus4": "เอซัสโฟร์", "bsus4": "บีซัสโฟร์",
    "csus2": "ซีซัสทู", "dsus2": "ดีซัสทู", "esus2": "อีซัสทู",
    "fsus2": "เอฟซัสทู", "gsus2": "จีซัสทู", "asus2": "เอซัสทู", "bsus2": "บีซัสทู",
    "csus": "ซีซัส", "dsus": "ดีซัส", "esus": "อีซัส",
    "fsus": "เอฟซัส", "gsus": "จีซัส", "asus": "เอซัส", "bsus": "บีซัส",
    "c#sus4": "ซีชาร์ปซัสโฟร์", "d#sus4": "ดีชาร์ปซัสโฟร์", "f#sus4": "เอฟชาร์ปซัสโฟร์", "g#sus4": "จีชาร์ปซัสโฟร์", "a#sus4": "เอชาร์ปซัสโฟร์",

    # คอร์ด dim & dim7 (Diminished Chords)
    "cdim": "ซีดิมินิช", "ddim": "ดีดิมินิช", "edim": "อีดิมินิช",
    "fdim": "เอฟดิมินิช", "gdim": "จีดิมินิช", "adim": "เอดิมินิช", "bdim": "บีดิมินิช",
    "cdim7": "ซีดิมินิชเซเว่น", "ddim7": "ดีดิมินิชเซเว่น", "edim7": "อีดิมินิชเซเว่น",
    "fdim7": "เอฟดิมินิชเซเว่น", "gdim7": "จีดิมินิชเซเว่น", "adim7": "เอดิมินิชเซเว่น", "bdim7": "บีดิมินิชเซเว่น",
    "c#dim": "ซีชาร์ปดิมินิช", "d#dim": "ดีชาร์ปดิมินิช", "f#dim": "เอฟชาร์ปดิมินิช", "g#dim": "จีชาร์ปดิมินิช", "a#dim": "เอชาร์ปดิมินิช",

    # คอร์ด add9
    "cadd9": "ซีแอดไนน์", "dadd9": "ดีแอดไนน์", "eadd9": "อีแอดไนน์",
    "fadd9": "เอฟแอดไนน์", "gadd9": "จีแอดไนน์", "aadd9": "เอแอดไนน์", "badd9": "บีแอดไนน์",

    # คอร์ด m9 (Minor 9th)
    "cm9": "ซีไมเนอร์ไนน์", "dm9": "ดีไมเนอร์ไนน์", "em9": "อีไมเนอร์ไนน์",
    "fm9": "เอฟไมเนอร์ไนน์", "gm9": "จีไมเนอร์ไนน์", "am9": "เอไมเนอร์ไนน์", "bm9": "บีไมเนอร์ไนน์",

    # คอร์ด 9, 6, aug
    "c9": "ซีไนน์", "d9": "ดีไนน์", "e9": "อีไนน์", "f9": "เอฟไนน์", "g9": "จีไนน์", "a9": "เอไนน์", "b9": "บีไนน์",
    "c6": "ซีซิกส์", "d6": "ดีซิกส์", "e6": "อีซิกส์", "f6": "เอฟซิกส์", "g6": "จีซิกส์", "a6": "เอซิกส์", "b6": "บีซิกส์",
    "caug": "ซีออกเมนต์", "daug": "ดีออกเมนต์", "eaug": "อีออกเมนต์",
    "faug": "เอฟออกเมนต์", "gaug": "จีออกเมนต์", "aaug": "เอออกเมนต์", "baug": "บีออกเมนต์",

    # การตั้งสายและคำศัพท์ดนตรี
    "tuning": "ทูนนิ่ง", "d tuning": "ดีทูนนิ่ง", "standard tuning": "สแตนดาร์ดทูนนิ่ง",
    "drop d": "ดรอปดี", "drop c": "ดรอปซี",

    # โครงสร้างพื้นฐานและเทคโนโลยี
    "postgresql": "โพสต์เกรสคิวแอล", "postgres": "โพสต์เกรส",
    "ssh": "เอสเอสเอช",
    "autonomous": "ออโตโนมัส", "autonomous pipeline": "ออโตโนมัสไพป์ไลน์",
    "worker threads": "เวิร์กเกอร์เธรด", "worker thread": "เวิร์กเกอร์เธรด",

    # คอร์ดเมื่อมีคำว่า คอร์ด / chord นำหน้า
    "คอร์ด c": "คอร์ด ซี", "คอร์ด d": "คอร์ด ดี", "คอร์ด e": "คอร์ด อี",
    "คอร์ด f": "คอร์ด เอฟ", "คอร์ด g": "คอร์ด จี", "คอร์ด a": "คอร์ด เอ", "คอร์ด b": "คอร์ด บี",
    "chord c": "คอร์ด ซี", "chord d": "คอร์ด ดี", "chord e": "คอร์ด อี",
    "chord f": "คอร์ด เอฟ", "chord g": "คอร์ด จี", "chord a": "คอร์ด เอ", "chord b": "คอร์ด บี",

    # --- SANIOR’s 9¾ Universe (Harry Potter / Marvel / Death Note / Discord) ---
    "stark tower": "สตาร์คทาวเวอร์", "founder": "ฟาวเดอร์", "headmaster": "เฮดมาสเตอร์",
    "daily prophet": "เดลี่พรอเฟ็ต", "sorting hat": "ซอร์ตติ้งแฮต",
    "hogwarts": "ฮอกวอตส์", "harry potter": "แฮร์รี่ พอตเตอร์", "gryffindor": "กริฟฟินดอร์",
    "slytherin": "สลิธีริน", "ravenclaw": "เรเวนคลอ", "hufflepuff": "ฮัฟเฟิลพัฟ",
    "hermione": "เฮอร์ไมโอนี่", "ron weasley": "รอน วีสลีย์", "dumbledore": "ดัมเบิลดอร์",
    "voldemort": "โวลเดอมอร์", "snape": "สเนป", "quidditch": "ควิดดิช",
    "patronus": "แพโทรนัส", "horcrux": "ฮอร์ครักซ์", "azkaban": "อัซคาบัน",
    "death note": "เดธโน้ต", "light yagami": "ไลท์ ยางามิ", "ryuk": "ลุค",
    "kira": "คิระ", "shinigami": "ชินิกามิ", "mello": "เมลโล่",
    "misa amane": "มิสะ อามาเนะ", "rem": "เรม",
    "tony stark": "โทนี่ สตาร์ค", "steve rogers": "สตีฟ โรเจอร์ส", "captain america": "กัปตันอเมริกา",
    "thor": "ธอร์", "hulk": "ฮัลค์", "spider-man": "สไปเดอร์แมน", "spiderman": "สไปเดอร์แมน",
    "doctor strange": "ด็อกเตอร์สเตรนจ์", "thanos": "ธานอส", "ultron": "อัลตรอน", "wakanda": "วากานด้า",
    "voice channel": "วอยซ์แชนเนล", "slash command": "สแลชคอมมานด์", "slash commands": "สแลชคอมมานด์",
    "embed": "เอมเบด", "nitro": "ไนโตร", "moderator": "มอดเดอเรเตอร์",
    "ggwp": "จีจีดับเบิลยูพี", "ez": "อีซี่", "nt": "เอ็นที", "gj": "จีเจ", "wp": "ดับเบิลยูพี",
    "brb": "บีอาร์บี", "troll": "โทรลล์", "toxic": "ท็อกซิก", "grief": "กรีฟ", "griefer": "กรีฟเฟอร์",

    # --- Modern AI & Dev Tools ---
    "openai": "โอเพนเอไอ", "grok": "กร็อก", "xai": "เอ็กซ์เอไอ",
    "anthropic": "แอนโทรปิก", "perplexity ai": "เพอร์เพล็กซิตีเอไอ",
    "gemini 2.5 flash": "เจมินายสองจุดห้าแฟลช", "gemini 2.5 pro": "เจมินายสองจุดห้าโปร", "gemini 2.0": "เจมินายสองจุดศูนย์",
    "gpt-5": "จีพีทีไฟฟ์", "gpt-4.1": "จีพีทีโฟร์จุดวัน", "gpt-4.5": "จีพีทีโฟร์จุดไฟฟ์",
    "gpt-oss": "จีพีทีโอเอสเอส", "gpt oss": "จีพีทีโอเอสเอส",
    "claude 4": "คล็อดโฟร์", "claude sonnet": "คล็อดซอนเนต", "claude opus": "คล็อดโอปุส",
    "claude haiku": "คล็อดไฮกุ", "claude code": "คล็อดโค้ด",
    "cursor": "เคอร์เซอร์", "windsurf": "วินด์เซิร์ฟ", "antigravity": "แอนติกราวิตี",
    "copilot": "โคไพลอต", "github copilot": "กิตฮับโคไพลอต", "mcp": "เอ็มซีพี",
    "replit": "เรปลิต", "lovable": "เลิฟเวอเบิล", "v0": "วีซีโร่", "sandbox": "แซนด์บ็อกซ์",

    # --- Crypto, Finance & Hardware Specs ---
    "bitcoin": "บิตคอยน์", "btc": "บีทีซี", "eth": "อีทีเอช", "ethereum": "อีเธอเรียม",
    "solana": "โซลานา", "bnb": "บีเอ็นบี", "xrp": "เอ็กซ์อาร์พี", "dogecoin": "โดจคอยน์",
    "crypto": "คริปโต", "cryptocurrency": "คริปโตเคอร์เรนซี", "blockchain": "บล็อกเชน",
    "usdt": "ยูเอสดีที", "usdc": "ยูเอสดีซี", "usd": "ยูเอสดี", "thb": "บาท",
    "binance": "ไบแนนซ์", "bitkub": "บิทคับ", "nasdaq": "แนสแด็ก",
    "dow jones": "ดาวโจนส์", "s&p 500": "เอสแอนด์พีห้าร้อย", "sp500": "เอสแอนด์พีห้าร้อย",
    "vram": "วีแรม", "nvme": "เอ็นวีเอ็มอี", "m.2": "เอ็มดอททู", "pcie": "พีซีไออี",
    "ddr4": "ดีดีอาร์โฟร์", "ddr5": "ดีดีอาร์ไฟฟ์", "am5": "เอเอ็มไฟฟ์",
    "rtx 4090": "อาร์ทีเอ็กซ์สี่ศูนย์เก้าศูนย์", "rtx 4080": "อาร์ทีเอ็กซ์สี่ศูนย์แปดศูนย์",
    "rtx 4070": "อาร์ทีเอ็กซ์สี่ศูนย์เจ็ดศูนย์", "rtx 4060": "อาร์ทีเอ็กซ์สี่ศูนย์หกศูนย์",
    "rtx 5090": "อาร์ทีเอ็กซ์ห้าศูนย์เก้าศูนย์", "rtx 5080": "อาร์ทีเอ็กซ์ห้าศูนย์แปดศูนย์",
    "rtx 5070": "อาร์ทีเอ็กซ์ห้าศูนย์เจ็ดศูนย์",

    # --- Gaming Platforms, Famous Games & Esports ---
    "epic games": "อีปิกเกมส์", "riot games": "ไรออตเกมส์", "riot": "ไรออต",
    "vanguard": "แวนการ์ด", "blizzard": "บลิซซาร์ด", "battle.net": "แบตเทิลเน็ต",
    "ubisoft": "ยูบิซอฟต์", "xbox game pass": "เอ็กซ์บ็อกซ์เกมพาส", "game pass": "เกมพาส",
    "nintendo switch": "นินเทนโดสวิตช์", "ps5": "พีเอสไฟฟ์", "ps4": "พีเอสโฟร์", "steam deck": "สตีมเด็ค",
    "cs2": "ซีเอสทู", "csgo": "ซีเอสโก", "cs:go": "ซีเอสโก",
    "counter-strike": "เคาน์เตอร์สไตรก์", "counter strike 2": "เคาน์เตอร์สไตรก์ทู",
    "marvel rivals": "มาร์เวลไรวัลส์", "rainbow six": "เรนโบว์ซิกซ์", "rainbow six siege": "เรนโบว์ซิกซ์ซีจ", "r6": "อาร์ซิกซ์",
    "escape from tarkov": "เอสเคปฟรอมทาร์คอฟ", "tarkov": "ทาร์คอฟ", "delta force": "เดลต้าฟอร์ซ",
    "helldivers": "เฮลล์ไดเวอร์ส", "helldivers 2": "เฮลล์ไดเวอร์สทู", "the finals": "เดอะไฟนอลส์",
    "warframe": "วอร์เฟรม", "destiny 2": "เดสทินีทู", "battlefield": "แบตเทิลฟิลด์", "halo": "เฮโล",
    "arena of valor": "อารีนาออฟแวลอร์", "aov": "เอโอวี", "tft": "ทีเอฟที", "teamfight tactics": "ทีมไฟต์แทคติกส์",
    "mobile legends": "โมบายล์เลเจนดส์", "mlbb": "เอ็มแอลบีบี", "hok": "เอชโอเค", "honor of kings": "ออเนอร์ออฟคิงส์",
    "wild rift": "ไวลด์ริฟต์", "starcraft": "สตาร์คราฟต์",
    "hogwarts legacy": "ฮอกวอตส์เลกาซี", "black myth wukong": "แบล็กมิธอู๋คง", "wukong": "อู๋คง",
    "palworld": "พาลเวิลด์", "baldur's gate 3": "บอลเดอร์สเกตทรี", "baldurs gate 3": "บอลเดอร์สเกตทรี",
    "witcher 3": "วิชเชอร์ทรี", "the witcher": "เดอะวิชเชอร์",
    "red dead redemption": "เรดเดดรีเดมป์ชัน", "rdr2": "อาร์ดีอาร์ทู", "skyrim": "สกายริม",
    "god of war": "ก๊อดออฟวอร์", "spider-man 2": "สไปเดอร์แมนทู", "sekiro": "เซกิโระ",
    "dark souls": "ดาร์กโซลส์", "bloodborne": "บลัดบอร์น", "ghost of tsushima": "โกสต์ออฟสึชิมะ",
    "elden ring nightreign": "เอลเดนริงไนต์เรน", "monster hunter wilds": "มอนสเตอร์ฮันเตอร์ไวลด์ส",
    "path of exile": "พาทออฟเอกซ์ไซล์", "poe2": "พีโออีทู", "hollow knight": "ฮอลโลว์ไนท์", "hades": "เฮดีส",
    "zenless zone zero": "เซนเลสโซนซีโร่", "zzz": "แซดแซดแซด", "wuthering waves": "วูเธอริงเวฟส์", "honkai": "ฮงไก",
    "gta online": "จีทีเอออนไลน์", "fivem": "ไฟฟ์เอ็ม", "terraria": "เทอร์ราเรีย", "stardew valley": "สตาร์ดิวแวลเลย์",
    "roblox studio": "โรบล็อกซ์สตูดิโอ", "lethal company": "ลีธัลคอมปานี", "phasmophobia": "ฟาสโมโฟเบีย",
    "dead by daylight": "เดดบายเดย์ไลท์", "dbd": "ดีบีดี", "left 4 dead": "เลฟต์โฟร์เดด", "l4d2": "แอลโฟร์ดีทู",
    "among us": "อะมังอัส", "fall guys": "ฟอลกายส์", "overcooked": "โอเวอร์คุกด์", "it takes two": "อิทเทกส์ทู",
    "ark": "อาร์ก", "subnautica": "ซับนอติกา", "the forest": "เดอะฟอเรสต์", "sons of the forest": "ซันส์ออฟเดอะฟอเรสต์",
    "ea fc": "อีเอเอฟซี", "fc 26": "เอฟซียี่สิบหก", "fc 25": "เอฟซียี่สิบห้า", "fc 24": "เอฟซียี่สิบสี่",
    "fifa": "ฟีฟ่า", "efootball": "อีฟุตบอล", "rocket league": "ร็อกเก็ตลีก",
    "forza horizon": "ฟอร์ซาฮอไรซัน", "gran turismo": "แกรนทูริสโม", "osu": "โอสุ",
    "identity v": "ไอเดนทิตีไฟฟ์", "pubg mobile": "พับจีโมบายล์",

    # --- Valorant Weapons, Ranks, Maps, Agents & Callouts ---
    "vandal": "แวนเดิล", "phantom": "แฟนทอม", "sheriff": "เชอริฟฟ์", "spectre": "สเปกเตอร์",
    "guardian": "การ์เดียน", "odin": "โอดิน", "marshal": "มาร์แชล", "outlaw": "เอาต์ลอว์",
    "classic": "คลาสสิก", "ghost": "โกสต์", "judge": "จัดจ์", "bulldog": "บูลด็อก",
    "radiant": "เรเดียนต์", "immortal": "อิมมอร์ทัล", "ascendant": "แอสเซนแดนต์",
    "diamond": "ไดมอนด์", "platinum": "แพลตตินัม", "silver": "ซิลเวอร์", "bronze": "บรอนซ์",
    "duelist": "ดูเอลลิสต์", "initiator": "อินิชิเอเตอร์", "sentinel": "เซนติเนล",
    "eco": "อีโค", "eco round": "อีโคราวด์", "force buy": "ฟอร์ซบาย",
    "spike": "สไปก์", "defuse": "ดิฟิวส์", "plant": "แพลนต์",
    "one tap": "วันแทป", "flick": "ฟลิก", "spray": "สเปรย์", "wallbang": "วอลล์แบง",
    "retake": "รีเทก", "peek": "พีก", "jiggle peek": "จิกเกิลพีก",
    "crosshair": "ครอสแฮร์", "valorant point": "วาโลแรนต์พอยต์", "vp": "วีพี",
    "ascent": "แอสเซ็นต์", "bind": "บายด์", "haven": "เฮเว่น", "split": "สะปลิต",
    "icebox": "ไอซ์บ็อกซ์", "breeze": "บรีส", "fracture": "แฟร็กเชอร์", "pearl": "เพิร์ล",
    "lotus": "โลตัส", "sunset": "ซันเซ็ต", "abyss": "อาบิส", "corrode": "คอร์โรด",
    "jett": "เจตต์", "reyna": "เรย์น่า", "raze": "เรซ", "neon": "นีออน",
    "yoru": "โยรุ", "iso": "ไอโซ", "clove": "โคลฟ", "omen": "โอเมน",
    "brimstone": "บริมสโตน", "viper": "ไวเปอร์", "astra": "แอสตร้า", "sova": "โซว่า",
    "skye": "สกาย", "fade": "เฟด", "gekko": "เก็กโกะ", "breach": "บรีช",
    "sage": "เซจ", "cypher": "ไซเฟอร์", "killjoy": "คิลจอย", "chamber": "แชมเบอร์",
    "deadlock": "เดดล็อก", "vyse": "ไวส์", "tejo": "เทโฮ", "waylay": "เวย์เลย์",
}

_SORTED_PHONETIC_KEYS = sorted(PHONETIC_REPLACEMENTS.keys(), key=len, reverse=True)
_PHONETIC_LOOKUP: Dict[str, str] = {k.lower(): v for k, v in PHONETIC_REPLACEMENTS.items()}
_PHONETIC_PATTERN = re.compile(
    r"(?<![a-zA-Z0-9])(" + "|".join(re.escape(k) for k in _SORTED_PHONETIC_KEYS) + r")(?![a-zA-Z0-9])",
    re.IGNORECASE,
)

_CLAUSE_BREAK_RE = re.compile(r"(ครับเจ้านาย|ครับท่าน|ครับผม|เรียบร้อยครับ)(?![,\.\?!…\s]*$)\s+")
_DUP_KHAP_THAN_RE = re.compile(r"ครับท่าน(?:\s*ครับท่าน|\s*ครับ)+")
_DUP_KHAP_RE = re.compile(r"ครับ(?:\s*ครับ)+")
_DUP_KHA_RE = re.compile(r"(ค่ะ|คะ)(?:\s*(?:ค่ะ|คะ))+")
# Catches awkward doubled 'ครับ' wrapping a short name/vocative like 'หวัดดีครับคุณตาลครับ' -> 'หวัดดีครับคุณตาล'
_DUP_VOCATIVE_KHAP_RE = re.compile(
    r"(นะครับ|ครับผม|ครับ)(\s*(?:คุณ|พี่|น้อง)?\s*[ก-๙a-zA-Z0-9._\-]{1,24})\s*(?:นะครับ|ครับ)(?=$|[\s,.\?!…])"
)


def dedupe_thai_polite_endings(text: str) -> str:
    """Collapses accidental doubled polite particles (e.g. 'ได้ครับครับ' -> 'ได้ครับ', 'หวัดดีครับคุณตาลครับ' -> 'หวัดดีครับคุณตาล')."""
    if not text:
        return ""
    out = _DUP_KHAP_THAN_RE.sub("ครับท่าน", text)
    out = _DUP_KHAP_RE.sub("ครับ", out)
    out = _DUP_VOCATIVE_KHAP_RE.sub(r"\1\2", out)
    return _DUP_KHA_RE.sub(r"\1", out)


_FRIEND_BOSS_SUFFIX_RE = re.compile(r"(นะครับ|ครับผม|ครับ)\s*(?:ท่าน|เจ้านาย)")


def sanitize_friend_reply(text: str) -> str:
    """Removes accidental owner-only polite endings ('ครับท่าน'/'ครับเจ้านาย') from friend replies while keeping normal nouns like 'ท่านดัมเบิลดอร์'."""
    if not text:
        return ""
    out = _FRIEND_BOSS_SUFFIX_RE.sub(r"\1", text)
    return dedupe_thai_polite_endings(out)


def apply_phonetic_dictionary(text: str) -> str:
    """Converts common English/tech/gaming/chord terms into natural Thai phonetics for edge-tts."""
    if not text:
        return ""
    return _PHONETIC_PATTERN.sub(
        lambda m: _PHONETIC_LOOKUP.get(m.group(0).lower(), m.group(0)),
        text,
    )


def enhance_thai_prosody(text: str) -> str:
    """
    Improves Thai breathing pauses and prosody for Gemini Native TTS (Charon) & Edge-TTS:
      1. Deduplicates repeated polite endings once at the start.
      2. Strips mid-sentence commas (,) so multilingual Gemini TTS does not apply an English continuation rise.
      3. Moves question-final 'ครับ' after 'เจ้านาย' ('...ไหมครับเจ้านาย' -> '...ไหม เจ้านายครับ')
         so question intonation lands on the short dead syllable 'ครับ' instead of pulling '-าย' upward.
      4. Separates mid-sentence 'ครับเจ้านาย' -> 'ครับ เจ้านาย' for a natural micro-pause.
    """
    if not text:
        return ""
    out = dedupe_thai_polite_endings(text)
    out = re.sub(r"\s*,\s*", " ", out)
    out = re.sub(
        r"(ไหม|มั้ย|หรือเปล่า|หรือไม่|ดีไหม|ได้ไหม)\s*(?:นะครับ|ครับ)\s*เจ้านาย\s*$",
        r"\1 เจ้านายครับ",
        out,
    )
    out = re.sub(r"(นะครับ|ครับผม|ครับ)เจ้านาย", r"\1 เจ้านาย", out)
    return re.sub(r"\s+", " ", out).strip()
