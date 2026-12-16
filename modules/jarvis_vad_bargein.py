import os
import threading
import queue
import logging
import time
from enum import Enum
from typing import Callable, Optional, Any
import numpy as np

try:
    import torch
except ImportError:
    torch = None
    logging.warning("[JARVIS VAD] Torch is not installed. Silero VAD requires 'torch' and 'torchaudio'.")

try:
    import sounddevice as sd
except ImportError:
    sd = None
    logging.warning("[JARVIS VAD] sounddevice is not installed. Required for microphone input.")

class InteractionState(Enum):
    """สถานะการโต้ตอบของ J.A.R.V.I.S."""
    LISTENING = 1   
    PROCESSING = 2  
    SPEAKING = 3    

_global_vad_manager: Optional['AudioInteractionManager'] = None

def get_vad_manager() -> Optional['AudioInteractionManager']:
    global _global_vad_manager
    if _global_vad_manager is not None:
        return _global_vad_manager
    import sys
    for mod_name in ("jarvis_vad_bargein", "modules.jarvis_vad_bargein"):
        mod = sys.modules.get(mod_name)
        if mod and getattr(mod, "_global_vad_manager", None) is not None:
            _global_vad_manager = mod._global_vad_manager
            return _global_vad_manager
    return None

class AudioInteractionManager:
    """
    คลาสสำหรับจัดการ VAD (Voice Activity Detection) และระบบ Barge-in
    ด้วย Silero VAD (Real-time, High-accuracy)
    """

    def __init__(self, 
                 confidence_threshold: float = 0.45,
                 silence_duration: float = 0.5):
        """
        :param confidence_threshold: ระดับความมั่นใจว่าเสียงที่เข้ามาคือเสียงพูด (ลดเหลือ 0.45 เพื่อให้หูไวขึ้น)
        :param silence_duration: ระยะเวลา(วินาที)ที่ต้องเงียบติดกัน ถึงจะถือว่า "พูดจบ" (ลดเหลือ 0.5s เพื่อให้ตอบโต้เร็วขึ้น)
        """
        global _global_vad_manager
        _global_vad_manager = self
        import sys
        for mod_name in ("jarvis_vad_bargein", "modules.jarvis_vad_bargein"):
            mod = sys.modules.get(mod_name)
            if mod and hasattr(mod, "_global_vad_manager"):
                mod._global_vad_manager = self

        self.confidence_threshold = confidence_threshold
        self.silence_duration = silence_duration
        
        self.sample_rate = 16000
        self.chunk_size = 512
        
        self._state_lock = threading.Lock()
        self._current_state = InteractionState.LISTENING
        self._is_running = False
        
        self._is_user_speaking = False
        self._last_speech_time = time.time()
        self._speaking_started_at: float = 0.0  # Timestamp when JARVIS started speaking
        self.barge_in_gate_delay: float = 1.2   # Seconds to ignore mic after TTS starts (speaker echo gate)
        
        self.on_speech_start: Optional[Callable[[], None]] = None
        self.on_speech_end: Optional[Callable[[], None]] = None
        self.on_barge_in: Optional[Callable[[], None]] = None
        
        self.vad_model = None
        self._using_energy_fallback = False
        self._noise_floor = 400.0
        self._speech_streak = 0
        self.min_speech_frames = 4       # ~128ms continuous speech before triggering Speech Started
        self.min_barge_in_frames = 2     # ~64ms loud speech required to trigger barge-in

        self._init_silero_vad()

    def _init_silero_vad(self) -> None:
        """ดาวน์โหลด/โหลดโมเดล Silero VAD จาก PyTorch Hub พร้อม Fallback ไปใช้ Energy Detector"""
        if not torch:
            logging.warning("[JARVIS VAD] Torch unavailable. Using Adaptive RMS Energy VAD.")
            self._using_energy_fallback = True
            return
            
        logging.info("[JARVIS VAD] Loading Silero VAD model (Local/Hub)...")
        try:
            self.device = torch.device('cpu')
            model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                trust_repo=True
            )
            self.vad_model = model.to(self.device)
            self.get_speech_timestamps = utils[0]
            self._using_energy_fallback = False
            logging.info("[JARVIS VAD] Silero VAD model loaded successfully.")
        except Exception as e:
            logging.warning(f"[JARVIS VAD] Silero VAD Hub load failed ({e}). Falling back to Adaptive RMS Energy VAD.")
            self.vad_model = None
            self._using_energy_fallback = True

    def set_state(self, new_state: Any) -> None:
        """ปรับสถานะของระบบ (Thread-safe) รองรับทั้ง Enum และข้ามโมดูล"""
        with self._state_lock:
            state_val = getattr(new_state, "value", new_state)
            cur_val = getattr(self._current_state, "value", self._current_state)
            if cur_val != state_val:
                try:
                    target = InteractionState(state_val) if isinstance(state_val, int) else new_state
                except (ValueError, TypeError):
                    target = new_state
                old_name = getattr(self._current_state, "name", str(self._current_state))
                new_name = getattr(target, "name", str(target))
                logging.info(f"[JARVIS VAD] State changed: {old_name} -> {new_name}")
                self._current_state = target
                # Track when JARVIS starts speaking for echo gate
                target_val = getattr(target, "value", target)
                if target_val == InteractionState.SPEAKING.value:
                    self._speaking_started_at = time.time()

    def get_state(self) -> InteractionState:
        """ดึงสถานะปัจจุบันของระบบ"""
        with self._state_lock:
            return self._current_state

    def _audio_processing_worker(self) -> None:
        """เธรดสำหรับอัดเสียงและประมวลผล VAD แบบ Real-time พร้อม Fast Barge-in และ Auto-Reconnect"""
        if not sd:
            logging.error("[JARVIS VAD] sounddevice unavailable. VAD stopped.")
            self._is_running = False
            return

        if torch:
            try:
                torch.set_num_threads(1)
            except Exception:
                pass

        reconnected = False
        while self._is_running:
            stream = None
            try:
                stream = sd.RawInputStream(
                    samplerate=self.sample_rate,
                    blocksize=self.chunk_size,
                    channels=1,
                    dtype="int16",
                )
                stream.start()
                if reconnected:
                    logging.info("[JARVIS VAD] Microphone stream reconnected cleanly.")
                else:
                    logging.info(f"[JARVIS VAD] Microphone listening thread active via sounddevice default mic (Mode: {'Silero' if self.vad_model else 'Adaptive RMS Energy'}).")
                reconnected = True

                while self._is_running:
                    raw_data, _ = stream.read(self.chunk_size)

                    audio_np = np.frombuffer(bytes(raw_data), dtype=np.int16).astype(np.float32)
                    rms_current = float(np.sqrt(np.mean(audio_np ** 2))) if audio_np.size else 0.0

                    # Speech detection: Silero neural prob or fast RMS energy
                    if self.vad_model and torch:
                        norm_audio = audio_np / 32768.0
                        audio_tensor = torch.from_numpy(norm_audio)
                        with torch.no_grad():
                            speech_prob = self.vad_model(audio_tensor, self.sample_rate).item()
                    else:
                        threshold = max(600.0, self._noise_floor * 2.2)
                        speech_prob = 1.0 if rms_current > threshold else 0.0

                    current_time = time.time()
                    state = self.get_state()
                    state_val = getattr(state, "value", state)
                    is_jarvis_speaking = (state_val == InteractionState.SPEAKING.value)

                    # Adaptively track background room noise floor even when Silero VAD is active
                    if not self._is_user_speaking and speech_prob < 0.35:
                        self._noise_floor = max(120.0, 0.96 * self._noise_floor + 0.04 * min(rms_current, self._noise_floor * 2.0))

                    # Higher threshold + gate delay + RMS energy floor while speaking to prevent false triggers
                    time_since_speaking = current_time - self._speaking_started_at
                    in_echo_gate = is_jarvis_speaking and (time_since_speaking < self.barge_in_gate_delay)
                    effective_threshold = 0.92 if is_jarvis_speaking else self.confidence_threshold
                    min_rms_gate = max(350.0, self._noise_floor * 2.0) if is_jarvis_speaking else max(180.0, self._noise_floor * 1.45)
                    is_speech_frame = (speech_prob > effective_threshold) and (rms_current > min_rms_gate) and (not in_echo_gate)

                    if is_speech_frame:
                        self._last_speech_time = current_time
                        self._speech_streak += 1
                        required_frames = self.min_barge_in_frames if is_jarvis_speaking else self.min_speech_frames

                        if not self._is_user_speaking and self._speech_streak >= required_frames:
                            self._is_user_speaking = True
                            self._current_speech_max_rms = rms_current
                            self._current_speech_start = current_time

                            if is_jarvis_speaking:
                                logging.warning(f"[JARVIS VAD] 🛑 BARGE-IN DETECTED! (prob={speech_prob:.2f}, t+{time_since_speaking:.2f}s) Stopping JARVIS playback immediately.")
                                self.set_state(InteractionState.LISTENING)
                                if self.on_barge_in:
                                    try:
                                        self.on_barge_in()
                                    except Exception as be:
                                        logging.error(f"[JARVIS VAD] Barge-in callback error: {be}")
                            else:
                                logging.info("[JARVIS VAD] Speech Started.")
                                if self.on_speech_start:
                                    try:
                                        self.on_speech_start()
                                    except Exception as se:
                                        logging.error(f"[JARVIS VAD] Speech start callback error: {se}")

                        if self._is_user_speaking and rms_current > getattr(self, '_current_speech_max_rms', 0.0):
                            self._current_speech_max_rms = rms_current
                    else:
                        self._speech_streak = 0
                        if self._is_user_speaking:
                            if (current_time - self._last_speech_time) > self.silence_duration:
                                self._is_user_speaking = False

                                # --- AUDIO TONE ANALYSIS ---
                                try:
                                    speech_duration = current_time - getattr(self, '_current_speech_start', current_time) - self.silence_duration
                                    max_rms = getattr(self, '_current_speech_max_rms', 0.0)
                                    relative_loudness = max_rms / max(150.0, self._noise_floor)

                                    tone = "neutral"
                                    # Ignore brief bursts (< 2.0s) so short commands or room noises don't skew mood state
                                    if speech_duration < 2.0:
                                        tone = "neutral"
                                    elif relative_loudness > 6.5 and 2.0 <= speech_duration < 3.5:
                                        tone = "stressed"  # Genuine loud urgency
                                    elif relative_loudness < 2.2 and speech_duration > 3.5:
                                        tone = "relaxed"   # Soft and elongated
                                    elif relative_loudness > 4.0 and speech_duration >= 2.8:
                                        tone = "focused"   # Loud and steady (explaining intensely)

                                    if tone != "neutral":
                                        from jarvis_mood import update_mood_from_audio
                                        update_mood_from_audio(tone)
                                except Exception as te:
                                    logging.debug(f"[JARVIS VAD] Tone analysis error: {te}")
                                # ---------------------------

                                logging.info(f"[JARVIS VAD] Speech Ended (Silence duration: {self.silence_duration}s).")
                                if self.on_speech_end:
                                    try:
                                        self.on_speech_end()
                                    except Exception as ee:
                                        logging.error(f"[JARVIS VAD] Speech end callback error: {ee}")

            except Exception as e:
                if not self._is_running:
                    break
                try:
                    logging.warning(f"[JARVIS VAD] Microphone stream interrupted ({e}); retrying in 3s...")
                except Exception:
                    pass
                for _ in range(30):
                    if not self._is_running:
                        break
                    time.sleep(0.1)
            finally:
                if stream is not None:
                    try:
                        stream.stop()
                        stream.close()
                    except Exception:
                        pass

        try:
            logging.info("[JARVIS VAD] Microphone thread stopped.")
        except Exception:
            pass

    def start(self) -> None:
        """เริ่มระบบ VAD ในเบื้องหลัง"""
        if self._is_running:
            return
        
        self._is_running = True
        self._worker_thread = threading.Thread(target=self._audio_processing_worker, daemon=True)
        self._worker_thread.start()

    def stop(self) -> None:
        """หยุดระบบ VAD"""
        self._is_running = False
        if hasattr(self, '_worker_thread') and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=2.0)

    def __del__(self):
        self.stop()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    manager = AudioInteractionManager(confidence_threshold=0.6, silence_duration=1.5)
    
    manager.on_speech_start = lambda: print("\n[Event] 🟢 User started speaking...")
    manager.on_speech_end = lambda: print("\n[Event] 🔴 User stopped speaking.")
    manager.on_barge_in = lambda: print("\n[Event] 💥 BARGE-IN! Stopping Jarvis TTS...")
    
    manager.start()
    
    print("\n--- Test Scenario ---")
    print("1. Speak into microphone -> Should trigger Speech Start")
    print("2. Stop speaking for 1.5s -> Should trigger Speech End")
    
    time.sleep(10)
    
    print("\n--- Testing Barge-in ---")
    manager.set_state(InteractionState.SPEAKING)
    print("Jarvis is 'SPEAKING' now. Try talking to interrupt him!")
    
    time.sleep(10)
    manager.stop()
    print("Test Completed.")
