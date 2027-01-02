"""
jarvis_mobile_api.py
========================
Mobile API Module for JARVIS Expo Go App
Handles Voice (STT), Vision, Chat, and Autonomous Hands-Free Telephony (Incoming Calls).
"""

import os
import re
import sys
import time
import uuid
import logging
import asyncio
import threading
import subprocess
from typing import Optional, Dict, Any, List
from flask import Blueprint, request, jsonify, send_from_directory

logger = logging.getLogger("JarvisMobileAPI")
if not logger.handlers:
    h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s [MOBILE-API] %(levelname)s - %(message)s"))
    logger.addHandler(h)
    logger.setLevel(logging.INFO)

mobile_bp = Blueprint("mobile_api", __name__)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
MOBILE_CACHE_DIR = os.path.join(BASE_DIR, "mobile_cache")
os.makedirs(MOBILE_CACHE_DIR, exist_ok=True)

# ---------------------------------------------------------------------------
# PC Screen Lockdown State & Process Management
# ---------------------------------------------------------------------------
LOCKDOWN_PROCESS: Optional[subprocess.Popen] = None
LOCKDOWN_LOCK = threading.RLock()
LOCKDOWN_LOCK_FILE = os.path.join(BASE_DIR, "system_cache", "lockdown.lock")

def is_lockdown_active() -> bool:
    global LOCKDOWN_PROCESS
    with LOCKDOWN_LOCK:
        if LOCKDOWN_PROCESS is not None:
            if LOCKDOWN_PROCESS.poll() is None:
                return True
            else:
                LOCKDOWN_PROCESS = None

        if os.path.exists(LOCKDOWN_LOCK_FILE):
            try:
                with open(LOCKDOWN_LOCK_FILE, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                if content.startswith("LOCKED:"):
                    pid_str = content.split(":", 1)[1]
                    if pid_str.isdigit():
                        import psutil
                        if psutil.pid_exists(int(pid_str)):
                            return True
                        else:
                            try:
                                os.remove(LOCKDOWN_LOCK_FILE)
                            except Exception:
                                pass
                            return False
                    return True
            except Exception:
                pass

    return False

def trigger_pc_lockdown():
    global LOCKDOWN_PROCESS
    with LOCKDOWN_LOCK:
        if is_lockdown_active():
            return True, "🔒 หน้าจอคอมพิวเตอร์อยู่ในสถานะล็อกอยู่แล้วครับ"
        try:
            overlay_script = os.path.join(BASE_DIR, "modules", "lockdown_overlay.py")
            os.makedirs(os.path.dirname(LOCKDOWN_LOCK_FILE), exist_ok=True)
            python_exe = sys.executable
            LOCKDOWN_PROCESS = subprocess.Popen(
                [python_exe, overlay_script],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                text=True
            )
            with open(LOCKDOWN_LOCK_FILE, "w", encoding="utf-8") as f:
                f.write(f"LOCKED:{LOCKDOWN_PROCESS.pid}")
            logger.info(f"🚨 [LOCKDOWN] Engaged overlay process with PID: {LOCKDOWN_PROCESS.pid}")
            return True, "🔒 เปิดระบบล็อกหน้าจอ PC เรียบร้อยแล้วครับ"
        except Exception as e:
            logger.error(f"[LOCKDOWN] Trigger failed: {e}")
            return False, f"ล็อกหน้าจอไม่สำเร็จ: {e}"

def release_pc_lockdown(pin: str = None):
    global LOCKDOWN_PROCESS
    configured_pin = os.getenv("LOCKDOWN_PIN", "").strip()
    if not configured_pin:
        logger.warning("[LOCKDOWN] Remote unlock rejected: LOCKDOWN_PIN is not configured in environment.")
        return False, "❌ ยังไม่ได้ตั้งค่า LOCKDOWN_PIN ในไฟล์ .env จึงไม่อนุญาตให้ปลดล็อกระยะไกลครับ"
    if not pin or str(pin).strip() != str(configured_pin):
        logger.warning("[LOCKDOWN] Unlock attempt with invalid or missing PIN.")
        return False, "❌ รหัสความปลอดภัย (PIN) ไม่ถูกต้อง ไม่สามารถปลดล็อกได้"

    with LOCKDOWN_LOCK:
        target_pid = None
        if os.path.exists(LOCKDOWN_LOCK_FILE):
            try:
                with open(LOCKDOWN_LOCK_FILE, "r", encoding="utf-8") as f:
                    c = f.read().strip()
                if c.startswith("LOCKED:"):
                    p_str = c.split(":", 1)[1]
                    if p_str.isdigit():
                        target_pid = int(p_str)
            except Exception:
                pass
            try:
                with open(LOCKDOWN_LOCK_FILE, "w", encoding="utf-8") as f:
                    f.write("UNLOCK")
            except Exception:
                pass

        if LOCKDOWN_PROCESS is not None and LOCKDOWN_PROCESS.poll() is None:
            try:
                if LOCKDOWN_PROCESS.stdin and not LOCKDOWN_PROCESS.stdin.closed:
                    LOCKDOWN_PROCESS.stdin.write("UNLOCK\n")
                    LOCKDOWN_PROCESS.stdin.flush()
            except Exception:
                pass
            time.sleep(0.2)
            if LOCKDOWN_PROCESS.poll() is None:
                try:
                    LOCKDOWN_PROCESS.kill()
                except Exception:
                    pass

        if target_pid:
            try:
                import psutil
                if psutil.pid_exists(target_pid):
                    p = psutil.Process(target_pid)
                    p.kill()
            except Exception:
                pass

        try:
            if os.path.exists(LOCKDOWN_LOCK_FILE):
                os.remove(LOCKDOWN_LOCK_FILE)
        except Exception:
            pass

        LOCKDOWN_PROCESS = None
        logger.info("🔓 [LOCKDOWN] Screen unlocked successfully.")
        return True, "🔓 ปลดล็อกหน้าจอคอมพิวเตอร์เรียบร้อยแล้วครับ"


# ---------------------------------------------------------------------------
# Call State Management (Telephony & Hands-Free Loop)
# ---------------------------------------------------------------------------
CALL_STATE: Dict[str, Any] = {
    "call_id": None,
    "status": "idle",       # "idle", "ringing", "connected", "ended"
    "reason": "",
    "initial_message": "",
    "initial_audio_url": None,
    "created_at": 0.0,
    "last_activity": 0.0,
    "recent_bot_replies": [],
}

# ---------------------------------------------------------------------------
# Acoustic Self-Echo & Silence Suppression Helpers
# ---------------------------------------------------------------------------
def _estimate_tts_duration(text: str) -> float:
    """ประเมินระยะเวลาพูดของเสียง TTS ภาษาไทย (วินาที) เพื่อให้มือถือเว้นช่วง Guard Delay ได้ถูกต้อง"""
    if not text:
        return 1.5
    clean = re.sub(r'[^\w\s]', '', text).strip()
    return max(1.8, round(len(clean) * 0.08 + 0.8, 2))

def _remember_bot_reply(text: str) -> None:
    if not text:
        return
    replies = CALL_STATE.setdefault("recent_bot_replies", [])
    replies.append(text)
    if len(replies) > 8:
        CALL_STATE["recent_bot_replies"] = replies[-8:]

def _is_self_echo(user_text: str) -> bool:
    """
    Acoustic Self-Echo Suppression:
    ตรวจสอบว่าเสียงที่ STT จับได้ คือเสียงของ JARVIS เองที่เพิ่งดังออกจากลำโพงมือถือ
    หรือภาพหลอนจากความเงียบของ Whisper แล้วไมค์มือถือดูดกลับเข้ามาวนลูปหรือไม่
    """
    if not user_text:
        return False

    norm_user = re.sub(r'[\s\W_]+', '', user_text.lower())
    if len(norm_user) < 2:
        return False

    # 1. กรองภาพหลอนจาก Whisper เมื่อไมค์จับได้ความเงียบ (Silence Hallucinations)
    hallucinations = [
        "ขอบคุณสำหรับการรับชม",
        "ขอบคุณที่รับชม",
        "ขอบคุณที่ติดตาม",
        "ขอบคุณที่ดู",
        "ขอบพระคุณที่รับชม",
        "อย่าลืมกดติดตาม",
        "สวัสดีทุกคน",
        "ยินดีต้อนรับ",
        "thankyouforwatching",
        "thanksforwatching",
        "subtitlesby",
        "subscribe",
    ]
    for h in hallucinations:
        norm_h = re.sub(r'[\s\W_]+', '', h.lower())
        if norm_h and norm_h in norm_user:
            return True

    # 2. ข้อความทักทายหรือตอบรับมาตรฐานของระบบ
    canned_echoes = [
        "ขออภัยครับท่านผมฟังไม่ค่อยถนัด",
        "มีอะไรให้ผมรับใช้ไหมครับ",
        "มีอะไรให้ผมช่วยไหมครับ",
        "พร้อมรับคำสั่งแล้วครับท่าน",
        "สวัสดีครับท่านเจ้านาย",
        "liveพร้อมสนทนาเสียงสดแล้ว",
        "สั่งการได้ทันทีครับ",
        "ระบบประมวลผลขัดข้องชั่วคราว",
        "รับทราบครับท่าน",
        "รับทราบครับเจ้านาย",
    ]
    for canned in canned_echoes:
        norm_canned = re.sub(r'[\s\W_]+', '', canned.lower())
        if norm_user in norm_canned or (len(norm_canned) >= 6 and norm_canned in norm_user):
            return True

    # 3. เปรียบเทียบกับคำตอบที่ JARVIS เพิ่งพูดไปในสาย (Fuzzy & Substring Overlap)
    import difflib
    recent_replies = CALL_STATE.get("recent_bot_replies", [])
    for past in recent_replies:
        norm_past = re.sub(r'[\s\W_]+', '', past.lower())
        if not norm_past:
            continue

        if norm_user in norm_past or norm_past in norm_user:
            return True

        # ตรวจสอบความคล้ายคลึงทางข้อความ (Fuzzy Similarity >= 55%)
        similarity = difflib.SequenceMatcher(None, norm_user, norm_past).ratio()
        if similarity >= 0.55:
            return True

        # ตรวจสอบ Substring Overlap >= 60%
        if len(norm_user) >= 6 and len(norm_past) >= 6:
            for i in range(len(norm_user) - 5):
                gram = norm_user[i:i+6]
                if gram in norm_past:
                    match_len = 6
                    while i + match_len < len(norm_user) and norm_user[i:i+match_len+1] in norm_past:
                        match_len += 1
                    if (match_len / len(norm_user)) >= 0.60:
                        return True

    return False

# ---------------------------------------------------------------------------
# Helper: Whisper STT
# ---------------------------------------------------------------------------
def _transcribe_audio(audio_path: str) -> str:
    """ถอดเสียงจากไฟล์เสียงโดยใช้ Local STT"""
    try:
        from jarvis_stt_local import transcribe_audio
        text = transcribe_audio(audio_path)
        return text or ""
    except Exception as e:
        logger.error(f"Local STT error: {e}")
        return ""

# ---------------------------------------------------------------------------
# Helper: Gemini Native TTS (Iapetus + movie_warm DSP) with Edge-TTS Fallback
# ---------------------------------------------------------------------------
_MOBILE_TTS_ENGINE = None
_LAST_AUDIO_DURATIONS: Dict[str, float] = {}


def _get_mobile_tts_engine():
    global _MOBILE_TTS_ENGINE
    if _MOBILE_TTS_ENGINE is None:
        from local_engine import TTSModule
        _MOBILE_TTS_ENGINE = TTSModule()
    return _MOBILE_TTS_ENGINE


def _wav_duration_seconds(wav_bytes: bytes) -> Optional[float]:
    try:
        import io
        import wave
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            rate = float(wf.getframerate() or 0)
            if rate > 0:
                return round(wf.getnframes() / rate, 2)
    except Exception:
        pass
    return None


def _get_audio_duration(audio_url: Optional[str], fallback_text: str) -> float:
    if audio_url:
        fn = os.path.basename(audio_url)
        dur = _LAST_AUDIO_DURATIONS.get(fn)
        if dur and dur > 0:
            return dur
    return _estimate_tts_duration(fallback_text)


def _generate_tts_audio(text: str) -> Optional[str]:
    """
    สังเคราะห์เสียงตอบกลับสำหรับแอปมือถือ:
      1) Primary: Gemini Native TTS (Iapetus + movie_warm DSP tone shaper) -> .wav
      2) Fallback: Edge-TTS (th-TH-NiwatNeural) -> .mp3 หาก Gemini TTS ไม่พร้อมใช้งาน
    """
    if not text:
        return None
    clean_text = text.replace("*", "").replace("#", "").replace("`", "").strip()
    if len(clean_text) > 400:
        clean_text = clean_text[:397] + "..."

    # 1. Primary: Gemini Native TTS (Iapetus + movie_warm)
    try:
        engine = _get_mobile_tts_engine()
        engine._is_generating = True
        try:
            wav_bytes = engine._synthesize_gemini_wav_bytes(clean_text, timeout=12.0)
        finally:
            engine._is_generating = False

        if wav_bytes and len(wav_bytes) > 44:
            filename = f"tts_{uuid.uuid4().hex[:8]}.wav"
            filepath = os.path.join(MOBILE_CACHE_DIR, filename)
            with open(filepath, "wb") as f:
                f.write(wav_bytes)
            dur = _wav_duration_seconds(wav_bytes)
            if dur:
                if len(_LAST_AUDIO_DURATIONS) > 64:
                    _LAST_AUDIO_DURATIONS.clear()
                _LAST_AUDIO_DURATIONS[filename] = dur
            logger.info(
                f"[MOBILE TTS] Gemini Native ({engine.gemini_voice}) -> {filename} "
                f"({len(wav_bytes)} bytes, {dur or '?'}s)"
            )
            return f"/api/mobile/audio/{filename}"
    except Exception as g_exc:
        logger.warning(f"[MOBILE TTS] Gemini Native TTS unavailable, falling back to Edge-TTS: {g_exc}")

    # 2. Fallback: Edge-TTS (th-TH-NiwatNeural)
    try:
        # pyrefly: ignore [missing-import]
        import edge_tts
        filename = f"tts_{uuid.uuid4().hex[:8]}.mp3"
        filepath = os.path.join(MOBILE_CACHE_DIR, filename)

        async def _save():
            comm = edge_tts.Communicate(clean_text, "th-TH-NiwatNeural", rate="+0%")
            await comm.save(filepath)

        asyncio.run(_save())
        if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
            logger.info(f"[MOBILE TTS] Fallback Edge-TTS -> {filename}")
            return f"/api/mobile/audio/{filename}"
    except Exception as e:
        logger.error(f"TTS generation error: {e}")
    return None

# ---------------------------------------------------------------------------
# Telephony Service Functions
# ---------------------------------------------------------------------------
def trigger_call_to_boss(reason: str, message: str = "") -> dict:
    """
    สั่งให้ J.A.R.V.I.S. ยิงสายเรียกเข้าไปยังมือถือของเจ้านาย
    :param reason: เหตุผลที่โทรหา เช่น "รันสคริปต์เสร็จแล้วครับท่าน"
    :param message: ข้อความเปิดการสนทนา
    """
    call_id = uuid.uuid4().hex[:8]
    initial_msg = message or f"ขออภัยที่รบกวนครับท่านเจ้านาย {reason} มีคำสั่งให้ผมดำเนินการต่อเลยไหมครับ?"
    _remember_bot_reply(initial_msg)
    audio_url = _generate_tts_audio(initial_msg)
    
    CALL_STATE["call_id"] = call_id
    CALL_STATE["status"] = "ringing"
    CALL_STATE["reason"] = reason
    CALL_STATE["initial_message"] = initial_msg
    CALL_STATE["initial_audio_url"] = audio_url
    CALL_STATE["created_at"] = time.time()
    CALL_STATE["last_activity"] = time.time()
    
    logger.info(f"[CALL DISPATCHER] Initiated Outbound Call: call_id={call_id}, reason='{reason}'")
    return CALL_STATE

# ---------------------------------------------------------------------------
# Audio Serving Route
# ---------------------------------------------------------------------------
@mobile_bp.route("/api/mobile/audio/<filename>", methods=["GET"])
def get_mobile_audio(filename):
    """สตรีมไฟล์เสียง .wav (Gemini Native TTS) หรือ .mp3 (Edge-TTS fallback) ไปยังมือถือ"""
    mime = "audio/wav" if str(filename).lower().endswith(".wav") else "audio/mpeg"
    return send_from_directory(MOBILE_CACHE_DIR, filename, mimetype=mime)

# ---------------------------------------------------------------------------
# Telephony Endpoints
# ---------------------------------------------------------------------------
@mobile_bp.route("/api/mobile/call_status", methods=["GET"])
def get_call_status():
    """
    มือถือดึงข้อมูลสถานะสายโทรศัพท์แบบ Real-time
    """
    # Auto-timeout ringing after 60s
    if CALL_STATE["status"] == "ringing" and (time.time() - CALL_STATE["created_at"] > 60):
        CALL_STATE["status"] = "idle"
        logger.info("[CALL DISPATCHER] Call timed out (missed call).")

    return jsonify({
        "status": "success",
        "call_id": CALL_STATE["call_id"],
        "call_status": CALL_STATE["status"],
        "reason": CALL_STATE["reason"],
        "initial_message": CALL_STATE["initial_message"],
        "initial_audio_url": CALL_STATE["initial_audio_url"],
        "is_locked": is_lockdown_active(),
    })

@mobile_bp.route("/api/mobile/call_trigger", methods=["POST"])
def api_call_trigger():
    """
    Endpoint ให้ระบบภายในสั่งโทรหามือถือ
    JSON: { "reason": "...", "message": "..." }
    """
    data = request.get_json(silent=True) or {}
    reason = data.get("reason", "มีรายงานสำคัญจากระบบครับ")
    msg = data.get("message", "")
    res = trigger_call_to_boss(reason, msg)
    return jsonify({"status": "success", "call": res})

@mobile_bp.route("/api/mobile/call_answer", methods=["POST"])
def api_call_answer():
    """
    เจ้านายกดปุ่มรับสายบนมือถือ
    """
    CALL_STATE["status"] = "connected"
    CALL_STATE["last_activity"] = time.time()
    logger.info(f"[CALL DISPATCHER] Boss answered call: {CALL_STATE['call_id']}")
    return jsonify({
        "status": "success",
        "call_status": "connected",
        "initial_message": CALL_STATE["initial_message"],
        "initial_audio_url": CALL_STATE["initial_audio_url"],
    })

@mobile_bp.route("/api/mobile/call_hangup", methods=["POST"])
def api_call_hangup():
    """
    เจ้านายกดวางสาย หรือระบบตัดสาย
    """
    logger.info(f"[CALL DISPATCHER] Call ended: {CALL_STATE['call_id']}")
    CALL_STATE["status"] = "idle"
    CALL_STATE["call_id"] = None
    CALL_STATE["reason"] = ""
    CALL_STATE["recent_bot_replies"] = []
    return jsonify({"status": "success", "call_status": "idle"})

@mobile_bp.route("/api/mobile/call_turn", methods=["POST"])
def api_call_turn():
    """
    รอบการสนทนาสดในสาย (Hands-Free Loop Turn):
    รับไฟล์เสียงพูดจากมือถือ -> ถอดเสียง STT -> ตรวจจับและระงับ Acoustic Self-Echo -> ส่ง LLM -> คืนค่าเสียงตอบกลับ
    """
    CALL_STATE["last_activity"] = time.time()
    audio_file = request.files.get("audio")
    json_data = request.get_json(silent=True) or {}
    text_input = (request.form.get("text", "") or json_data.get("text", "")).strip()

    if audio_file:
        audio_filename = f"call_voice_{uuid.uuid4().hex[:6]}.m4a"
        audio_path = os.path.join(MOBILE_CACHE_DIR, audio_filename)
        audio_file.save(audio_path)
        logger.info(f"[CALL TURN] Received voice: {audio_filename}")
        
        try:
            stt_text = _transcribe_audio(audio_path)
            if stt_text:
                text_input = stt_text.strip()
            else:
                text_input = ""
        finally:
            if os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except Exception:
                    pass

    # 1. จัดการกรณีเงียบ หรือไม่มีเสียงพูด (Silence Handling)
    # คืนค่าเงียบเพื่อป้องกันการตอบซ้ำเอง (Anti-Infinite Loop)
    if not text_input:
        logger.info("[CALL TURN] Silent / Inaudible audio — listening continuously without speaking.")
        return jsonify({
            "status": "success",
            "call_status": "connected",
            "user_text": "",
            "reply": "",
            "audio_url": None,
            "estimated_duration": 0,
            "is_silent_turn": True,
            "is_hangup": False
        })

    # 2. ตรวจจับและระงับเสียงสะท้อนตัวเอง (Acoustic Self-Echo Suppression)
    if _is_self_echo(text_input):
        logger.warning(f"[CALL TURN] 🔇 Suppressed acoustic self-echo from speaker: '{text_input}' — ignored.")
        return jsonify({
            "status": "success",
            "call_status": "connected",
            "user_text": "",
            "reply": "",
            "audio_url": None,
            "estimated_duration": 0,
            "is_silent_turn": True,
            "is_hangup": False
        })

    logger.info(f"[CALL TURN] 👤 Boss said: '{text_input}'")

    # 3. ตรวจสอบเจตนาวางสาย
    hangup_keywords = ["วางสาย", "แค่นี้แหละ", "ขอบใจ", "ขอบคุณมาก", "พอแล้ว", "บาย", "ไม่มีอะไรแล้ว", "goodbye", "bye", "hang up", "เลิกคุย"]
    is_hangup = any(kw in text_input.lower() for kw in hangup_keywords)

    if is_hangup:
        farewell = "รับทราบครับเจ้านาย ขอให้มีความสุขกับกิจกรรมครับ แล้วผมจะดูแลระบบที่นี่ให้ครับ"
        _remember_bot_reply(farewell)
        audio_url = _generate_tts_audio(farewell)
        duration = _get_audio_duration(audio_url, farewell)
        CALL_STATE["status"] = "ended"
        return jsonify({
            "status": "success",
            "call_status": "ended",
            "user_text": text_input,
            "reply": farewell,
            "audio_url": audio_url,
            "estimated_duration": duration,
            "is_silent_turn": False,
            "is_hangup": True
        })

    # 4. ประมวลผลคำสั่งผ่าน Core LLM via ServiceRegistry (breaks Circular Cycle #10 with jarvis.py)
    try:
        from jarvis_core.event_bus import get_service_registry

        handle_chat_logic = get_service_registry().get("handle_chat_logic")
        if not callable(handle_chat_logic):
            raise RuntimeError("handle_chat_logic not registered in ServiceRegistry")
        # Use fast voice style + remember live call context cleanly
        voice_thread_id = "live_voice_session"
        voice_prompt = _build_thread_context_prompt(
            voice_thread_id,
            text_input,
            max_messages=10,
            max_chars=2400,
            for_voice=True,
        )
        raw_res = handle_chat_logic({"message": voice_prompt, "channel": "mobile", "voice_mode": True})
        if hasattr(raw_res, "get_json"):
            res_data = raw_res.get_json() or {}
        elif isinstance(raw_res, tuple) and hasattr(raw_res[0], "get_json"):
            res_data = raw_res[0].get_json() or {}
        elif isinstance(raw_res, dict):
            res_data = raw_res
        else:
            res_data = {}

        raw_reply = res_data.get("response") or res_data.get("reply") or res_data.get("message") or "ครับท่าน"
        reply = _polish_conversational_reply(raw_reply, for_voice=True)
        _append_chat_message(voice_thread_id, "user", text_input)
        _append_chat_message(voice_thread_id, "assistant", reply)
        _remember_bot_reply(reply)
        audio_url = _generate_tts_audio(reply)
        duration = _get_audio_duration(audio_url, reply)

        return jsonify({
            "status": "success",
            "call_status": "connected",
            "user_text": text_input,
            "reply": reply,
            "audio_url": audio_url,
            "estimated_duration": duration,
            "is_silent_turn": False,
            "is_hangup": False
        })
    except Exception as e:
        logger.error(f"[CALL TURN ERROR]: {e}")
        err_reply = "ระบบประมวลผลขัดข้องชั่วคราวครับท่าน"
        _remember_bot_reply(err_reply)
        return jsonify({
            "status": "success",
            "call_status": "connected",
            "user_text": text_input,
            "reply": err_reply,
            "audio_url": _generate_tts_audio(err_reply),
            "estimated_duration": 2.2,
            "is_silent_turn": False,
            "is_hangup": False
        })

# ---------------------------------------------------------------------------
# Standard Mobile Chat / Vision API Endpoint
# ---------------------------------------------------------------------------
_ROBOTIC_CLOSING_PATTERNS = [
    r"(?:\n+|\s+)(?:หาก|ถ้า)ต้องการ(?:แก้ไข|ปรับแสง|เพิ่มรายละเอียด|สร้างภาพใหม่|ให้ช่วย|ข้อมูล|อะไร)?[^\n]{0,80}(?:แจ้งได้เลย|บอกได้เลย|บอกผมได้เลย|สั่งได้เลย)[^\n]*$",
    r"(?:\n+|\s+)(?:มีอะไรให้ผมช่วยเพิ่มเติมไหม|ยินดีให้บริการครับ|พร้อมช่วยเหลือเสมอครับ)[^\n]*$",
    r"(?:\n+|\s+)หากมีคำถามเพิ่มเติม[^\n]*$",
]

_NATURAL_STYLE_DIRECTIVE = (
    "[โหมดสนทนาธรรมชาติ: ตอบเป็นภาษาไทยเท่านั้น (ยกเว้นชื่อรุ่นหรือศัพท์เทคนิคภาษาอังกฤษ) ห้ามตอบเป็นภาษาจีน "
    "คุณคือ J.A.R.V.I.S. ผู้ช่วยส่วนตัวที่รันอยู่บนคอมพิวเตอร์ที่บ้านของเจ้านาย (ซาเนียร์) ไม่ใช่ร้านซ่อมคอมหรือฝ่ายบริการลูกค้า "
    "หากเจ้านายพูดว่า 'ฝากคอม/ดูแลคอม/ฝากเครื่อง' หมายถึงให้เฝ้าระวังระบบที่บ้านขณะเจ้านายไม่อยู่ (ห้ามถามเรื่องส่งคืนเครื่อง) "
    "ตอบแบบ J.A.R.V.I.S. ที่คุยคล่อง สุขุม มีไหวพริบ กระชับ เรียก 'ท่าน' หรือ 'เจ้านาย' ลงท้าย 'ครับ/ครับท่าน' "
    "ห้ามเดาตัวเลข CPU/RAM เอง และให้พูดตัวเลข CPU/RAM เฉพาะเมื่อเจ้านายถามเรื่องสถานะเครื่องหรือฝากดูแลคอมเท่านั้น (ถ้าแค่เรียกชื่อหรือทักทาย ห้ามรายงาน CPU/RAM เอง) "
    "ห้ามใช้ประโยคปิดท้ายซ้ำซากอย่าง 'หากต้องการเพิ่มเติมแจ้งได้เลย' หรือ 'ยินดีช่วยเหลือ']"
)

_VOICE_STYLE_DIRECTIVE = (
    "[โหมดคุยเสียงสด: ตอบเป็นภาษาไทยเท่านั้น ห้ามตอบเป็นภาษาจีน ตอบสั้น 1-2 ประโยคแบบคนคุยโทรศัพท์จริง "
    "คุณคือ J.A.R.V.I.S. บนคอมพิวเตอร์ที่บ้านของเจ้านาย ไม่ใช่ร้านซ่อม "
    "หากเจ้านายแค่เรียกชื่อเช่น 'จาร์วิส' หรือทักทาย ให้ขานรับสั้นๆ เช่น 'ครับท่าน มีอะไรให้ผมช่วยครับ' ห้ามรายงาน CPU/RAM เองเด็ดขาด "
    "พูดตัวเลข CPU/RAM จากค่าจริงด้านล่างเฉพาะเมื่อเจ้านายถามเรื่องสถานะเครื่อง/คอมเท่านั้น ห้ามเดาตัวเลขเอง "
    "เรียก 'ท่าน/เจ้านาย' ลงท้าย 'ครับ/ครับท่าน' ภาษาพูดลื่นๆ ห้ามใช้ Markdown ** bullet อีโมจิ หรือประโยคปิดท้ายซ้ำซาก]"
)


def _live_host_snapshot() -> str:
    """Return concise real CPU/RAM snapshot so the LLM never hallucinates 100% CPU."""
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.08)
        vm = psutil.virtual_memory()
        free_gb = vm.available / (1024 ** 3)
        return f"[สถานะเครื่องจริงอ้างอิง (ใช้เฉพาะตอนถูกถามเรื่องเครื่อง/CPU/RAM เท่านั้น): CPU {cpu:.0f}% | RAM {vm.percent:.0f}% (ว่าง {free_gb:.1f} GB)]"
    except Exception:
        return "[สถานะเครื่องจริงตอนนี้: ไม่สามารถอ่านค่า CPU/RAM ได้ในจังหวะนี้ — ห้ามเดาตัวเลขเอง]"


