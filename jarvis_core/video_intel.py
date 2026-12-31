"""
jarvis_core/video_intel.py
─────────────────────────────────────────────────────────────────────────────
True Native Video Intelligence for J.A.R.V.I.S. (NO manual frame-by-frame slicing!).

Supports BOTH modes requested:
  1. `analyze_video_file()` — Uploads raw video (.mp4/.mov/.webm/.mkv/.avi) straight
     to Gemini Files API so the model understands full motion, timeline, and audio
     in a single native request, then deletes the remote copy immediately after.
  2. `LiveVideoStreamSession` — Streams continuous live desktop or webcam JPEG chunks
     over Gemini Live BidiGenerateContent WebSocket (`gemini-3.1-flash-live-preview`)
     using smart frame-diff gating (reusing DesktopFrameDiffWatcher) so the agent
     watches continuously with minimal RAM/bandwidth on 8 GB laptops.
"""

from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import os
import threading
import time
from collections import deque
from typing import Any, Callable, Deque, Dict, Optional, Tuple

logger = logging.getLogger("JARVIS.VideoIntel")

SUPPORTED_VIDEO_MIME: Dict[str, str] = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
    ".mkv": "video/x-matroska",
    ".avi": "video/x-msvideo",
    ".mpeg": "video/mpeg",
    ".mpg": "video/mpeg",
}

DEFAULT_MAX_VIDEO_MB = float(os.getenv("JARVIS_MAX_VIDEO_MB", "200"))
DEFAULT_LIVE_MODEL = "gemini-3.1-flash-live-preview"
DEFAULT_LIVE_TEMP = 0.45
DEFAULT_LIVE_VOICE = "Iapetus"


def _get_live_ws_defaults() -> Tuple[str, float, str]:
    """Read tuned defaults from env or match local_engine.py constants."""
    model = (os.getenv("JARVIS_GEMINI_LIVE_MODELS", "").split(",")[0] or "").strip() or DEFAULT_LIVE_MODEL
    voice = (os.getenv("JARVIS_GEMINI_TTS_VOICE") or "").strip() or DEFAULT_LIVE_VOICE
    return model, DEFAULT_LIVE_TEMP, voice


def _get_file_state_name(file_obj: Any) -> str:
    state = getattr(file_obj, "state", "")
    name = getattr(state, "name", None)
    if name:
        return str(name).upper()
    return str(state).upper().split(".")[-1]


