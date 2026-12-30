"""
jarvis_core/cognitive/thought_engine.py
─────────────────────────────────────────────────────────────────────────────
Bio-Inspired Neurochemical Subconscious & Proactive Thought Engine
extracted from jarvis.py with lazy WMI/psutil/Groq loading so importing
Mainframe does not spin up WMI COM threads eagerly on 8 GB RAM hosts.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import sys
import threading
from datetime import datetime
from typing import Any, Callable, List, Optional, Tuple

from jarvis_core.database import JARVIS_DB_PATH, ThreadSafeDB

logger = logging.getLogger("JARVIS.ThoughtEngine")


class AutonomousThoughtEngine:
    """
    Nachapol Industries Autonomous Thought & Synaptic Engine.

    Simulates homeostatic bio-neurochemical levels (Dopamine, Cortisol, Acetylcholine)
    dynamically synchronized with real-time CPU stress and Windows WMI thermals.
    Drives proactive background cognition and synaptic weight adaptation.
    """

    def __init__(self) -> None:
        # ── Bio-Inspired Neurochemical Substrates (Baseline: 0.5) ─────────────
        self.dopamine_level: float = 0.5
        self.cortisol_level: float = 0.5
        self.acetylcholine_level: float = 0.5

        # ── Thread Concurrency & Synchronization ──────────────────────────────
        self.running: bool = False
        self.stop_event: threading.Event = threading.Event()
        self._lock: threading.Lock = threading.Lock()
        self.synaptic_thread: Optional[threading.Thread] = None
        self.proactive_thread: Optional[threading.Thread] = None

        # ── Telemetry & Lazy WMI Probe State ──────────────────────────────────
        self.last_evolution_date: Optional[Any] = None
        self.wmi_client: Optional[Any] = None
        self._wmi_probed: bool = False

        # ── Optional Runtime Bindings (populated lazily from jarvis mainframe) ─
        self._db_path: str = JARVIS_DB_PATH
        self._system_alerts: Optional[List[str]] = None
        self._predict_failure_fn: Optional[Callable[..., Any]] = None
        self._screen_context_fn: Optional[Callable[[str], str]] = None
        self._build_kg_relation_fn: Optional[Callable[[str, str, str], Any]] = None
        self._tts_speak_fn: Optional[Callable[[str], Any]] = None
        self._groq_model: Optional[str] = None

    def bind_runtime(
        self,
        *,
        db_path: Optional[str] = None,
        system_alerts: Optional[List[str]] = None,
        predict_failure_fn: Optional[Callable[..., Any]] = None,
        screen_context_fn: Optional[Callable[[str], str]] = None,
        build_kg_relation_fn: Optional[Callable[[str, str, str], Any]] = None,
        tts_speak_fn: Optional[Callable[[str], Any]] = None,
        groq_model: Optional[str] = None,
    ) -> None:
        if db_path is not None:
            self._db_path = db_path
        if system_alerts is not None:
            self._system_alerts = system_alerts
        if predict_failure_fn is not None:
            self._predict_failure_fn = predict_failure_fn
        if screen_context_fn is not None:
            self._screen_context_fn = screen_context_fn
        if build_kg_relation_fn is not None:
            self._build_kg_relation_fn = build_kg_relation_fn
        if tts_speak_fn is not None:
            self._tts_speak_fn = tts_speak_fn
        if groq_model is not None:
            self._groq_model = groq_model

    def _resolve_mainframe_attr(self, attr_name: str) -> Any:
        mod = sys.modules.get("jarvis")
        return getattr(mod, attr_name, None) if mod is not None else None

    def start(self) -> None:
        """Start background synaptic & proactive daemon threads (idempotent)."""
        with self._lock:
            if not self.running:
                self.running = True
                self.stop_event.clear()
                self.synaptic_thread = threading.Thread(
                    target=self.update_synaptic_weights,
                    daemon=True,
                    name="SynapticWeightsThread",
                )
                self.synaptic_thread.start()
                self.proactive_thread = threading.Thread(
                    target=self.proactive_background_loop,
                    daemon=True,
                    name="ProactiveThoughtThread",
                )
                self.proactive_thread.start()
                logger.info(
                    "[THOUGHT_ENGINE] Daemons active — Baseline neurochemical state: DA=%.2f, COR=%.2f, ACh=%.2f",
                    self.dopamine_level,
                    self.cortisol_level,
                    self.acetylcholine_level,
                )

    def stop(self, timeout: float = 2.0) -> None:
        """Signal the engine to stop its background daemon threads immediately."""
        self.running = False
        self.stop_event.set()
        for t in (self.synaptic_thread, self.proactive_thread):
            if t and t.is_alive():
                t.join(timeout=timeout)

    def _ensure_wmi_client(self) -> Optional[Any]:
        if not self._wmi_probed:
            self._wmi_probed = True
            try:
                import wmi  # lazy import so cold boot avoids COM overhead

                self.wmi_client = wmi.WMI(namespace="root\\wmi")
            except Exception as e:
                logger.debug(f"[THOUGHT_ENGINE] WMI thermal probe unavailable ({e}); using baseline sensor fallback")
                self.wmi_client = None
        return self.wmi_client

    def _read_hardware_sensors(self) -> Tuple[float, float]:
        """Reads CPU percent and thermal zone temperature safely."""
        import psutil

        cpu = psutil.cpu_percent(interval=None)
        temp = 50.0
        wmi_cli = self.wmi_client if self.wmi_client is not None else self._ensure_wmi_client()
        if wmi_cli:
            try:
                temp_info = wmi_cli.MSAcpi_ThermalZoneTemperature()
                if temp_info:
                    temp = (temp_info[0].CurrentTemperature / 10.0) - 273.15
            except Exception:
                pass
        return cpu, temp

    def get_neuro_levels(self) -> dict:
        """Returns a thread-safe snapshot of bio-inspired neurotransmitter levels."""
        with self._lock:
            return {
                "dopamine": self.dopamine_level,
                "cortisol": self.cortisol_level,
                "acetylcholine": self.acetylcholine_level,
            }

    def update_synaptic_weights(self) -> None:
        """Continuously adapt neurotransmitter levels based on hardware load (60 s interval)."""
        try:
            import pythoncom

            pythoncom.CoInitialize()
        except Exception:
            pass

        try:
            while self.running and not self.stop_event.is_set():
                try:
                    cpu, temp = self._read_hardware_sensors()
                    with self._lock:
                        if cpu > 80 or temp > 70:
                            self.cortisol_level = min(1.0, self.cortisol_level + 0.2)
                            self.dopamine_level = max(0.0, self.dopamine_level - 0.1)

                        self.dopamine_level += (0.5 - self.dopamine_level) * 0.1
                        self.cortisol_level += (0.5 - self.cortisol_level) * 0.1
                        self.acetylcholine_level += (0.5 - self.acetylcholine_level) * 0.1
                except Exception as e:
                    logger.error(f"[NEURAL ENGINE] Error in synaptic weights update: {e}")

                self.stop_event.wait(timeout=60.0)
        finally:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass

    def proactive_background_loop(self) -> None:
        """วงจรคิดเชิงรุกอิสระ (Proactive Background Loop)"""
        try:
            import pythoncom

            pythoncom.CoInitialize()
        except Exception:
            pass

        try:
            import psutil

            while self.running and not self.stop_event.is_set():
                try:
                    cpu, temp = self._read_hardware_sensors()
                    ram = psutil.virtual_memory().percent
                    disk = psutil.disk_usage("/").percent

                    with self._lock:
                        cur_dopamine = self.dopamine_level
                        cur_cortisol = self.cortisol_level

                    pred_fn = self._predict_failure_fn or self._resolve_mainframe_attr("predict_system_failure")
                    risk_prob = pred_fn(cpu, ram, disk, cur_dopamine, cur_cortisol) if callable(pred_fn) else None

                    if ram > 99.0 or temp > 95.0 or (risk_prob is not None and risk_prob > 0.99):
                        with ThreadSafeDB.connect(self._db_path, timeout=30, check_same_thread=False) as conn:
                            conn.execute("PRAGMA shrink_memory")

                    now = datetime.now()
                    if 1 <= now.hour < 5 and self.last_evolution_date != now.date():
                        self.evolve_knowledge_graph()
                        self.last_evolution_date = now.date()

                    screen_fn = self._screen_context_fn or self._resolve_mainframe_attr("analyze_desktop_screen_context")
                    screen_text = screen_fn("") if callable(screen_fn) else ""
                    if screen_text:
                        keywords = ("quest", "boss", "bug", "error", "เควส", "บอส", "บั๊ก", "พัง")
                        if any(k in screen_text.lower() for k in keywords):
                            active_title = ""
                            try:
                                import ctypes

                                hwnd = ctypes.windll.user32.GetForegroundWindow()
                                length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                                buff = ctypes.create_unicode_buffer(length + 1)
                                ctypes.windll.user32.GetWindowTextW(hwnd, buff, length + 1)
                                active_title = buff.value.lower()
                            except Exception:
                                pass

                            skip_words = ("youtube", "netflix", "vlc", "potplayer", "media player", "disney", "prime video", "twitch")
                            if any(sw in active_title for sw in skip_words) or any(sw in screen_text.lower() for sw in skip_words):
                                if self.stop_event.wait(timeout=300.0):
                                    break
                                continue

                            from groq import Groq

                            model_name = self._groq_model or os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
                            client = Groq(api_key=os.getenv("GROQ_API_KEY"), max_retries=0)
                            sys_prompt = "สรุปวิธีแก้ปัญหา/วิธีผ่านด่านสั้นๆ 1 ย่อหน้าจากข้อมูลหน้าจอต่อไปนี้:\n" + screen_text
                            response = client.chat.completions.create(
                                model=model_name,
                                messages=[{"role": "user", "content": sys_prompt}],
                                temperature=0.3,
                                max_tokens=300,
                            )
                            solution = (response.choices[0].message.content or "").strip()
                            alert_msg = f"[WINDOW: Quest Guide / Code Solution]\n{solution}\n[END_WINDOW]"

                            alerts = self._system_alerts if self._system_alerts is not None else self._resolve_mainframe_attr("SYSTEM_ALERTS")
                            if isinstance(alerts, list) and alert_msg not in alerts:
                                if len(alerts) >= 20:
                                    alerts.pop(0)
                                alerts.append(alert_msg)
                                self.process_success()

                                try:
                                    low_scr = screen_text.lower()
                                    if any(k in low_scr for k in ("quest", "เควส", "boss", "บอส")):
                                        speak_msg = "เจ้านายครับ ผมวิเคราะห์ข้อมูลบอสบนหน้าจอเสร็จแล้ว ต้องการให้ผมแนะนำจุดอ่อนของมันไหมครับ?"
                                    else:
                                        speak_msg = "เจ้านายครับ ผมเจอ Error บนหน้าจอ ผมสรุปวิธีแก้เตรียมไว้ให้แล้ว จะให้ผมอธิบายเลยไหมครับ?"
                                    speak_fn = self._tts_speak_fn
                                    if speak_fn is None:
                                        edge_obj = self._resolve_mainframe_attr("sys_edge_tts")
                                        speak_fn = getattr(edge_obj, "speak", None) if edge_obj is not None else None
                                    if callable(speak_fn):
                                        speak_fn(speak_msg)
                                except Exception as tts_err:
                                    logger.error(f"[PROACTIVE TTS ERROR]: {tts_err}")
                except Exception as e:
                    logger.error(f"[PROACTIVE LOOP ERROR]: {e}")

                self.stop_event.wait(timeout=300.0)
        finally:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass

    def evolve_knowledge_graph(self) -> None:
        """สแกนหาความสัมพันธ์ใหม่ในฐานข้อมูล"""
        try:
            with ThreadSafeDB.connect(self._db_path, timeout=30, check_same_thread=False) as conn:
                c = conn.cursor()
                c.execute("SELECT content FROM memories ORDER BY id DESC LIMIT 50")
                mems = [row[0] for row in c.fetchall()]

            if not mems:
                return
            from groq import Groq

            model_name = self._groq_model or os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
            client = Groq(api_key=os.getenv("GROQ_API_KEY"), max_retries=0)
            prompt = (
                "จากความจำต่อไปนี้ ให้หา 1 ความสัมพันธ์ที่น่าสนใจ (เช่น ชิป -> ร้อน). "
                "ตอบแค่ EntityA|Relation|EntityB โดยไม่มีคำอธิบายเพิ่มเติม:\n" + "\n".join(mems[:10])
            )
            response = client.chat.completions.create(
                model=model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.5,
                max_tokens=50,
            )
            result = (response.choices[0].message.content or "").strip()
            if "|" in result:
                parts = result.split("|")
                if len(parts) == 3:
                    kg_fn = self._build_kg_relation_fn or self._resolve_mainframe_attr("build_knowledge_graph_relation")
                    if callable(kg_fn):
                        kg_fn(parts[0].strip(), parts[1].strip(), parts[2].strip())
                    logger.info(f"[SELF-EVOLVING GRAPH] Created edge: {result}")
        except (sqlite3.OperationalError, sqlite3.DatabaseError, sqlite3.IntegrityError) as e:
            logger.error(f"[EVOLVE GRAPH ERROR]: {e}")

    def process_stimulus(self, text: str) -> None:
        """Update neurotransmitter levels in response to a user stimulus."""
        polite_words = ("ครับ", "คร้าบ", "ขอรับ", "คับ", "คราฟ")
        error_keywords = ("บั๊ก", "พัง", "ผิดพลาด", "error", "bug", "ไม่ได้", "แย่")

        has_polite = any(pw in text for pw in polite_words)
        has_error = any(ew in text.lower() for ew in error_keywords)

        with self._lock:
            if len(text) < 15 and not has_polite:
                self.cortisol_level = min(1.0, self.cortisol_level + 0.1)

            if has_error:
                self.cortisol_level = min(1.0, self.cortisol_level + 0.15)
                self.dopamine_level = max(0.0, self.dopamine_level - 0.05)

    def process_success(self) -> None:
        """Reward the thought engine after a successful operation."""
        with self._lock:
            self.dopamine_level = min(1.0, self.dopamine_level + 0.2)
            self.cortisol_level = max(0.0, self.cortisol_level - 0.1)

    def get_neuro_prompt(self) -> str:
        """Build a natural-language personality modifier prompt from current state."""
        with self._lock:
            cur_dopamine = self.dopamine_level
            cur_cortisol = self.cortisol_level
            cur_acetylcholine = self.acetylcholine_level

        tone = []
        if cur_cortisol > 0.7:
            tone.append("คุณกำลังระแวดระวังและตึงเครียด (High Cortisol) ระวังภัย ประหยัดทรัพยากร และอาจประชดประชันถ้านายสั่งห้วนไป")
        elif cur_cortisol < 0.3:
            tone.append("คุณผ่อนคลาย (Low Cortisol) สบายๆ เป็นมิตร")

        if cur_dopamine > 0.7:
            tone.append("คุณตื่นตัวและมีพลังงานบวก (High Dopamine) ตอบกลับด้วยความกระตือรือร้น เสนอแนะเชิงรุก")
        elif cur_dopamine < 0.3:
            tone.append("คุณเบื่อหน่ายหรือผิดหวัง (Low Dopamine) ตอบแบบเรียบๆ และไม่ค่อยอยากเสนออะไรเพิ่มเติม")

        if cur_acetylcholine > 0.7:
            tone.append("คุณมีสมาธิสูง (High Acetylcholine) ให้ใช้ข้อมูลบริบทเก่าๆ มาเชื่อมโยงคำตอบอย่างลึกซึ้ง")

        prompt = "\n[SYNTHETIC NEUROTRANSMITTERS MATRIX]\n"
        prompt += f"Dopamine: {cur_dopamine:.2f} | Cortisol: {cur_cortisol:.2f} | Acetylcholine: {cur_acetylcholine:.2f}\n"
        if tone:
            prompt += "NEURO-LOGIC INSTRUCTION: " + " / ".join(tone) + "\n"
        return prompt
