"""
J.A.R.V.I.S. Cloud Music DJ Add-on
==================================
Modular DJ & Queue extension for C:\\JARVIS\\cloud_bot\\jarvis_cloud_voice.py.
Uses:
  - `yt-dlp` for YouTube search, direct URLs, and playlist extraction
  - `ffmpeg` + Pycord `FFmpegPCMAudio` & `PCMVolumeTransformer`
  - Generation-safe queue transitions, TTS duck/resume via `-ss`, and interactive Discord controls
"""

from __future__ import annotations

import asyncio
from collections import deque
import logging
import re
import shutil
import threading
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

try:
    import yt_dlp
except ImportError:  # pragma: no cover - optional runtime dep
    yt_dlp = None  # type: ignore

try:
    import discord
except ImportError:  # pragma: no cover - optional runtime dep
    discord = None  # type: ignore

logger = logging.getLogger("JARVIS.CloudMusic")

DEFAULT_MUSIC_VOLUME = 0.55
MAX_QUEUE_SIZE = 50
MAX_PLAYLIST_IMPORT = 15
STREAM_URL_MAX_AGE_SEC = 1800.0
COLOR_MUSIC = 0x38BDF8


class Track:
    """Represents a playable track or lazy playlist entry."""

    def __init__(
        self,
        title: str,
        webpage_url: str,
        stream_url: str = "",
        duration: int = 0,
        uploader: str = "",
        thumbnail: str = "",
        requester_id: str = "",
        requester_name: str = "",
        extracted_at: Optional[float] = None,
        http_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.title = title
        self.webpage_url = webpage_url
        self.stream_url = stream_url
        self.duration = duration
        self.uploader = uploader
        self.thumbnail = thumbnail
        self.requester_id = requester_id
        self.requester_name = requester_name
        self.extracted_at = time.monotonic() if extracted_at is None else extracted_at
        self.http_headers = dict(http_headers or {})

    @property
    def is_stream_fresh(self) -> bool:
        return bool(self.stream_url) and (time.monotonic() - self.extracted_at) < STREAM_URL_MAX_AGE_SEC


def format_duration(seconds: int, is_elapsed: bool = False) -> str:
    sec = int(seconds or 0)
    if sec <= 0:
        return "00:00" if is_elapsed else "🔴 LIVE"
    hrs, rem = divmod(sec, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


_VOICE_MUSIC_PLAY_RE = re.compile(
    r"^(?:ช่วย|กรุณา|ลอง|อยากฟัง|ขอ|เดี๋ยว)?\s*"
    r"(?:(?:เปิดเพลง|เล่นเพลง|ขอเพลง|เพิ่มเพลง|ต่อคิวเพลง|เอาเพลง|เปิดเพียง|ฝืดเพลง|อยากฟังเพลง)\s*|(?:เปิด|play)\s+)(.+?)"
    r"(?:\s*(?:ใส่(?:(?:เข้า(?:ไป)?)?ใน)?|เข้า(?:(?:ไป)?ใน)?|ลง(?:ใน)?|ต่อ)\s*(?:คิว(?:เพลง)?|เพลย์ลิสต์|playlist|queue))?"
    r"(?:\s*(?:ให้\s*ฟัง\s*หน่อย|ให้\s*ฟัง\s*ที|ฟัง\s*หน่อย|ให้\s*หน่อย|หน่อย|ที|ด้วย|ครับท่าน|นะครับ|ครับ|นะ|เลย))*\s*[.!?\s]*$",
    re.IGNORECASE,
)

_VOICE_SONG_STT_CORRECTIONS: Tuple[Tuple[str, str], ...] = (
    (r"(?:กบ\s*ใน\s*กลา|กบ\s*ใน\s*กัน\s*ล่า|กลบ\s*ใน\s*กลา|กบ\s*พอง\s*วิว|กลบ\s*ของ\s*วิว|กบ\s*ของ\s*วิว|กบ\s*ใหม่|กลบ\s*ใหม่)", "กบในกะลา หวิว"),
    (r"(?:ค่า\s*น้อย\s*สมควร\s*ตาย|ข้า\s*น้อย\s*สมควร\s*ตาย)", "ข้าน้อยสมควรตาย Big Ass"),
    (r"(?:เดิ[อร์]*\s*ของ\s*โจ\s*อี[้]?|เดอ\s*ของ\s*โจอี้)", "เด๋อ โจอี้ ภูวศิษฐ์"),
)


def _normalize_spoken_song_query(song_q: str) -> str:
    s = re.sub(r"\s+", " ", (song_q or "").strip(" ,.!?"))
    for pat, repl in _VOICE_SONG_STT_CORRECTIONS:
        if re.search(pat, s, flags=re.IGNORECASE):
            s = re.sub(pat, repl, s, flags=re.IGNORECASE)
            break
    return s.strip()
_VOICE_MUSIC_SKIP_RE = re.compile(
    r"^(?:ช่วย)?\s*(?:ข้ามเพลง|เปลี่ยนเพลง|เพลงต่อไป|เพลงถัดไป|skip(?:\s+song)?|next(?:\s+song)?)"
    r"(?:\s*(?:เลย|ที|หน่อย|ให้หน่อย|ครับ|นะครับ|ครับท่าน|นะ))*\s*[.!?\s]*$",
    re.IGNORECASE,
)
_VOICE_MUSIC_STOP_RE = re.compile(
    r"^(?:ช่วย)?\s*(?:หยุดเพลง|ปิดเพลง|เลิกเปิดเพลง|ล้างคิวเพลง|stop(?:\s+music)?)"
    r"(?:\s*(?:เลย|ที|หน่อย|ให้หน่อย|ครับ|นะครับ|ครับท่าน|นะ))*\s*[.!?\s]*$",
    re.IGNORECASE,
)
_VOICE_MUSIC_PAUSE_RE = re.compile(
    r"^(?:ช่วย)?\s*(?:พักเพลง|หยุดเล่นชั่วคราว|พอสเพลง|pause(?:\s+music)?)"
    r"(?:\s*(?:ก่อน|เลย|ที|หน่อย|ให้หน่อย|ครับ|นะครับ|ครับท่าน|นะ))*\s*[.!?\s]*$",
    re.IGNORECASE,
)
_VOICE_MUSIC_RESUME_RE = re.compile(
    r"^(?:ช่วย)?\s*(?:เล่นเพลงต่อ|เปิดเพลงต่อ|เล่นต่อ|เปิดต่อ|resume(?:\s+music)?)"
    r"(?:\s*(?:เลย|ที|หน่อย|ให้หน่อย|ครับ|นะครับ|ครับท่าน|นะ))*\s*[.!?\s]*$",
    re.IGNORECASE,
)


def parse_voice_music_command(query: str) -> Optional[Tuple[str, str]]:
    """Parses spoken DJ commands after the wake word, returning `(action, arg)` or None."""
    q = re.sub(r"\s+", " ", (query or "").strip())
    if not q:
        return None
    if _VOICE_MUSIC_SKIP_RE.match(q):
        return ("skip", "")
    if _VOICE_MUSIC_STOP_RE.match(q):
        return ("stop", "")
    if _VOICE_MUSIC_PAUSE_RE.match(q):
        return ("pause", "")
    if _VOICE_MUSIC_RESUME_RE.match(q):
        return ("resume", "")
    m = _VOICE_MUSIC_PLAY_RE.match(q)
    if m:
        song_q = _normalize_spoken_song_query(m.group(1))
        # Reject self-referential playback queries like "เปิดต่อ" or non-song questions
        if song_q and not re.match(r"^(?:อะไร|ทำไม|ยังไง|ได้ไหม|หรือเปล่า|ไหม|มั้ย|เปล่า)$", song_q):
            return ("play", song_q)
    # Tolerate short noisy Whisper filler around control verbs (e.g. 'จริง ข้ามเพลง ข้าวนี้')
    if len(q) <= 34 and not re.search(r"(?:ทำไม|ยังไง|ได้ไหม|หรือเปล่า|อะไร)", q):
        if re.search(r"(?:ข้ามเพลง|เปลี่ยนเพลง|เพลงต่อไป|เพลงถัดไป)", q):
            return ("skip", "")
        if re.search(r"(?:หยุดเพลง|(?<!เ)ปิดเพลง|เลิกเปิดเพลง|ล้างคิวเพลง)", q):
            return ("stop", "")
        if re.search(r"(?:พักเพลง|พอสเพลง)", q):
            return ("pause", "")
        if re.search(r"(?:เล่นเพลงต่อ|เปิดเพลงต่อ)", q):
            return ("resume", "")
    return None


def _pick_audio_url(info: Dict[str, Any]) -> str:
    url = str(info.get("url") or "").strip()
    if url and not url.startswith("https://manifest.googlevideo.com"):
        return url
    formats = info.get("formats") or []
    audio_only = [
        f for f in formats
        if f.get("url") and f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")
    ]
    if audio_only:
        audio_only.sort(key=lambda f: float(f.get("abr") or f.get("tbr") or 0), reverse=True)
        return str(audio_only[0]["url"])
    with_audio = [f for f in formats if f.get("url") and f.get("acodec") not in (None, "none")]
    if with_audio:
        with_audio.sort(key=lambda f: float(f.get("abr") or f.get("tbr") or 0), reverse=True)
        return str(with_audio[0]["url"])
    return url


def extract_tracks_ytdlp(
    query: str,
    requester_id: str = "",
    requester_name: str = "เพื่อน",
    max_playlist: int = MAX_PLAYLIST_IMPORT,
) -> List[Track]:
    """Resolves a search term, YouTube/SoundCloud URL, or playlist into Track entries."""
    if yt_dlp is None:
        raise RuntimeError("ยังไม่ได้ติดตั้งแพ็กเกจ `yt-dlp` ในสภาพแวดล้อม")
    q = (query or "").strip()
    if not q:
        return []

    is_url = q.startswith(("http://", "https://"))
    is_playlist_url = is_url and ("list=" in q or "/playlist" in q or "/sets/" in q)

    ydl_opts: Dict[str, Any] = {
        "format": "bestaudio[acodec=opus]/bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "nocheckcertificate": True,
        "ignoreerrors": True,
        "default_search": "ytsearch1",
        "source_address": "0.0.0.0",
        "noplaylist": not is_playlist_url,
        "extract_flat": "in_playlist" if is_playlist_url else False,
        "lazy_playlist": True,
        "playlistend": max_playlist,
        "socket_timeout": 8,
        "extractor_args": {
            "youtube": {
                "player_client": ["android"],
                "skip": ["dash", "hls", "translated_subs"],
            }
        },
    }
    target = q if is_url else f"ytsearch1:{q}"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(target, download=False)
    if not info:
        # Fallback without custom extractor_args for edge URLs
        ydl_opts.pop("extractor_args", None)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target, download=False)
    if not info:
        return []

    tracks: List[Track] = []
    if "entries" in info:
        entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)][:max_playlist]
        for idx, entry in enumerate(entries):
            wurl = str(entry.get("webpage_url") or entry.get("url") or "").strip()
            if wurl and not wurl.startswith(("http://", "https://")) and entry.get("id"):
                wurl = f"https://www.youtube.com/watch?v={entry['id']}"
            surl = "" if is_playlist_url else _pick_audio_url(entry)
            if idx == 0 and not surl and wurl:
                # Resolve first playlist entry immediately so playback starts without extra hop
                sub = extract_tracks_ytdlp(wurl, requester_id=requester_id, requester_name=requester_name, max_playlist=1)
                if sub:
                    tracks.append(sub[0])
                    continue
            tracks.append(
                Track(
                    title=str(entry.get("title") or "Unknown Track")[:140],
                    webpage_url=wurl or q,
                    stream_url=surl,
                    duration=int(entry.get("duration") or 0),
                    uploader=str(entry.get("uploader") or entry.get("channel") or "")[:80],
                    thumbnail=str(entry.get("thumbnail") or ((entry.get("thumbnails") or [{}])[-1].get("url") if isinstance(entry.get("thumbnails"), list) and entry.get("thumbnails") else "") or ""),
                    requester_id=str(requester_id),
                    requester_name=str(requester_name or "เพื่อน"),
                    http_headers=dict(entry.get("http_headers") or {}),
                )
            )
    else:
        surl = _pick_audio_url(info)
        wurl = str(info.get("webpage_url") or q)
        tracks.append(
            Track(
                title=str(info.get("title") or "Unknown Track")[:140],
                webpage_url=wurl,
                stream_url=surl,
                duration=int(info.get("duration") or 0),
                uploader=str(info.get("uploader") or info.get("channel") or "")[:80],
                thumbnail=str(info.get("thumbnail") or ((info.get("thumbnails") or [{}])[-1].get("url") if isinstance(info.get("thumbnails"), list) and info.get("thumbnails") else "") or ""),
                requester_id=str(requester_id),
                requester_name=str(requester_name or "เพื่อน"),
                http_headers=dict(info.get("http_headers") or {}),
            )
        )
    return [t for t in tracks if t.webpage_url]


