"""
J.A.R.V.I.S. Minecraft Companion - Standalone Push-to-Talk Voice Bridge
Decoupled from the main J.A.R.V.I.S. mainframe.
Hold the PTT key to speak Thai/English commands -> sends to bot.js (:5056) -> speaks reply via Edge-TTS.
"""

import argparse
import asyncio
import ctypes
import importlib.util
import io
import os
import re
import sys
import tempfile
import threading
import time
import wave
import winsound

import edge_tts
import requests
import sounddevice as sd
import speech_recognition as sr
from pynput import keyboard

# Force UTF-8 console output on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BOT_BRIDGE_URL = os.environ.get("MC_BRIDGE_URL", "http://127.0.0.1:5056").rstrip("/")
DEFAULT_PTT_KEY = os.environ.get("MC_PTT_KEY", "v")
TTS_VOICE = os.environ.get("MC_TTS_VOICE", "th-TH-NiwatNeural")
TTS_RATE = os.environ.get("MC_TTS_RATE", "+6%")
TTS_PITCH = os.environ.get("MC_TTS_PITCH", "+4Hz")
TTS_VOLUME = os.environ.get("MC_TTS_VOLUME", "+10%")
SAMPLE_RATE = 16000
CHANNELS = 1
MIN_DURATION_SEC = 0.35


def _load_voice_protocol():
    """Load only the standalone 1,300+ word phonetic module from C:\\JARVIS\\modules without booting mainframe."""
    candidates = [
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "modules", "voice_protocol.py")),
        r"C:\JARVIS\modules\voice_protocol.py",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                spec = importlib.util.spec_from_file_location("jarvis_voice_protocol_standalone", path)
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    fn = getattr(mod, "apply_nachapol_voice_protocol", None)
                    if callable(fn):
                        return fn, path
            except Exception as exc:
                print(f"[VOICE] Warning loading voice_protocol.py: {exc}")
    return None, None


_MAIN_VOICE_PROTOCOL_FN, _MAIN_VOICE_PROTOCOL_PATH = _load_voice_protocol()

_MINECRAFT_PHONETICS = {
    "j.a.r.v.i.s.": "จาร์วิส",
    "j.a.r.v.i.s": "จาร์วิส",
    "jarvis": "จาร์วิส",
    "arc reactor": "อาร์ค รีแอคเตอร์",
    "repulsor jump": "รีพัลเซอร์ จัมพ์",
    "bodyguard protocol": "บอดี้การ์ด โปรโตคอล",
    "sub-cortex": "ซับคอร์เทกซ์",
    "mark suit": "มาร์คสูท",
    "home base": "โฮมเบส",
    "minecraft": "ไมน์คราฟต์",
    "overworld": "โอเวอร์เวิลด์",
    "nether": "เนเธอร์",
    "zombie": "ซอมบี้",
    "skeleton": "สเกเลตัน",
    "creeper": "ครีปเปอร์",
    "enderman": "เอนเดอร์แมน",
    "spider": "สไปเดอร์",
    "pillager": "พิลเลเจอร์",
    "drowned": "ดราวน์",
    "phantom": "แฟนทอม",
    "pickaxe": "พิกแอ็กซ์",
    "cobblestone": "คอบเบิลสโตน",
    "obsidian": "ออบซิเดียน",
    "crafting table": "คราฟติ้งเทเบิล",
    "furnace": "เตาเผา",
    "chest": "กล่องเก็บของ",
    "diamond": "ไดมอนด์",
}
_MINECRAFT_PHONETIC_KEYS = sorted(_MINECRAFT_PHONETICS.keys(), key=len, reverse=True)
_MINECRAFT_PHONETIC_PATTERN = re.compile(
    r"(?<![a-zA-Z0-9])(" + "|".join(re.escape(k) for k in _MINECRAFT_PHONETIC_KEYS) + r")(?![a-zA-Z0-9])",
    re.IGNORECASE,
)
_THAI_TIME_PATTERN = re.compile(r"(?<!\d)(?<!:)(\d{1,2}):(\d{2})(?!:\d)\s*(?:น\.?|น(?![ก-๙]))?")


def _thai_time_repl(match: re.Match) -> str:
    hour = int(match.group(1))
    minute = int(match.group(2))
    if hour > 23 or minute > 59:
        return match.group(0)
    if minute == 0:
        return f"{hour} นาฬิกาตรง"
    return f"{hour} นาฬิกา {minute} นาที"