def _polish_conversational_reply(text: str, for_voice: bool = False) -> str:
    """
    Removes robotic boilerplate closings and (for voice) strips Markdown so
    replies feel natural, crisp, and humanlike while preserving <img> tags.
    """
    if not text or not isinstance(text, str):
        return ""

    # Preserve generated <img> tags intact
    img_tags: List[str] = []
    def _stash_img(m: re.Match) -> str:
        img_tags.append(m.group(0))
        return f" __JARVIS_IMG_{len(img_tags) - 1}__ "

    out = re.sub(r"<img\s+[^>]*>", _stash_img, text.strip(), flags=re.IGNORECASE)

    # Strip robotic closing fluff
    for pat in _ROBOTIC_CLOSING_PATTERNS:
        out = re.sub(pat, "", out, flags=re.IGNORECASE).strip()

    if for_voice:
        # Remove markdown artifacts and emoji clutter for natural TTS speech
        out = re.sub(r"\*\*([^*]+)\*\*", r"\1", out)
        out = re.sub(r"\*([^*]+)\*", r"\1", out)
        out = re.sub(r"`([^`]+)`", r"\1", out)
        out = re.sub(r"^#{1,6}\s*", "", out, flags=re.MULTILINE)
        out = re.sub(r"^\s*[-•*]\s+", "", out, flags=re.MULTILINE)
        out = re.sub(r"\s+", " ", out).strip()

    for idx, tag in enumerate(img_tags):
        out = out.replace(f"__JARVIS_IMG_{idx}__", f"\n{tag}").strip()
    return out or text.strip()