def analyze_video_file(
    file_path: str,
    question: str = "สรุปเนื้อหาสำคัญ เหตุการณ์ตามลำดับเวลา และสิ่งที่ได้ยินในวิดีโอนี้เป็นภาษาไทยแบบกระชับครับ",
    *,
    model: Optional[str] = None,
    max_mb: float = DEFAULT_MAX_VIDEO_MB,
    poll_interval_sec: float = 1.5,
    poll_timeout_sec: float = 90.0,
    delete_after: bool = True,
    client: Any = None,
) -> Dict[str, Any]:
    """
    Analyze a local video file natively via Gemini Files API (video + audio + timeline)
    without manually extracting frames with OpenCV/FFmpeg.
    """
    clean_path = os.path.abspath(str(file_path or "").strip().strip('"').strip("'"))
    if not clean_path or not os.path.isfile(clean_path):
        raise FileNotFoundError(f"ไม่พบไฟล์วิดีโอที่: {clean_path}")

    ext = os.path.splitext(clean_path)[1].lower()
    mime_type = SUPPORTED_VIDEO_MIME.get(ext)
    if not mime_type:
        raise ValueError(
            f"ไม่รองรับนามสกุล '{ext}' (รองรับ: {', '.join(sorted(SUPPORTED_VIDEO_MIME.keys()))})"
        )

    size_bytes = os.path.getsize(clean_path)
    size_mb = round(size_bytes / (1024.0 * 1024.0), 2)
    if size_mb > max_mb:
        raise ValueError(f"ไฟล์วิดีโอใหญ่เกินขีดจำกัด ({size_mb} MB > {max_mb} MB)")

    if client is None:
        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        if not api_key:
            raise RuntimeError("ยังไม่ได้ตั้งค่า GEMINI_API_KEY สำหรับวิเคราะห์วิดีโอครับท่าน")
        from google import genai  # type: ignore

        client = genai.Client(api_key=api_key)

    target_model = (model or os.getenv("GEMINI_VIDEO_MODEL") or os.getenv("GEMINI_MODEL") or "gemini-2.5-flash").strip()
    t0 = time.perf_counter()
    uploaded = None
    deleted_remote = False

    result: Optional[Dict[str, Any]] = None
    try:
        logger.info(f"[VideoIntel] Uploading native video ({size_mb} MB, {mime_type}): {os.path.basename(clean_path)}")
        uploaded = client.files.upload(file=clean_path)

        # Wait until Gemini finishes ingesting the video timeline/audio track
        deadline = time.monotonic() + max(5.0, float(poll_timeout_sec))
        state_name = _get_file_state_name(uploaded)
        while state_name == "PROCESSING":
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Gemini ใช้เวลาประมวลผลวิดีโอนานเกิน {poll_timeout_sec:.0f} วินาทีครับ")
            time.sleep(max(0.01, float(poll_interval_sec)))
            uploaded = client.files.get(name=uploaded.name)
            state_name = _get_file_state_name(uploaded)

        if state_name == "FAILED":
            raise RuntimeError("Gemini ประมวลผลไฟล์วิดีโอไม่สำเร็จ (state=FAILED)")

        prompt = (question or "").strip() or "สรุปวิดีโอนี้เป็นภาษาไทย"
        resp = client.models.generate_content(
            model=target_model,
            contents=[uploaded, prompt],
        )
        answer = (getattr(resp, "text", None) or "").strip()
        elapsed = round(time.perf_counter() - t0, 2)
        result = {
            "status": "ok",
            "mode": "native_files_api",
            "file_path": clean_path,
            "file_name": os.path.basename(clean_path),
            "mime_type": mime_type,
            "size_mb": size_mb,
            "model": target_model,
            "elapsed_sec": elapsed,
            "answer": answer,
            "deleted_remote": False,
        }
        return result
    finally:
        if delete_after and uploaded is not None and getattr(uploaded, "name", None):
            try:
                client.files.delete(name=uploaded.name)
                deleted_remote = True
                logger.info(f"[VideoIntel] Deleted remote video copy: {uploaded.name}")
            except Exception as exc:
                logger.debug(f"[VideoIntel] Remote cleanup warning: {exc}")
        if result is not None:
            result["deleted_remote"] = deleted_remote


def build_realtime_video_chunk(jpeg_b64: str) -> Dict[str, Any]:
    """Build Gemini Live BidiGenerateContent `realtimeInput.video` chunk payload."""
    clean_b64 = jpeg_b64.split(",", 1)[1] if "," in jpeg_b64 else jpeg_b64
    return {
        "realtimeInput": {
            "video": {
                "mimeType": "image/jpeg",
                "data": clean_b64,
            }
        }
    }


def _grab_source_frame(source: str = "screen", camera_index: int = 0, max_width: int = 960, quality: int = 62) -> Tuple[Optional[Any], Optional[str]]:
    """Capture a compact frame from screen or webcam as (PIL.Image, jpeg_base64)."""
    try:
        from PIL import Image  # lazy import

        if source == "camera":
            import cv2  # lazy import

            cap = cv2.VideoCapture(camera_index)
            if not cap.isOpened():
                return None, None
            try:
                ok, frame = cap.read()
                if not ok or frame is None:
                    return None, None
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                img = Image.fromarray(rgb)
            finally:
                cap.release()
        else:
            from PIL import ImageGrab  # lazy import

            img = ImageGrab.grab().convert("RGB")

        if img.width > max_width:
            nh = int(img.height * (max_width / float(img.width)))
            img = img.resize((max_width, nh))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=int(quality))
        return img, base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as exc:
        logger.debug(f"[VideoIntel] Frame grab failed ({source}): {exc}")
        return None, None