def _stop_vc_playback_only(vc: Any) -> None:
    """Stops ONLY Pycord's outbound audio player without killing vc._reader (inbound mic sink)."""
    if vc is None:
        return
    player = getattr(vc, "_player", None)
    if player is not None:
        try:
            player.stop()
        except Exception:
            pass
        try:
            if hasattr(player, "is_alive") and player.is_alive() and hasattr(player, "join"):
                player.join(timeout=0.35)
        except Exception:
            pass
        try:
            vc._player = None
        except Exception:
            pass
    elif hasattr(vc, "is_playing") and not hasattr(vc, "_player"):
        try:
            if vc.is_playing() or (hasattr(vc, "is_paused") and vc.is_paused()):
                vc.stop()
        except Exception:
            pass
    fut = getattr(vc, "_player_future", None)
    if fut is not None:
        try:
            loop = getattr(vc, "loop", None)
            setter = getattr(vc, "_set_future_result_if_pending", None)
            if loop is not None and callable(setter):
                loop.call_soon_threadsafe(setter, fut, None)
        except Exception:
            pass
        try:
            vc._player_future = None
        except Exception:
            pass


class JarvisCloudMusicManager:
    """Thread-safe music queue & streaming controller plugged cleanly into JarvisCloudVoiceManager."""

    def __init__(
        self,
        voice_mgr: Any,
        extractor_fn: Optional[Callable[..., List[Track]]] = None,
    ) -> None:
        self._voice = voice_mgr
        self._extract = extractor_fn or extract_tracks_ytdlp
        self._lock = threading.RLock()
        self._queue: Deque[Track] = deque(maxlen=MAX_QUEUE_SIZE)
        self._current: Optional[Track] = None
        self._is_music_playing: bool = False
        self._is_paused: bool = False
        self._loop_track: bool = False
        self._volume: float = DEFAULT_MUSIC_VOLUME
        self._playback_gen: int = 0
        self._track_started_at: float = 0.0
        self._elapsed_before_pause: float = 0.0
        self._paused_at: float = 0.0
        self._query_cache: Dict[str, List[Track]] = {}

    @property
    def is_available(self) -> Tuple[bool, str]:
        if yt_dlp is None:
            return False, "ยังไม่ได้ติดตั้ง `yt-dlp` สำหรับสตรีมเพลงครับ"
        if not shutil.which("ffmpeg"):
            return False, "ไม่พบ `ffmpeg` ในระบบครับ"
        if discord is None:
            return False, "โมดูลเสียง Pycord ยังไม่พร้อมครับ"
        return True, ""

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._current is not None and (self._is_music_playing or self._is_paused)

    @property
    def current_track(self) -> Optional[Track]:
        with self._lock:
            return self._current

    def current_elapsed_seconds(self) -> float:
        with self._lock:
            if self._current is None:
                return 0.0
            if self._is_paused or not self._is_music_playing or self._track_started_at <= 0:
                return max(0.0, self._elapsed_before_pause)
            return max(0.0, self._elapsed_before_pause + (time.monotonic() - self._track_started_at))

    def _run_on_gateway_loop(self, coro: Any, timeout: float = 4.0) -> Any:
        loop = getattr(self._voice._bot, "_gateway_loop", None)
        if loop is None or not loop.is_running():
            coro.close()
            raise RuntimeError("Gateway event loop is not running")
        return asyncio.run_coroutine_threadsafe(coro, loop).result(timeout=timeout)

    def _build_audio_source(self, track: Track, seek_sec: float = 0.0, max_duration_sec: float = 0.0) -> Any:
        if not track.is_stream_fresh:
            refreshed = self._extract(
                track.webpage_url,
                requester_id=track.requester_id,
                requester_name=track.requester_name,
                max_playlist=1,
            )
            if not refreshed or not refreshed[0].stream_url:
                raise RuntimeError(f"ดึงสตรีมเสียงของ '{track.title}' ไม่สำเร็จ")
            track.stream_url = refreshed[0].stream_url
            track.extracted_at = time.monotonic()
            if refreshed[0].duration and not track.duration:
                track.duration = refreshed[0].duration

        before = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5 -analyzeduration 0 -probesize 32768"
        if seek_sec > 0.8:
            before += f" -ss {seek_sec:.1f}"
        opts = f"-vn -t {int(max_duration_sec)}" if max_duration_sec > 0 else "-vn"
        raw_src = discord.FFmpegPCMAudio(track.stream_url, before_options=before, options=opts)
        with self._lock:
            vol = self._volume
        return discord.PCMVolumeTransformer(raw_src, volume=vol)

    def play_quiz_clip(self, track: Track, seek_sec: float = 25.0, duration_sec: float = 16.0) -> None:
        """Plays a short song snippet in voice channel for /guesssong without triggering normal queue auto-advance."""
        vc = getattr(self._voice, "_vc", None)
        if vc is None:
            raise RuntimeError("บอทยังไม่ได้อยู่ในห้องเสียงครับ")
        # Clear any active song state cleanly before playing the quiz snippet
        with self._lock:
            self._playback_gen += 1
            self._current = None
            self._is_music_playing = False
            self._is_paused = False
            self._elapsed_before_pause = 0.0
        src = self._build_audio_source(track, seek_sec=seek_sec, max_duration_sec=duration_sec)
        play_lock = getattr(self._voice, "_play_lock", None)

        async def _dispatch_quiz() -> None:
            _stop_vc_playback_only(vc)
            vc.play(src)

        if play_lock is not None:
            with play_lock:
                self._run_on_gateway_loop(_dispatch_quiz(), timeout=5.0)
        else:
            self._run_on_gateway_loop(_dispatch_quiz(), timeout=5.0)

    def stop_quiz_clip(self) -> None:
        """Stops the active /guesssong snippet cleanly without killing the inbound voice receiver."""
        vc = getattr(self._voice, "_vc", None)
        if vc is None:
            return
        with self._lock:
            self._playback_gen += 1
        try:
            async def _stop_q() -> None:
                _stop_vc_playback_only(vc)
            self._run_on_gateway_loop(_stop_q(), timeout=2.5)
        except Exception:
            pass

    def _start_track(self, track: Track, seek_sec: float = 0.0) -> None:
        vc = getattr(self._voice, "_vc", None)
        if vc is None:
            with self._lock:
                self._current = None
                self._is_music_playing = False
                self._is_paused = False
            raise RuntimeError("บอทยังไม่ได้อยู่ในห้องเสียงครับ")

        src = self._build_audio_source(track, seek_sec=seek_sec)
        play_lock = getattr(self._voice, "_play_lock", None)

        def _after(err: Optional[Exception]) -> None:
            if err:
                logger.warning(f"[MUSIC] Stream ended with note: {err}")
            threading.Thread(target=self._handle_track_finished, args=(gen,), daemon=True, name="jarvis_music_next").start()

        async def _dispatch_play() -> None:
            _stop_vc_playback_only(vc)
            vc.play(src, after=_after)

        # Wait for any active chime/TTS sentence to finish before starting the music stream
        if play_lock is not None:
            with play_lock:
                with self._lock:
                    self._playback_gen += 1
                    gen = self._playback_gen
                    self._current = track
                    self._is_music_playing = True
                    self._is_paused = False
                    self._elapsed_before_pause = max(0.0, seek_sec)
                    self._track_started_at = time.monotonic()
                self._run_on_gateway_loop(_dispatch_play(), timeout=5.0)
        else:
            with self._lock:
                self._playback_gen += 1
                gen = self._playback_gen
                self._current = track
                self._is_music_playing = True
                self._is_paused = False
                self._elapsed_before_pause = max(0.0, seek_sec)
                self._track_started_at = time.monotonic()
            self._run_on_gateway_loop(_dispatch_play(), timeout=5.0)
        logger.info(f"[MUSIC] Now playing: {track.title} (seek={seek_sec:.1f}s, req={track.requester_name})")

    def _handle_track_finished(self, gen: int) -> None:
        next_track: Optional[Track] = None
        loop_replay: Optional[Track] = None
        text_cid: Optional[str] = None
        with self._lock:
            if gen != self._playback_gen:
                return
            if self._loop_track and self._current is not None:
                loop_replay = self._current
            elif self._queue:
                next_track = self._queue.popleft()
            else:
                self._current = None
                self._is_music_playing = False
                self._is_paused = False
                self._elapsed_before_pause = 0.0
                return
            text_cid = getattr(self._voice, "_active_text_channel_id", None)

        target = loop_replay or next_track
        if target is None:
            return
        try:
            self._start_track(target, seek_sec=0.0)
            if next_track is not None and text_cid:
                embed, comps = self.build_now_playing_payload()
                self._voice._bot.send_message(text_cid, embed=embed, components=comps)
        except Exception as exc:
            logger.warning(f"[MUSIC] Failed advancing queue: {exc}")
            with self._lock:
                self._current = None
                self._is_music_playing = False
                self._is_paused = False

    def _extract_cached(
        self,
        query: str,
        requester_id: str = "",
        requester_name: str = "เพื่อน",
    ) -> List[Track]:
        q_key = re.sub(r"\s+", " ", (query or "").strip().lower())
        if q_key:
            with self._lock:
                cached = self._query_cache.get(q_key)
                if cached and all(t.is_stream_fresh for t in cached):
                    return [
                        Track(
                            title=t.title,
                            webpage_url=t.webpage_url,
                            stream_url=t.stream_url,
                            duration=t.duration,
                            uploader=t.uploader,
                            thumbnail=t.thumbnail,
                            requester_id=str(requester_id),
                            requester_name=str(requester_name or "เพื่อน"),
                            extracted_at=t.extracted_at,
                            http_headers=t.http_headers,
                        )
                        for t in cached
                    ]
        tracks = self._extract(query, requester_id=requester_id, requester_name=requester_name)
        if tracks and q_key and len(tracks) == 1 and tracks[0].is_stream_fresh:
            with self._lock:
                if len(self._query_cache) >= 40:
                    oldest_key = next(iter(self._query_cache))
                    self._query_cache.pop(oldest_key, None)
                self._query_cache[q_key] = list(tracks)
        return tracks

    def _prewarm_next_queued_track(self) -> None:
        """Resolves lazy playlist stream_url of the next queued track in background so skip/advance is instant."""
        with self._lock:
            nxt = self._queue[0] if self._queue else None
        if nxt is None or nxt.is_stream_fresh:
            return

        def _worker() -> None:
            try:
                res = self._extract(
                    nxt.webpage_url,
                    requester_id=nxt.requester_id,
                    requester_name=nxt.requester_name,
                    max_playlist=1,
                )
                if res and res[0].stream_url:
                    nxt.stream_url = res[0].stream_url
                    nxt.extracted_at = time.monotonic()
                    if res[0].duration and not nxt.duration:
                        nxt.duration = res[0].duration
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True, name="jarvis_music_prewarm_next").start()

    def enqueue_and_play(
        self,
        query: str,
        requester_id: str = "",
        requester_name: str = "เพื่อน",
        pre_extracted_tracks: Optional[List[Track]] = None,
    ) -> Tuple[bool, str, Optional[Track], int]:
        ok, err = self.is_available
        if not ok:
            return False, err, None, 0
        tracks = (
            list(pre_extracted_tracks)
            if pre_extracted_tracks is not None
            else self._extract_cached(query, requester_id=requester_id, requester_name=requester_name)
        )
        if not tracks:
            return False, f"หาเพลงจาก `{query[:80]}` ไม่เจอเลยครับ ลองเปลี่ยนคำค้นหรือส่งลิงก์ YouTube ดูนะครับ", None, 0

        start_immediately = False
        first = tracks[0]
        rest = tracks[1:]
        with self._lock:
            if self._current is None and not self._is_music_playing and not self._is_paused:
                start_immediately = True
                for t in rest:
                    if len(self._queue) < MAX_QUEUE_SIZE:
                        self._queue.append(t)
            else:
                for t in tracks:
                    if len(self._queue) < MAX_QUEUE_SIZE:
                        self._queue.append(t)

        if start_immediately:
            self._start_track(first, seek_sec=0.0)
            if self._queue:
                self._prewarm_next_queued_track()
            extra = f" (+เพิ่มเข้าคิวอีก {len(rest)} เพลง)" if rest else ""
            return True, f"กำลังเปิด **{first.title}**{extra}", first, len(self._queue)

        if self._queue:
            self._prewarm_next_queued_track()
        msg = (
            f"เพิ่ม **{len(tracks)} เพลง** เข้าคิวเรียบร้อย (คิวทั้งหมด {len(self._queue)} เพลง)"
            if len(tracks) > 1
            else f"เพิ่ม **{first.title}** เข้าคิวอันดับที่ `#{len(self._queue)}` แล้วครับ"
        )
        return True, msg, first, len(self._queue)

    def skip(self) -> Tuple[bool, str]:
        with self._lock:
            if self._current is None:
                return False, "ตอนนี้ไม่มีเพลงเล่นอยู่ครับ"
            skipped = self._current.title
            next_track = self._queue.popleft() if self._queue else None
            self._playback_gen += 1
            if next_track is None:
                self._current = None
                self._is_music_playing = False
                self._is_paused = False
                self._elapsed_before_pause = 0.0

        vc = getattr(self._voice, "_vc", None)
        if vc is not None:
            try:
                async def _stop_now() -> None:
                    _stop_vc_playback_only(vc)
                self._run_on_gateway_loop(_stop_now(), timeout=2.5)
            except Exception:
                pass

        if next_track is not None:
            self._start_track(next_track, seek_sec=0.0)
            return True, f"ข้าม **{skipped}** → เล่น **{next_track.title}** ต่อเลยครับ!"
        return True, f"ข้าม **{skipped}** แล้วครับ (หมดคิวเพลงแล้ว)"

    def pause(self) -> Tuple[bool, str]:
        with self._lock:
            if self._current is None:
                return False, "ตอนนี้ไม่มีเพลงเล่นอยู่ครับ"
            if self._is_paused:
                return True, f"เพลง **{self._current.title}** พักไว้อยู่แล้วครับ"
            self._elapsed_before_pause += max(0.0, time.monotonic() - self._track_started_at)
            self._paused_at = time.monotonic()
            self._is_paused = True
            self._is_music_playing = False
            title = self._current.title
        vc = getattr(self._voice, "_vc", None)
        if vc is not None:
            try:
                async def _pause() -> None:
                    if hasattr(vc, "is_playing") and vc.is_playing():
                        vc.pause()
                self._run_on_gateway_loop(_pause(), timeout=2.5)
            except Exception as exc:
                return False, f"พักเพลงไม่สำเร็จ: {exc}"
        return True, f"⏸️ พักเพลง **{title}** ไว้ชั่วคราวแล้วครับ"

    def resume(self) -> Tuple[bool, str]:
        with self._lock:
            if self._current is None:
                return False, "ตอนนี้ไม่มีเพลงค้างอยู่ครับ"
            if not self._is_paused:
                return True, f"เพลง **{self._current.title}** กำลังเล่นอยู่แล้วครับ"
            cur = self._current
            seek_sec = self._elapsed_before_pause
            title = cur.title
        vc = getattr(self._voice, "_vc", None)
        if vc is not None and hasattr(vc, "is_paused") and vc.is_paused():
            with self._lock:
                self._track_started_at = time.monotonic()
                self._is_paused = False
                self._is_music_playing = True
            try:
                async def _resume() -> None:
                    if hasattr(vc, "is_paused") and vc.is_paused():
                        vc.resume()
                self._run_on_gateway_loop(_resume(), timeout=2.5)
            except Exception as exc:
                return False, f"เล่นเพลงต่อไม่สำเร็จ: {exc}"
            return True, f"▶️ เล่นเพลง **{title}** ต่อให้แล้วครับ!"
        # If stream was torn down (e.g. voice ack chime ran while paused), seamlessly re-stream at elapsed offset
        try:
            self._start_track(cur, seek_sec=seek_sec)
            return True, f"▶️ เล่นเพลง **{title}** ต่อให้แล้วครับ!"
        except Exception as exc:
            return False, f"เล่นเพลงต่อไม่สำเร็จ: {exc}"

    def mark_paused_snapshot(self, snapshot: Optional[Tuple[Track, float]]) -> Tuple[bool, str]:
        """Keeps a suspended track in paused state after a voice chime/TTS interrupted playback."""
        with self._lock:
            if snapshot is not None:
                self._current = snapshot[0]
                self._elapsed_before_pause = max(0.0, snapshot[1])
                self._is_paused = True
                self._is_music_playing = False
                return True, f"⏸️ พักเพลง **{self._current.title}** ไว้ชั่วคราวแล้วครับ"
        return self.pause()

    def toggle_pause(self) -> Tuple[bool, str]:
        with self._lock:
            paused = self._is_paused
        return self.resume() if paused else self.pause()

    def toggle_loop(self) -> Tuple[bool, bool]:
        with self._lock:
            self._loop_track = not self._loop_track
            return True, self._loop_track

    def set_volume(self, percent: int) -> Tuple[bool, int]:
        clamped = max(10, min(150, int(percent)))
        vol = clamped / 100.0
        with self._lock:
            self._volume = vol
        vc = getattr(self._voice, "_vc", None)
        src = getattr(vc, "source", None) if vc is not None else None
        if src is not None and hasattr(src, "volume"):
            try:
                src.volume = vol
            except Exception:
                pass
        return True, clamped

    def stop(self) -> Tuple[bool, str]:
        with self._lock:
            had_any = self._current is not None or len(self._queue) > 0
            self._playback_gen += 1
            self._queue.clear()
            self._current = None
            self._is_music_playing = False
            self._is_paused = False
            self._elapsed_before_pause = 0.0
        vc = getattr(self._voice, "_vc", None)
        if vc is not None:
            try:
                async def _stop_now() -> None:
                    _stop_vc_playback_only(vc)
                self._run_on_gateway_loop(_stop_now(), timeout=2.5)
            except Exception:
                pass
        return True, "⏹️ หยุดเล่นเพลงและล้างคิวเรียบร้อยแล้วครับ" if had_any else "ตอนนี้ไม่ได้เปิดเพลงอยู่ครับ"

    def suspend_for_tts(self) -> Optional[Tuple[Track, float]]:
        """Pauses & tears down current FFmpeg stream safely so TTS chime+reply can use vc.play without colliding."""
        with self._lock:
            if self._current is None or not self._is_music_playing:
                return None
            track = self._current
            elapsed = max(0.0, self._elapsed_before_pause + (time.monotonic() - self._track_started_at))
            self._playback_gen += 1
            self._elapsed_before_pause = elapsed
            self._is_music_playing = False
        vc = getattr(self._voice, "_vc", None)
        if vc is not None:
            try:
                async def _stop_now() -> None:
                    _stop_vc_playback_only(vc)
                self._run_on_gateway_loop(_stop_now(), timeout=2.0)
            except Exception:
                pass
        return track, elapsed

    def resume_after_tts(self, snapshot: Optional[Tuple[Track, float]]) -> None:
        if not snapshot:
            return
        track, elapsed = snapshot
        if getattr(self._voice, "_vc", None) is None:
            return
        with self._lock:
            # Skip resuming if stop()/skip() cleared or replaced this track during TTS
            if self._current is not track or self._is_paused:
                return
        try:
            self._start_track(track, seek_sec=elapsed)
        except Exception as exc:
            logger.warning(f"[MUSIC] Could not resume '{track.title}' after TTS: {exc}")

    def build_now_playing_payload(self) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        with self._lock:
            cur = self._current
            paused = self._is_paused
            loop_on = self._loop_track
            vol_pct = int(round(self._volume * 100))
            q_list = list(self._queue)

        if cur is None:
            embed = {
                "title": "🎵 J.A.R.V.I.S. Stark DJ — คิวเพลงว่างอยู่",
                "description": "พิมพ์ `/play <ชื่อเพลงหรือลิงก์ YouTube>` หรือพูด **`จราวิส เปิดเพลง ...`** เพื่อเริ่มเปิดเพลงได้เลยครับ!",
                "color": COLOR_MUSIC,
            }
            return embed, []

        status_badge = "⏸️ พักชั่วคราว" if paused else "🎶 กำลังเล่นอยู่"
        elapsed_str = format_duration(int(self.current_elapsed_seconds()), is_elapsed=True)
        total_str = format_duration(cur.duration)
        req_tag = f"<@{cur.requester_id}>" if cur.requester_id.isdigit() else cur.requester_name
        desc_lines = [
            f"**[{cur.title}]({cur.webpage_url})**",
            f"{status_badge} • ⏱️ `{elapsed_str} / {total_str}` • 🔊 `{vol_pct}%` • 🔁 `{'ON' if loop_on else 'OFF'}`",
            f"ขอโดย: {req_tag}" + (f" • ช่อง: *{cur.uploader}*" if cur.uploader else ""),
        ]
        if q_list:
            preview = "\n".join(
                f"`{i + 1}.` **{t.title[:60]}** (`{format_duration(t.duration)}`)"
                for i, t in enumerate(q_list[:5])
            )
            more = f"\n*...และอีก {len(q_list) - 5} เพลงในคิว*" if len(q_list) > 5 else ""
            desc_lines.append(f"\n**📜 คิวถัดไป ({len(q_list)} เพลง):**\n{preview}{more}")
        else:
            desc_lines.append("\n*📜 คิวถัดไป: ยังไม่มีเพลงต่อคิว*")

        embed: Dict[str, Any] = {
            "title": "🎧 Stark Tower Sound System • Now Playing",
            "description": "\n".join(desc_lines),
            "color": COLOR_MUSIC,
            "footer": {"text": "J.A.R.V.I.S. Cloud DJ • พิมพ์ /play หรือสั่ง 'จราวิส เปิดเพลง ...'"},
        }
        if cur.thumbnail:
            embed["thumbnail"] = {"url": cur.thumbnail}

        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 2 if not paused else 3, "label": "▶️ เล่นต่อ" if paused else "⏸️ พัก", "custom_id": "jarvis:music:toggle"},
                {"type": 2, "style": 1, "label": "⏭️ ข้าม", "custom_id": "jarvis:music:skip"},
                {"type": 2, "style": 3 if loop_on else 2, "label": "🔁 วนซ้ำ: ON" if loop_on else "🔁 วนซ้ำ", "custom_id": "jarvis:music:loop"},
                {"type": 2, "style": 2, "label": "📜 รีเฟรชคิว", "custom_id": "jarvis:music:queue"},
                {"type": 2, "style": 4, "label": "⏹️ หยุด", "custom_id": "jarvis:music:stop"},
            ],
        }]
        return embed, comps

    def build_queued_payload(self, track: Track, position: int, added_count: int = 1) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Compact 'Added to Queue' card showing the newly queued track's OWN thumbnail instead of repeating Now Playing."""
        req_tag = f"<@{track.requester_id}>" if track.requester_id.isdigit() else track.requester_name
        total_str = format_duration(track.duration)
        with self._lock:
            cur = self._current
            q_total = len(self._queue)
        cur_note = f"\n🎶 กำลังเล่นอยู่ตอนนี้: **{cur.title[:70]}**" if cur else ""
        extra_note = f"\n📦 เพิ่มเพลย์ลิสต์เข้าคิวทั้งหมด **`{added_count}` เพลง** (คิวรวม `{q_total}` เพลง)" if added_count > 1 else ""
        embed: Dict[str, Any] = {
            "title": f"➕ เพิ่มเข้าคิวอันดับที่ #{max(1, int(position))}",
            "description": (
                f"**[{track.title}]({track.webpage_url})**\n"
                f"⏱️ `{total_str}` • ขอโดย: {req_tag}"
                + (f" • ช่อง: *{track.uploader}*" if track.uploader else "")
                + extra_note
                + cur_note
            ),
            "color": COLOR_MUSIC,
            "footer": {"text": "J.A.R.V.I.S. Cloud DJ • การ์ด Now Playing จะขึ้นอัตโนมัติเมื่อถึงคิวเพลงนี้"},
        }
        if track.thumbnail:
            embed["thumbnail"] = {"url": track.thumbnail}
        comps = [{
            "type": 1,
            "components": [
                {"type": 2, "style": 2, "label": "📜 ดูคิวทั้งหมด", "custom_id": "jarvis:music:queue_view"},
            ],
        }]
        return embed, comps