def _get_threads_db_path() -> str:
    try:
        from jarvis_core.database import JARVIS_DB_PATH
        return JARVIS_DB_PATH
    except Exception:
        return os.path.join(BASE_DIR, "data", "jarvis.db")


def _init_chat_threads_db(db_path: Optional[str] = None) -> str:
    path = db_path or _get_threads_db_path()
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    from jarvis_core.database import ThreadSafeDB
    with ThreadSafeDB.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mobile_chat_threads (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS mobile_chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                thread_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                has_image INTEGER DEFAULT 0,
                has_file INTEGER DEFAULT 0,
                created_at REAL NOT NULL,
                FOREIGN KEY (thread_id) REFERENCES mobile_chat_threads(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_mobile_msgs_thread ON mobile_chat_messages(thread_id, id)"
        )
    return path


def _make_thread_title(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    cleaned = re.sub(r"<img[^>]*>", "", cleaned, flags=re.IGNORECASE).strip()
    if not cleaned:
        return "แชทใหม่"
    return cleaned[:38] + ("…" if len(cleaned) > 38 else "")


def _ensure_chat_thread(thread_id: Optional[str] = None, initial_title: str = "แชทใหม่", db_path: Optional[str] = None) -> str:
    path = _init_chat_threads_db(db_path)
    from jarvis_core.database import ThreadSafeDB
    tid = (thread_id or "").strip() or f"chat_{uuid.uuid4().hex[:10]}"
    now = time.time()
    with ThreadSafeDB.connect(path) as conn:
        row = conn.execute("SELECT id FROM mobile_chat_threads WHERE id = ?", (tid,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO mobile_chat_threads (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (tid, _make_thread_title(initial_title), now, now),
            )
    return tid


def _append_chat_message(
    thread_id: str,
    role: str,
    content: str,
    has_image: bool = False,
    has_file: bool = False,
    db_path: Optional[str] = None,
) -> None:
    path = _init_chat_threads_db(db_path)
    from jarvis_core.database import ThreadSafeDB
    now = time.time()
    text_val = str(content or "").strip()
    with ThreadSafeDB.connect(path) as conn:
        row = conn.execute("SELECT title FROM mobile_chat_threads WHERE id = ?", (thread_id,)).fetchone()
        if not row:
            title = _make_thread_title(text_val) if role == "user" else "แชทใหม่"
            conn.execute(
                "INSERT INTO mobile_chat_threads (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (thread_id, title, now, now),
            )
        elif role == "user" and row[0] in ("แชทใหม่", "New Chat", ""):
            conn.execute(
                "UPDATE mobile_chat_threads SET title = ?, updated_at = ? WHERE id = ?",
                (_make_thread_title(text_val), now, thread_id),
            )
        else:
            conn.execute(
                "UPDATE mobile_chat_threads SET updated_at = ? WHERE id = ?",
                (now, thread_id),
            )
        conn.execute(
            """
            INSERT INTO mobile_chat_messages (thread_id, role, content, has_image, has_file, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (thread_id, role, text_val, 1 if has_image else 0, 1 if has_file else 0, now),
        )


def _get_thread_messages(thread_id: str, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    path = _init_chat_threads_db(db_path)
    from jarvis_core.database import ThreadSafeDB
    with ThreadSafeDB.connect(path) as conn:
        rows = conn.execute(
            """
            SELECT id, role, content, has_image, has_file, created_at
            FROM mobile_chat_messages
            WHERE thread_id = ?
            ORDER BY id ASC
            """,
            (thread_id,),
        ).fetchall()
    return [
        {
            "id": r[0],
            "sender": "user" if r[1] == "user" else "jarvis",
            "role": r[1],
            "text": r[2],
            "has_image": bool(r[3]),
            "has_file": bool(r[4]),
            "created_at": r[5],
        }
        for r in rows
    ]


def _build_thread_context_prompt(
    thread_id: str,
    current_text: str,
    max_messages: int = 24,
    max_chars: int = 7000,
    for_voice: bool = False,
    db_path: Optional[str] = None,
) -> str:
    """
    Prepends prior turns from the active chat thread + natural conversational
    style directive so J.A.R.V.I.S. remembers everything and talks fluently.
    """
    directive = _VOICE_STYLE_DIRECTIVE if for_voice else _NATURAL_STYLE_DIRECTIVE
    telemetry_line = _live_host_snapshot()
    history = _get_thread_messages(thread_id, db_path=db_path)
    if not history:
        return f"{directive}\n{telemetry_line}\nข้อความล่าสุดของเจ้านาย: {current_text}"
    recent = history[-max_messages:]
    lines: List[str] = []
    total = 0
    for m in reversed(recent):
        speaker = "เจ้านาย" if m["role"] == "user" else "J.A.R.V.I.S."
        txt = re.sub(r"<img[^>]*>", "[รูปภาพที่สร้างแล้ว]", m["text"], flags=re.IGNORECASE).strip()
        if len(txt) > 900:
            txt = txt[:900] + "…"
        line = f"{speaker}: {txt}"
        if total + len(line) > max_chars and lines:
            break
        lines.append(line)
        total += len(line)
    lines.reverse()
    context_block = "\n".join(lines)
    return (
        f"{directive}\n"
        f"{telemetry_line}\n"
        "[บริบทความจำจากแชทนี้ก่อนหน้า — ใช้ตอบต่อเนื่องให้สอดคล้องกับสิ่งที่คุยกันแล้วทั้งหมด]\n"
        f"{context_block}\n"
        "[สิ้นสุดบริบทก่อนหน้า]\n\n"
        f"ข้อความล่าสุดของเจ้านาย: {current_text}"
    )


@mobile_bp.route("/api/mobile/threads", methods=["GET"])
def mobile_list_threads():
    """ดึงรายการประวัติแชททั้งหมดแบบเรียงจากล่าสุด"""
    try:
        path = _init_chat_threads_db()
        from jarvis_core.database import ThreadSafeDB
        with ThreadSafeDB.connect(path) as conn:
            rows = conn.execute(
                """
                SELECT
                    t.id,
                    t.title,
                    t.created_at,
                    t.updated_at,
                    COUNT(m.id) AS msg_count,
                    (SELECT content FROM mobile_chat_messages lm WHERE lm.thread_id = t.id ORDER BY lm.id DESC LIMIT 1) AS last_msg
                FROM mobile_chat_threads t
                LEFT JOIN mobile_chat_messages m ON m.thread_id = t.id
                GROUP BY t.id
                ORDER BY t.updated_at DESC
                LIMIT 100
                """
            ).fetchall()
        threads = [
            {
                "id": r[0],
                "title": r[1],
                "created_at": r[2],
                "updated_at": r[3],
                "message_count": r[4] or 0,
                "preview": re.sub(r"<img[^>]*>", "[รูปภาพ]", (r[5] or ""), flags=re.IGNORECASE).strip()[:72],
            }
            for r in rows
        ]
        return jsonify({"status": "success", "threads": threads})
    except Exception as e:
        logger.error(f"List threads failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/threads", methods=["POST"])
def mobile_create_thread():
    """สร้างห้องแชทใหม่"""
    try:
        data = request.get_json(silent=True) or {}
        title = (data.get("title") or "แชทใหม่").strip()
        tid = _ensure_chat_thread(initial_title=title)
        return jsonify({"status": "success", "thread": {"id": tid, "title": _make_thread_title(title), "message_count": 0, "preview": ""}})
    except Exception as e:
        logger.error(f"Create thread failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/threads/<thread_id>", methods=["GET"])
def mobile_get_thread(thread_id: str):
    """ดึงประวัติข้อความทั้งหมดในห้องแชทที่เลือก"""
    try:
        path = _init_chat_threads_db()
        from jarvis_core.database import ThreadSafeDB
        with ThreadSafeDB.connect(path) as conn:
            trow = conn.execute(
                "SELECT id, title, created_at, updated_at FROM mobile_chat_threads WHERE id = ?",
                (thread_id,),
            ).fetchone()
        if not trow:
            return jsonify({"status": "error", "message": "Thread not found"}), 404
        messages = _get_thread_messages(thread_id)
        return jsonify({
            "status": "success",
            "thread": {
                "id": trow[0],
                "title": trow[1],
                "created_at": trow[2],
                "updated_at": trow[3],
            },
            "messages": messages,
        })
    except Exception as e:
        logger.error(f"Get thread failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/threads/<thread_id>", methods=["DELETE"])
def mobile_delete_thread(thread_id: str):
    """ลบห้องแชทและข้อความทั้งหมดในห้องนั้น"""
    try:
        path = _init_chat_threads_db()
        from jarvis_core.database import ThreadSafeDB
        with ThreadSafeDB.connect(path) as conn:
            conn.execute("DELETE FROM mobile_chat_messages WHERE thread_id = ?", (thread_id,))
            conn.execute("DELETE FROM mobile_chat_threads WHERE id = ?", (thread_id,))
        return jsonify({"status": "success", "deleted_id": thread_id})
    except Exception as e:
        logger.error(f"Delete thread failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/converse", methods=["POST"])
def mobile_converse():
    """
    รับคำสั่งจากมือถือ (Voice, Vision, Text) พร้อมระบบแยกห้องแชทและความจำต่อเนื่องทั้งแชท
    รองรับพารามิเตอร์ speak และ thread_id
    """
    logger.info("Received request from Mobile App.")
    
    json_data = request.get_json(silent=True) or {}
    text_input = (request.form.get("text", "") or json_data.get("text", "")).strip()
    incoming_thread_id = (request.form.get("thread_id", "") or json_data.get("thread_id", "")).strip()
    audio_file = request.files.get("audio")
    image_file = request.files.get("image")

    # กำหนดว่าจะสังเคราะห์เสียงพูดตอบกลับหรือไม่ (Default: ถ้าส่งไฟล์เสียงมาให้ตอบเป็นเสียง ถ้าเป็นข้อความตัวหนังสือให้ตอบแบบเงียบ)
    raw_speak = request.form.get("speak", json_data.get("speak", None))
    if raw_speak is not None:
        should_speak = str(raw_speak).lower() in ["true", "1", "yes"]
    else:
        should_speak = bool(audio_file)
    
    if audio_file:
        audio_filename = f"mobile_voice_{uuid.uuid4().hex[:6]}.m4a"
        audio_path = os.path.join(MOBILE_CACHE_DIR, audio_filename)
        audio_file.save(audio_path)
        logger.info(f"Processing audio: {audio_filename}")
        
        stt_text = _transcribe_audio(audio_path)
        if not stt_text:
            return jsonify({"status": "error", "message": "ไม่สามารถถอดเสียงได้ครับ"}), 400
        text_input = stt_text
        
    doc_file = request.files.get("file")
    image_path = None
    
    if image_file:
        import base64
        image_bytes = image_file.read()
        try:
            from PIL import Image
            import io
            p_img = Image.open(io.BytesIO(image_bytes))
            if p_img.mode in ("RGBA", "P"):
                p_img = p_img.convert("RGB")
            p_img.thumbnail((800, 800), Image.Resampling.LANCZOS)
            out_buf = io.BytesIO()
            p_img.save(out_buf, format="JPEG", quality=70, optimize=True)
            image_b64 = base64.b64encode(out_buf.getvalue()).decode("utf-8")
        except Exception:
            image_b64 = base64.b64encode(image_bytes).decode("utf-8")
        image_filename = f"mobile_vision_{uuid.uuid4().hex[:6]}.jpg"
        image_path = os.path.join(MOBILE_CACHE_DIR, image_filename)
        with open(image_path, "wb") as f:
            f.write(image_bytes)
        logger.info(f"Saved vision image: {image_filename}")
        
        prompt = text_input or "เจ้านายส่งรูปภาพนี้มาจากสมาร์ตโฟน ช่วยตรวจสอบและวิเคราะห์รายละเอียดของภาพนี้ให้เจ้านายอย่างละเอียดครับ"
        thread_id = _ensure_chat_thread(incoming_thread_id, initial_title=text_input or "วิเคราะห์รูปภาพ")
        prompt_with_memory = _build_thread_context_prompt(thread_id, prompt)
        try:
            from jarvis_core.event_bus import get_service_registry

            handle_chat_logic = get_service_registry().get("handle_chat_logic")
            if not callable(handle_chat_logic):
                raise RuntimeError("handle_chat_logic not registered in ServiceRegistry")
            payload = {
                "message": prompt_with_memory,
                "image": image_b64,
                "channel": "mobile"
            }
            raw_res = handle_chat_logic(payload)
            if hasattr(raw_res, "get_json"):
                res_data = raw_res.get_json() or {}
            elif isinstance(raw_res, tuple) and hasattr(raw_res[0], "get_json"):
                res_data = raw_res[0].get_json() or {}
            elif isinstance(raw_res, dict):
                res_data = raw_res
            else:
                res_data = {}
            ai_response = res_data.get("response") or res_data.get("reply") or res_data.get("message") or "วิเคราะห์เสร็จสิ้นครับ"
            _append_chat_message(thread_id, "user", text_input or "ส่งรูปภาพ", has_image=True)
            _append_chat_message(thread_id, "assistant", ai_response)
            audio_url = _generate_tts_audio(ai_response) if should_speak else None
            return jsonify({
                "status": "success",
                "thread_id": thread_id,
                "user_text": text_input or "ส่งรูปภาพ",
                "reply": ai_response,
                "audio_url": audio_url,
                "has_image": True
            })
        except Exception as vision_err:
            logger.error(f"Vision analysis failed: {vision_err}")
            text_input = f"[รูปภาพ: {image_filename}] {prompt}"

    if doc_file:
        raw_doc_name = os.path.basename(doc_file.filename or "document.txt")
        safe_doc_name = re.sub(r"[^a-zA-Z0-9ก-๙._\-]", "_", raw_doc_name).lstrip(".") or "document.txt"
        doc_filename = f"mobile_doc_{uuid.uuid4().hex[:6]}_{safe_doc_name}"
        doc_path = os.path.realpath(os.path.join(MOBILE_CACHE_DIR, doc_filename))
        if os.path.commonpath([os.path.realpath(MOBILE_CACHE_DIR), doc_path]) != os.path.realpath(MOBILE_CACHE_DIR):
            return jsonify({"status": "error", "message": "Invalid document filename."}), 400
        doc_file.save(doc_path)
        logger.info(f"Saved doc file: {doc_filename}")
        
        doc_text = ""
        try:
            ext = os.path.splitext(doc_filename)[1].lower()
            if ext in ['.txt', '.md', '.py', '.json', '.csv', '.html', '.css', '.js', '.yaml', '.yml', '.xml']:
                with open(doc_path, "r", encoding="utf-8", errors="ignore") as f:
                    doc_text = f.read(6000)
            elif ext == '.pdf':
                try:
                    # pyrefly: ignore [missing-import]
                    import pymupdf as fitz
                except ImportError:
                    # pyrefly: ignore [missing-import]
                    import fitz
                pdf_doc = fitz.open(doc_path)
                doc_text = "\n".join([str(page.get_text()) for page in pdf_doc[:5]])
        except Exception as read_err:
            logger.warning(f"Could not extract doc text: {read_err}")
            
        doc_context = f"--- ข้อมูลจากไฟล์: {doc_file.filename} ---\n{doc_text}\n\n" if doc_text else f"[แนบไฟล์: {doc_file.filename}]\n\n"
        text_input = f"{doc_context}คำสั่งของเจ้านาย: {text_input or 'ช่วยสรุปหรือวิเคราะห์เนื้อหาในไฟล์นี้ให้หน่อยครับ'}"
            
    if not text_input and not image_path:
        return jsonify({"status": "error", "message": "No input provided."}), 400
        
    try:
        from jarvis_core.event_bus import get_service_registry

        handle_chat_logic = get_service_registry().get("handle_chat_logic")
        if not callable(handle_chat_logic):
            raise RuntimeError("handle_chat_logic not registered in ServiceRegistry")

        thread_id = _ensure_chat_thread(incoming_thread_id, initial_title=text_input)
        prompt_with_memory = _build_thread_context_prompt(thread_id, text_input, for_voice=bool(should_speak))
        req_started_at = time.time()

        raw_res = handle_chat_logic({"message": prompt_with_memory, "channel": "mobile"})
        if hasattr(raw_res, "get_json"):
            res_data = raw_res.get_json() or {}
        elif isinstance(raw_res, tuple) and hasattr(raw_res[0], "get_json"):
            res_data = raw_res[0].get_json() or {}
        elif isinstance(raw_res, dict):
            res_data = raw_res
        else:
            res_data = {}

        ai_response = _polish_conversational_reply(
            res_data.get("response") or res_data.get("reply") or res_data.get("message") or "รับทราบครับท่าน",
            for_voice=bool(should_speak),
        )
        generated_image_url = None
        if not re.search(r"<img\s+|/temp_images/|/static/generated_images/", ai_response, flags=re.IGNORECASE):
            temp_img_dir = os.path.join(BASE_DIR, "temp_images")
            if os.path.isdir(temp_img_dir):
                newest_name = None
                newest_mtime = req_started_at - 1.5
                for fname in os.listdir(temp_img_dir):
                    if fname.startswith("gen_img_") and fname.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                        fpath = os.path.join(temp_img_dir, fname)
                        try:
                            mt = os.path.getmtime(fpath)
                            if mt >= newest_mtime:
                                newest_mtime = mt
                                newest_name = fname
                        except OSError:
                            continue
                if newest_name:
                    generated_image_url = f"/temp_images/{newest_name}"
                    ai_response = f"{ai_response}\n<img src='{generated_image_url}'>"

        _append_chat_message(thread_id, "user", text_input, has_image=bool(image_path), has_file=bool(doc_file))
        _append_chat_message(thread_id, "assistant", ai_response)
        audio_url = _generate_tts_audio(ai_response) if should_speak else None
        
        return jsonify({
            "status": "success",
            "thread_id": thread_id,
            "thread_title": _make_thread_title(text_input),
            "user_text": text_input,
            "reply": ai_response,
            "image_url": generated_image_url,
            "audio_url": audio_url,
            "has_image": bool(image_path or generated_image_url)
        })
        
    except Exception as e:
        logger.error(f"Mobile API Core Error: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


# ---------------------------------------------------------------------------
# Mobile Telemetry & Quick Action Endpoints
# ---------------------------------------------------------------------------
@mobile_bp.route("/api/mobile/telemetry", methods=["GET"])
def mobile_telemetry():
    """ส่งสถานะระบบเมนเฟรม (CPU, RAM, Battery, Active Model, Uptime) ให้มือถือ"""
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.08)
        mem = psutil.virtual_memory()
        battery = psutil.sensors_battery()

        # Model active
        active_model = "groq"
        try:
            from jarvis_core.ai_router import get_active_model
            active_model = get_active_model()
        except Exception:
            pass

        # Quota stats
        quota_data = None
        try:
            from modules.ai_quota_tracker import get_quota_stats
            quota_data = get_quota_stats()
        except Exception as q_err:
            logger.warning(f"[MOBILE API] Could not fetch quota stats: {q_err}")

        # Endocrine stats from JarvisCore
        endocrine_data = None
        try:
            from modules.jarvis_slm_bridge import get_jarviscore_bridge
            endocrine_data = get_jarviscore_bridge().get_endocrine_state()
        except Exception:
            pass

        display_names = {
            "groq": "Groq 120B (Llama 3.3)",
            "gemini": "Google Gemini 2.5",
            "ollama": "Local Ollama",
            "jarviscore": "JarvisCore Neural SLM (Local)"
        }

        telemetry_info = {
            "cpu_percent": cpu,
            "ram_percent": mem.percent,
            "ram_used_gb": round(mem.used / (1024**3), 1),
            "ram_total_gb": round(mem.total / (1024**3), 1),
            "battery_percent": round(battery.percent) if battery else None,
            "power_plugged": battery.power_plugged if battery else None,
            "active_model": active_model,
            "active_model_display": display_names.get(active_model, active_model.upper()),
            "quota": quota_data,
            "endocrine": endocrine_data,
            "is_locked": is_lockdown_active(),
            "server_time": time.strftime("%H:%M:%S")
        }

        return jsonify({
            "status": "success",
            "data": telemetry_info,
            **telemetry_info
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/set_model", methods=["POST"])
def mobile_set_model():
    """สลับโมเดล AI หลักจากหน้าจอแอพมือถือ (groq, gemini, ollama)"""
    data = request.get_json(silent=True) or request.form or {}
    target = data.get("model", "").lower().strip()
    if not target:
        return jsonify({"status": "error", "message": "กรุณาระบุโมเดล (groq, gemini, ollama)"}), 400

    try:
        from jarvis_core.ai_router import set_active_model
        new_engine = set_active_model(target)
        
        display_names = {
            "groq": "Groq 120B (Llama 3.3)",
            "gemini": "Google Gemini 2.5",
            "ollama": "Local Ollama"
        }
        dname = display_names.get(new_engine, new_engine.upper())
        logger.info(f"🔄 [MOBILE API] Active model switched to: {dname}")

        quota_data = None
        try:
            from modules.ai_quota_tracker import get_quota_stats
            quota_data = get_quota_stats()
        except Exception:
            pass

        return jsonify({
            "status": "success",
            "active_model": new_engine,
            "display_name": dname,
            "message": f"สลับโมเดลเป็น {dname} เรียบร้อยแล้วครับ",
            "quota": quota_data
        })
    except Exception as e:
        logger.error(f"[MOBILE API] Failed to switch model: {e}")
        return jsonify({"status": "error", "message": f"สลับโมเดลไม่สำเร็จ: {e}"}), 500


@mobile_bp.route("/api/mobile/quota", methods=["GET"])
def mobile_quota():
    """ดึงข้อมูลโควต้าการใช้งาน AI ประจำวันโดยละเอียด"""
    try:
        from modules.ai_quota_tracker import get_quota_stats, get_summary_text
        stats = get_quota_stats()
        summary = get_summary_text()
        return jsonify({
            "status": "success",
            "stats": stats,
            "summary": summary
        })
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/skin", methods=["GET"])
def mobile_get_skin():
    """ดึงข้อมูลสกินปัจจุบันและรายการสกินทั้งหมดของ Dynamic Island"""
    try:
        from modules.dynamic_island import load_hud_config, BuddyWidget
        cfg = load_hud_config()
        current_skin = cfg.get("buddy_skin", "jarvis")
        skins = []
        for k, v in BuddyWidget.SKINS.items():
            skins.append({
                "id": k,
                "name": v.get("name", k.capitalize()),
                "body_top": v.get("body_top").name(),
                "border": v.get("border").name(),
                "is_active": (k == current_skin)
            })
        return jsonify({
            "status": "success",
            "current_skin": current_skin,
            "skins": skins
        })
    except Exception as e:
        logger.error(f"[MOBILE API] Failed to get skins: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/set_skin", methods=["POST"])
def mobile_set_skin():
    """สลับสกินของ Notch Buddy / Dynamic Island จากหน้าจอแอพมือถือ"""
    data = request.get_json(silent=True) or request.form or {}
    skin_target = data.get("skin", "").lower().strip()
    if not skin_target:
        return jsonify({"status": "error", "message": "กรุณาระบุสกินที่ต้องการ"}), 400

    try:
        from modules.dynamic_island import send_buddy_skin, save_hud_config, BuddyWidget
        if skin_target not in BuddyWidget.SKINS:
            return jsonify({"status": "error", "message": f"ไม่พบสกิน '{skin_target}'"}), 400

        send_buddy_skin(skin_target)
        save_hud_config({"buddy_skin": skin_target})
        skin_name = BuddyWidget.SKINS[skin_target].get("name", skin_target.capitalize())
        logger.info(f"🎨 [MOBILE API] Mascot skin switched to: {skin_name}")
        return jsonify({
            "status": "success",
            "active_skin": skin_target,
            "display_name": skin_name,
            "message": f"เปลี่ยนสกินเป็น {skin_name} เรียบร้อยแล้วครับ"
        })
    except Exception as e:
        logger.error(f"[MOBILE API] Failed to set skin: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500



@mobile_bp.route("/api/mobile/quick_action", methods=["POST"])
def mobile_quick_action():
    """ปุ่มลัดสั่งการระบบทันทีจากหน้าจอแอพมือถือ"""
    data = request.get_json(silent=True) or request.form or {}
    action = data.get("action", "").lower().strip()
    
    logger.info(f"[MOBILE QUICK ACTION] Triggered: {action}")
    
    if action == "check_gmail":
        try:
            from modules.jarvis_gmail import check_unread_emails
            res = check_unread_emails(limit=3)
            return jsonify({"status": "success", "message": res, "reply": res})
        except Exception as e:
            msg = f"เช็คอีเมลไม่สำเร็จ: {e}"
            return jsonify({"status": "error", "message": msg, "reply": msg})

    elif action == "lock_pc":
        ok, msg = trigger_pc_lockdown()
        return jsonify({
            "status": "success" if ok else "error",
            "message": msg,
            "reply": msg,
            "is_locked": is_lockdown_active()
        }), (200 if ok else 500)

    elif action == "unlock_pc":
        pin = data.get("pin", "")
        ok, msg = release_pc_lockdown(pin=pin)
        return jsonify({
            "status": "success" if ok else "error",
            "message": msg,
            "reply": msg,
            "is_locked": is_lockdown_active()
        }), (200 if ok else 400)

    elif action == "lock_status":
        return jsonify({
            "status": "success",
            "is_locked": is_lockdown_active()
        })

    return jsonify({"status": "error", "message": f"ไม่รู้จักคำสั่ง: {action}", "reply": f"ไม่รู้จักคำสั่ง: {action}"}), 400


# ---------------------------------------------------------------------------
# JarvisCore Neural SLM & Endocrine Endpoints (In-House 0 to 100)
# ---------------------------------------------------------------------------

@mobile_bp.route("/api/mobile/jarviscore/status", methods=["GET"])
def mobile_jarviscore_status():
    """ดึงข้อมูลสถานะเชิงลึกของสมอง JarvisCore SLM และระดับฮอร์โมนสังเคราะห์"""
    try:
        from modules.jarvis_slm_bridge import get_jarviscore_bridge
        bridge = get_jarviscore_bridge()
        telemetry = bridge.get_telemetry()
        return jsonify({
            "status": "success",
            "data": telemetry
        })
    except Exception as e:
        logger.error(f"[JARVISCORE API] Status fetch failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/jarviscore/reflex", methods=["POST"])
def mobile_jarviscore_reflex():
    """ทดสอบส่งคำถามเข้าสมอง JarvisCore SLM โดยตรงเพื่อดูการตอบสนองระดับ Millisecond"""
    data = request.get_json(silent=True) or {}
    prompt = data.get("prompt", "สวัสดีจาร์วิส")
    max_tokens = int(data.get("max_tokens", 40))

    try:
        from modules.jarvis_slm_bridge import get_jarviscore_bridge
        bridge = get_jarviscore_bridge()
        t0 = time.perf_counter()
        reply = bridge.generate_reflex(prompt, max_new_tokens=max_tokens)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return jsonify({
            "status": "success",
            "prompt": prompt,
            "response": reply or "ไม่มีการตอบสนองจาก SLM",
            "latency_ms": elapsed_ms,
            "device": bridge.device,
            "endocrine": bridge.get_endocrine_state()
        })
    except Exception as e:
        logger.error(f"[JARVISCORE API] Reflex test failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


@mobile_bp.route("/api/mobile/jarviscore/consolidate", methods=["POST"])
def mobile_jarviscore_consolidate():
    """สั่งให้ JarvisCore เข้าสู่สถานะ Sleep Consolidation (เรียนรู้จากความจำบทสนทนาล่าสุด)"""
    data = request.get_json(silent=True) or {}
    steps = int(data.get("steps", 30))

    try:
        from modules.jarvis_slm_bridge import get_jarviscore_bridge
        bridge = get_jarviscore_bridge()
        result = bridge.consolidate_memory_microtrain(steps=steps)
        return jsonify({
            "status": "success" if result.get("success") else "error",
            "result": result
        })
    except Exception as e:
        logger.error(f"[JARVISCORE API] Consolidation trigger failed: {e}")
        return jsonify({"status": "error", "message": str(e)}), 500


def register_mobile_routes(app):
    """ลงทะเบียน Blueprint เข้าสู่ Flask Server หลัก"""
    app.register_blueprint(mobile_bp)
    logger.info("[MOBILE API] Routes registered successfully with Telephony Engine & JarvisCore SLM.")