class LiveVideoStreamSession:
    """
    Continuous Live Screen/Camera Video Streamer backed by Gemini Live WebSocket.
    Skydive-style low-RAM design:
      - Default 1.0 FPS (clamped 0.2–2.0 FPS)
      - Frame-diff gating via `DesktopFrameDiffWatcher` + 5s heartbeat frame
      - Text replies buffered cleanly for HUD / Dynamic Island / voice output
      - Explicit start/stop lifecycle (zero background cost when idle)
    """

    def __init__(
        self,
        source: str = "screen",
        fps: float = 1.0,
        *,
        max_width: int = 960,
        jpeg_quality: int = 62,
        heartbeat_sec: float = 5.0,
        camera_index: int = 0,
        frame_grab_fn: Optional[Callable[[], Tuple[Optional[Any], Optional[str]]]] = None,
        on_reply: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.source = "camera" if str(source).lower() == "camera" else "screen"
        self.fps = min(2.0, max(0.2, float(fps)))
        self.max_width = int(max_width)
        self.jpeg_quality = int(jpeg_quality)
        self.heartbeat_sec = float(heartbeat_sec)
        self.camera_index = int(camera_index)
        self._frame_grab_fn = frame_grab_fn
        self._on_reply = on_reply

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._pending_prompts: "asyncio.Queue[str] | None" = None
        self._running = False
        self._frames_sent = 0
        self._frames_skipped = 0
        self._last_error: Optional[str] = None
        self._started_at: float = 0.0
        self._last_reply: str = ""
        self._replies: Deque[str] = deque(maxlen=20)
        self._lock = threading.Lock()
        self._model, self._temperature, self._voice = _get_live_ws_defaults()

    def get_status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "source": self.source,
                "fps": self.fps,
                "model": self._model,
                "frames_sent": self._frames_sent,
                "frames_skipped": self._frames_skipped,
                "uptime_sec": round(time.time() - self._started_at, 1) if (self._running and self._started_at) else 0.0,
                "last_reply": self._last_reply,
                "last_error": self._last_error,
            }

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self._running:
                return self.get_status()
            api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
            if not api_key:
                raise RuntimeError("ยังไม่ได้ตั้งค่า GEMINI_API_KEY สำหรับสตรีมวิดีโอสดครับท่าน")
            self._stop_event.clear()
            self._frames_sent = 0
            self._frames_skipped = 0
            self._last_error = None
            self._started_at = time.time()
            self._running = True
            self._thread = threading.Thread(
                target=self._run_thread,
                args=(api_key,),
                daemon=True,
                name=f"JarvisLiveVideo-{self.source}",
            )
            self._thread.start()
        return self.get_status()

    def ask(self, prompt: str) -> bool:
        """Send a real-time question about what is currently streaming on screen/camera."""
        clean = (prompt or "").strip()
        if not clean or not self._running or self._loop is None or self._pending_prompts is None:
            return False
        self._loop.call_soon_threadsafe(self._pending_prompts.put_nowait, clean)
        return True

    def stop(self, timeout: float = 3.0) -> Dict[str, Any]:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        with self._lock:
            self._running = False
            self._thread = None
        return self.get_status()

    def _run_thread(self, api_key: str) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._pending_prompts = asyncio.Queue()
        try:
            loop.run_until_complete(self._ws_session(api_key))
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            logger.warning(f"[VideoIntel] Live stream ended with error: {exc}")
        finally:
            with self._lock:
                self._running = False
            self._loop = None
            self._pending_prompts = None
            loop.close()

    async def _ws_session(self, api_key: str) -> None:
        import websockets  # type: ignore
        from jarvis_core.desktop_copilot import DesktopFrameDiffWatcher

        ws_url = (
            "wss://generativelanguage.googleapis.com/ws/"
            f"google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent?key={api_key}"
        )
        setup_msg = {
            "setup": {
                "model": f"models/{self._model}",
                "generationConfig": {
                    # gemini-3.1-flash-live-preview requires AUDIO modality;
                    # enable outputAudioTranscription so we receive exact Thai text too!
                    "responseModalities": ["AUDIO"],
                    "temperature": self._temperature,
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": self._voice}}
                    },
                },
                "outputAudioTranscription": {},
                "systemInstruction": {
                    "parts": [
                        {
                            "text": (
                                "You are J.A.R.V.I.S. watching the user's live screen/camera stream. "
                                "Answer concisely in Thai (1 short sentence) based on the continuous video feed."
                            )
                        }
                    ]
                },
            }
        }

        watcher = DesktopFrameDiffWatcher(threshold=0.025)
        interval = 1.0 / self.fps
        last_sent_ts = 0.0

        async with websockets.connect(ws_url, open_timeout=6.0, close_timeout=2.0) as ws:
            await ws.send(json.dumps(setup_msg))
            await asyncio.wait_for(ws.recv(), timeout=6.0)
            logger.info(f"[VideoIntel] Live stream connected ({self._model}, source={self.source}, fps={self.fps})")

            async def _send_loop() -> None:
                nonlocal last_sent_ts
                while not self._stop_event.is_set():
                    t_start = time.monotonic()
                    img, b64 = (
                        self._frame_grab_fn()
                        if self._frame_grab_fn is not None
                        else _grab_source_frame(self.source, self.camera_index, self.max_width, self.jpeg_quality)
                    )
                    if img is not None and b64:
                        diff = watcher.check_changed(img)
                        heartbeat_due = (time.monotonic() - last_sent_ts) >= self.heartbeat_sec
                        if diff["changed"] or heartbeat_due:
                            await ws.send(json.dumps(build_realtime_video_chunk(b64)))
                            last_sent_ts = time.monotonic()
                            with self._lock:
                                self._frames_sent += 1
                        else:
                            with self._lock:
                                self._frames_skipped += 1

                    # Flush any queued user questions immediately
                    while self._pending_prompts is not None and not self._pending_prompts.empty():
                        q = self._pending_prompts.get_nowait()
                        await ws.send(json.dumps({
                            "clientContent": {
                                "turns": [{"role": "user", "parts": [{"text": q}]}],
                                "turnComplete": True,
                            }
                        }))

                    elapsed = time.monotonic() - t_start
                    await asyncio.sleep(max(0.05, interval - elapsed))

            async def _recv_loop() -> None:
                buf = []
                while not self._stop_event.is_set():
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                    except asyncio.TimeoutError:
                        continue
                    except Exception:
                        break
                    try:
                        msg = json.loads(raw)
                    except Exception:
                        continue
                    sc = msg.get("serverContent") or {}
                    # Read transcript chunks from outputAudioTranscription (native audio live models)
                    out_tr = sc.get("outputTranscription") or {}
                    if isinstance(out_tr, dict) and out_tr.get("text"):
                        buf.append(str(out_tr["text"]))
                    mt = sc.get("modelTurn") or {}
                    for part in mt.get("parts") or []:
                        if isinstance(part, dict) and part.get("text"):
                            buf.append(str(part["text"]))
                    if sc.get("turnComplete") and buf:
                        full = "".join(buf).strip()
                        buf.clear()
                        if full:
                            with self._lock:
                                self._last_reply = full
                                self._replies.append(full)
                            if callable(self._on_reply):
                                try:
                                    self._on_reply(full)
                                except Exception:
                                    pass

            await asyncio.gather(_send_loop(), _recv_loop())