def normalize_stt_thai(text: str) -> str:
    """Fix recurring Google Speech Thai misrecognitions observed in real play logs."""
    if not text:
        return ""
    s = text.strip()
    s = re.sub(r"(?:ออกกัญชาวิทย์|เดชาวิทย์|ประวิทย์|ประวิตร|อรรถวิทย์|ปัญจวิทย์|รัชวิทย์|จาร์วิท|จารวิส|จาวิส|จาวิท)", "จาร์วิส", s)
    s = re.sub(r"^(?:สวิทช์|สวิตช์|สวิตซ์|switch)(?!ไฟ|เปิด|ปิด)\s*", "จาร์วิส ", s, flags=re.IGNORECASE)
    s = re.sub(r"^(?:ชนิด)(?=(?:มี|ไป|ทำ|ช่วย|ตาม|เอา))", "จาร์วิส ", s)
    s = re.sub(r"ขุ่นไม้", "ขุดไม้", s)
    s = re.sub(r"ขูด(?=(?:หิน|ดิน|ทราย|แร่|ถ่าน|เหล็ก|ทอง|เพชร|เรดสโตน|ลาพิส|มรกต))", "ขุด", s)
    s = re.sub(r"ตลับ(?=\s*(?:เป็น|ดาบ|ขวาน|อุปกรณ์|ของ))", "สลับ", s)
    s = re.sub(r"ไอ้บิ๊ก", "ที่ขุด", s)
    s = re.sub(r"(?:เอนวิ้ว|เอนวี่|เอนเวียร์|\benvy\b)", "Anvil (ทั่งตีเหล็ก)", s, flags=re.IGNORECASE)
    s = re.sub(r"ตั้งตีเหล็ก", "ทั่งตีเหล็ก", s)
    return re.sub(r"\s+", " ", s).strip()


def sanitize_for_speech(text: str) -> str:
    """Clean chat tags, format Thai time/day, apply J.A.R.V.I.S. phonetics, and naturalize 'ครับ'."""
    if not text:
        return ""
    s = re.sub(r"\[[^\]]+\]", " ", text)
    s = re.sub(r"\.{2,}|—+", ", ", s)
    s = re.sub(r"\s+-\s+", ", ", s)
    # Remove redundant English F3 tag when Thai day was already stated, otherwise read naturally
    s = re.sub(r"(วันที่\s*\d+(?:\s*ของโลกนี้)?)\s*\(\s*Day\s*\d+\s*\)", r"\1", s, flags=re.IGNORECASE)
    s = re.sub(r"\(\s*Day\s*(\d+)\s*\)", r" เดย์ \1 ", s, flags=re.IGNORECASE)
    s = _THAI_TIME_PATTERN.sub(_thai_time_repl, s)
    s = _MINECRAFT_PHONETIC_PATTERN.sub(
        lambda m: _MINECRAFT_PHONETICS.get(m.group(0).lower(), m.group(0)),
        s,
    )
    if _MAIN_VOICE_PROTOCOL_FN is not None:
        s = _MAIN_VOICE_PROTOCOL_FN(s)
    # Preserve ',!?' so Edge-TTS renders natural pauses and lively intonation instead of flat monotone
    s = re.sub(r"[~*_`()\"']+", " ", s)
    s = re.sub(r"(?<!\d)\.(?!\d)", " ", s)
    s = re.sub(r"([ก-๙]+)(?:ครับท่าน|ครับผม|นะครับ|ครับ)\s+([ก-๙]{2,}.*?(?:ครับท่าน|ครับผม|นะครับ|ครับ))", r"\1 \2", s)
    s = re.sub(r"\s*([,!?;])\s*", r"\1 ", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_ptt_key(key_name: str):
    """Map a readable key name ('v', 'f8', 'alt_r', 'ctrl_r', 'space') to a pynput key."""
    k = key_name.strip().lower()
    special = {
        "alt_r": keyboard.Key.alt_r,
        "alt_l": keyboard.Key.alt_l,
        "ctrl_r": keyboard.Key.ctrl_r,
        "ctrl_l": keyboard.Key.ctrl_l,
        "shift_r": keyboard.Key.shift_r,
        "caps_lock": keyboard.Key.caps_lock,
        "space": keyboard.Key.space,
        "tab": keyboard.Key.tab,
    }
    if k in special:
        return special[k]
    if k.startswith("f") and k[1:].isdigit() and hasattr(keyboard.Key, k):
        return getattr(keyboard.Key, k)
    if len(k) == 1:
        return keyboard.KeyCode.from_char(k)
    raise ValueError(f"Unsupported PTT key: {key_name}")


def matches_key(pressed, target) -> bool:
    if pressed == target:
        return True
    if isinstance(pressed, keyboard.KeyCode) and isinstance(target, keyboard.KeyCode):
        if pressed.char and target.char:
            return pressed.char.lower() == target.char.lower()
    return False


def pcm_to_wav_bytes(pcm_chunks: list[bytes]) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)  # int16 = 2 bytes
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(b"".join(pcm_chunks))
    return buf.getvalue()


class VoicePTTBridge:
    def __init__(self, key_name: str, enable_tts: bool = True, language: str = "th-TH"):
        self.key_name = key_name
        self.target_key = parse_ptt_key(key_name)
        self.enable_tts = enable_tts
        self.language = language

        self.recognizer = sr.Recognizer()
        self.lock = threading.Lock()
        self.is_recording = False
        self.record_started_at = 0.0
        self.frames: list[bytes] = []
        self.is_busy = False
        self.tts_lock = threading.Lock()
        self.tts_stop_event = threading.Event()
        self.temp_mp3 = os.path.join(tempfile.gettempdir(), "jarvis_mc_tts.mp3")

    def stop_tts(self):
        if not self.enable_tts:
            return
        self.tts_stop_event.set()

    def _mci(self, cmd: str) -> tuple[int, str]:
        buf = ctypes.create_unicode_buffer(256)
        err = ctypes.windll.winmm.mciSendStringW(cmd, buf, 255, None)
        return err, buf.value

    def speak(self, text: str):
        clean_text = sanitize_for_speech(text)
        if not self.enable_tts or not clean_text:
            return

        self.tts_stop_event.set()

        def _run():
            with self.tts_lock:
                self.tts_stop_event.clear()
                alias = "jarvis_mc_tts"
                try:
                    comm = edge_tts.Communicate(
                        clean_text,
                        TTS_VOICE,
                        rate=TTS_RATE,
                        pitch=TTS_PITCH,
                        volume=TTS_VOLUME,
                    )
                    asyncio.run(comm.save(self.temp_mp3))
                    if self.tts_stop_event.is_set():
                        return

                    self._mci(f"close {alias}")
                    err, _ = self._mci(f'open "{self.temp_mp3}" type mpegvideo alias {alias}')
                    if err != 0:
                        raise RuntimeError(f"MCI open failed (code {err})")

                    self._mci(f"play {alias}")
                    while not self.tts_stop_event.is_set():
                        err_s, mode = self._mci(f"status {alias} mode")
                        if err_s != 0 or mode.strip().lower() != "playing":
                            break
                        time.sleep(0.06)

                    self._mci(f"stop {alias}")
                    self._mci(f"close {alias}")
                except Exception as exc:
                    print(f"[VOICE TTS] Warning: {exc}")

        threading.Thread(target=_run, daemon=True).start()

    def audio_callback(self, indata, frames_count, time_info, status):
        if self.is_recording:
            self.frames.append(bytes(indata))

    def on_press(self, key):
        if not matches_key(key, self.target_key):
            return
        with self.lock:
            if self.is_recording or self.is_busy:
                return
            self.stop_tts()
            self.frames = []
            self.record_started_at = time.time()
            self.is_recording = True
        threading.Thread(target=lambda: winsound.Beep(880, 65), daemon=True).start()
        print("\n[MIC] กำลังฟัง... (ปล่อยปุ่มเมื่อพูดเสร็จ)")

    def on_release(self, key):
        if not matches_key(key, self.target_key):
            return
        with self.lock:
            if not self.is_recording:
                return
            self.is_recording = False
            duration = time.time() - self.record_started_at
            captured = list(self.frames)
            self.frames = []

        if duration < MIN_DURATION_SEC or not captured:
            print("[MIC] กดสั้นเกินไป ยกเลิกครับ")
            return

        threading.Thread(target=lambda: winsound.Beep(620, 65), daemon=True).start()
        threading.Thread(target=self.process_audio, args=(captured,), daemon=True).start()

    def process_audio(self, captured: list[bytes]):
        self.is_busy = True
        try:
            wav_bytes = pcm_to_wav_bytes(captured)
            with sr.AudioFile(io.BytesIO(wav_bytes)) as source:
                audio = self.recognizer.record(source)

            print("[STT] กำลังแปลงเสียงเป็นข้อความ...")
            try:
                raw_text = self.recognizer.recognize_google(audio, language=self.language).strip()
            except sr.UnknownValueError:
                print("[STT] ไม่ได้ยินเสียงพูดชัดเจนครับ")
                return
            except sr.RequestError as exc:
                print(f"[STT] เชื่อมต่อบริการแปลงเสียงไม่ได้: {exc}")
                return

            if not raw_text:
                return

            text = normalize_stt_thai(raw_text)
            if text != raw_text:
                print(f"[YOU] \"{text}\" (raw: \"{raw_text}\")")
            else:
                print(f"[YOU] \"{text}\"")

            try:
                resp = requests.post(
                    f"{BOT_BRIDGE_URL}/command",
                    json={"action": "", "text": text, "username": "Boss"},
                    timeout=35,
                )
                data = resp.json()
            except requests.exceptions.ConnectionError:
                print(f"[BOT] เชื่อมต่อบอทที่ {BOT_BRIDGE_URL} ไม่ได้ (กรุณารัน start.bat เปิดบอทก่อนครับ)")
                return
            except Exception as exc:
                print(f"[BOT] ส่งคำสั่งไม่สำเร็จ: {exc}")
                return

            spoken = (data.get("spoken") or "").strip()
            result = data.get("result")
            print(f"[JARVIS] {spoken or result}")
            if spoken:
                self.speak(spoken)
        finally:
            self.is_busy = False

    def check_bot_bridge(self) -> bool:
        try:
            r = requests.get(f"{BOT_BRIDGE_URL}/status", timeout=2)
            return r.status_code == 200
        except Exception:
            return False

    def poll_outbox_loop(self, stop_event: threading.Event):
        """Poll proactive unprompted speech from bot.js (/voice_outbox) so JARVIS can initiate conversation out loud."""
        while not stop_event.is_set():
            if not self.is_recording and not self.is_busy and not self.tts_lock.locked():
                try:
                    r = requests.get(f"{BOT_BRIDGE_URL}/voice_outbox", timeout=1.0)
                    if r.status_code == 200:
                        msgs = r.json().get("messages") or []
                        if msgs and not self.is_recording and not self.is_busy and not self.tts_lock.locked():
                            combined = " ".join(str(m).strip() for m in msgs if str(m).strip())
                            if combined:
                                print(f"\n[JARVIS PROACTIVE] {combined}")
                                self.speak(combined)
                except Exception:
                    pass
            stop_event.wait(0.5)

    def run(self):
        mic_info = sd.query_devices(kind="input")
        online = self.check_bot_bridge()

        print("=" * 64)
        print("  J.A.R.V.I.S. Minecraft Push-to-Talk Voice Bridge")
        print("=" * 64)
        print(f"  ไมโครโฟน   : {mic_info['name']}")
        print(f"  ปุ่มพูด (PTT): กดค้างปุ่ม [{self.key_name.upper()}] แล้วพูด -> ปล่อยเมื่อพูดจบ")
        print(f"  เสียงตอบกลับ : {'เปิด (' + TTS_VOICE + ')' if self.enable_tts else 'ปิด'}")
        print(f"  พจนานุกรมเสียง: {'เชื่อมต่อ voice_protocol.py (1,300+ คำ)' if _MAIN_VOICE_PROTOCOL_FN else 'โหมดสำรองในตัว'}")
        print(f"  สถานะบอท   : {'เชื่อมต่อแล้ว (' + BOT_BRIDGE_URL + ')' if online else 'รอเชื่อมต่ออัตโนมัติ (' + BOT_BRIDGE_URL + ')'}")
        print("  กด Ctrl+C เพื่อออกจากระบบเสียง")
        print("=" * 64)

        stop_event = threading.Event()
        threading.Thread(target=self.poll_outbox_loop, args=(stop_event,), daemon=True).start()

        with sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            callback=self.audio_callback,
        ):
            with keyboard.Listener(
                on_press=self.on_press,
                on_release=self.on_release,
            ) as listener:
                try:
                    listener.join()
                except KeyboardInterrupt:
                    print("\n[VOICE] ปิดระบบ Push-to-Talk เรียบร้อยครับท่าน")
                finally:
                    stop_event.set()


def main():
    parser = argparse.ArgumentParser(description="JARVIS Minecraft Push-to-Talk Voice Bridge")
    parser.add_argument("--key", default=DEFAULT_PTT_KEY, help="PTT key (e.g. v, f8, alt_r, ctrl_r)")
    parser.add_argument("--no-tts", action="store_true", help="Disable spoken TTS reply")
    parser.add_argument("--lang", default="th-TH", help="Speech recognition language (default: th-TH)")
    args = parser.parse_args()

    bridge = VoicePTTBridge(
        key_name=args.key,
        enable_tts=not args.no_tts,
        language=args.lang,
    )
    bridge.run()


if __name__ == "__main__":
    main()