# Singleton live stream controller (never auto-started)
_STREAM_LOCK = threading.Lock()
_ACTIVE_STREAM: Optional[LiveVideoStreamSession] = None


def start_live_video_stream(source: str = "screen", fps: float = 1.0, on_reply: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    global _ACTIVE_STREAM
    with _STREAM_LOCK:
        if _ACTIVE_STREAM is not None:
            _ACTIVE_STREAM.stop(timeout=1.5)
        _ACTIVE_STREAM = LiveVideoStreamSession(source=source, fps=fps, on_reply=on_reply)
        return _ACTIVE_STREAM.start()


def ask_live_video_stream(prompt: str) -> bool:
    with _STREAM_LOCK:
        if _ACTIVE_STREAM is None:
            return False
        return _ACTIVE_STREAM.ask(prompt)


def stop_live_video_stream() -> Dict[str, Any]:
    global _ACTIVE_STREAM
    with _STREAM_LOCK:
        if _ACTIVE_STREAM is None:
            return {"running": False, "frames_sent": 0, "frames_skipped": 0}
        st = _ACTIVE_STREAM.stop(timeout=2.5)
        _ACTIVE_STREAM = None
        return st


def get_live_video_stream_status() -> Dict[str, Any]:
    with _STREAM_LOCK:
        if _ACTIVE_STREAM is None:
            return {"running": False, "source": "none", "fps": 0.0, "frames_sent": 0, "frames_skipped": 0}
        return _ACTIVE_STREAM.get_status()
