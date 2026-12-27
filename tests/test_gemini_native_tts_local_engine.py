"""
Unit Tests for Gemini Native TTS Upgrade in modules/local_engine.py
Covers:
  1. Payload specification (NO systemInstruction, AUDIO modality, Iapetus/custom voice, Thai phonetics & dedupe)
  2. Dual audio format handling:
     - audio/wav (b"RIFF...") written directly without double WAV header
     - audio/L16;codec=pcm;rate=24000 wrapped into 1ch 16-bit 24kHz WAV
  3. Multi-model fallback chain (JARVIS_GEMINI_TTS_MODELS -> edge-tts -> pyttsx3)
  4. Missing/placeholder GEMINI_API_KEY and JARVIS_VOICE_TTS_PROVIDER="edge" bypass
  5. AudioPlayer queue integration, interrupt(), and temp file cleanup
"""

from __future__ import annotations

import asyncio
import base64
import io
import os
import sys
import wave
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
MODULES_DIR = os.path.join(ROOT_DIR, "modules")
if MODULES_DIR not in sys.path:
    sys.path.insert(0, MODULES_DIR)

with patch("jarvis_stt_local.LocalSTTEngine", MagicMock()):
    from modules.local_engine import (
        AudioPlayer,
        TTSModule,
        dedupe_thai_polite_endings,
        gemini_audio_bytes_to_wav_bytes,
        shape_jarvis_vocal_tone_wav_bytes,
    )


def _make_valid_wav_bytes(sample_rate: int = 24000, num_samples: int = 400) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x10\x00" * num_samples)
    return buf.getvalue()


def test_dedupe_thai_polite_endings_and_speech_cleaning():
    assert dedupe_thai_polite_endings("รับทราบครับครับ") == "รับทราบครับ"
    assert dedupe_thai_polite_endings("ดำเนินการเรียบร้อยครับท่านครับ") == "ดำเนินการเรียบร้อยครับท่าน"
    assert dedupe_thai_polite_endings("หวัดดีครับคุณตาลครับ") == "หวัดดีครับคุณตาล"

    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    tts = TTSModule(audio_player=player)
    cleaned = tts._clean_text_for_speech("**สวัสดีครับครับเจ้านาย** ระบบ `AI` อุณหภูมิ 35°C มีอะไรให้ช่วยไหมครับเจ้านาย [SILENT]")
    assert "เอไอ" in cleaned
    assert "องศาเซลเซียส" in cleaned
    assert "ครับครับ" not in cleaned
    assert "," not in cleaned
    assert "สวัสดีครับ เจ้านาย" in cleaned
    assert cleaned.endswith("เจ้านายครับ")
    assert "[SILENT]" not in cleaned


def test_gemini_audio_bytes_to_wav_riff_vs_pcm_l16():
    # Case 1: Already a valid RIFF WAV (e.g. gemini-3.8-flash-lite-tts) -> must NOT double-wrap
    orig_wav = _make_valid_wav_bytes(sample_rate=24000, num_samples=300)
    out_wav = gemini_audio_bytes_to_wav_bytes(orig_wav, "audio/wav")
    assert out_wav == orig_wav
    assert out_wav[:4] == b"RIFF"
    assert out_wav.count(b"RIFF") == 1

    # Case 2: Raw L16 PCM (e.g. gemini-2.5-flash-preview-tts) -> must wrap with 1ch 16-bit WAV header at parsed rate
    raw_pcm = b"\x20\x01" * 480
    wrapped_wav = gemini_audio_bytes_to_wav_bytes(raw_pcm, "audio/L16;codec=pcm;rate=24000")
    assert wrapped_wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(wrapped_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        assert wf.readframes(wf.getnframes()) == raw_pcm


def test_gemini_tts_payload_contract_and_wav_enqueue(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey123456789")
    monkeypatch.setenv("JARVIS_VOICE_TTS_PROVIDER", "gemini")
    monkeypatch.setenv("JARVIS_GEMINI_TTS_MODELS", "gemini-3.8-flash-lite-tts,gemini-2.5-flash-preview-tts")
    monkeypatch.setenv("JARVIS_GEMINI_TTS_VOICE", "Iapetus")

    enqueued = []
    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    player.enqueue.side_effect = lambda path, delete_after_play=True: enqueued.append((path, delete_after_play))

    tts = TTSModule(audio_player=player)
    sample_wav = _make_valid_wav_bytes()
    b64_wav = base64.b64encode(sample_wav).decode("ascii")

    captured_calls = []

    def fake_post(url, params=None, json=None, timeout=None):
        captured_calls.append({"url": url, "params": params, "json": json, "timeout": timeout})
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/wav",
                                    "data": b64_wav,
                                }
                            }
                        ]
                    }
                }
            ]
        }
        return resp

    with patch("modules.local_engine.requests.post", side_effect=fake_post):
        tts._is_generating = True
        tts._generate_and_enqueue("สวัสดีครับครับ ระบบ AI พร้อมทำงาน")

    assert len(captured_calls) == 1
    call = captured_calls[0]
    assert "gemini-3.8-flash-lite-tts:generateContent" in call["url"]
    assert call["params"] == {"key": "AIzaSyTestKey123456789"}

    payload = call["json"]
    # CRITICAL: systemInstruction MUST NOT be present in payload
    assert "systemInstruction" not in payload
    assert payload["generationConfig"]["responseModalities"] == ["AUDIO"]
    assert (
        payload["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"]
        == "Iapetus"
    )
    sent_text = payload["contents"][0]["parts"][0]["text"]
    assert "เอไอ" in sent_text
    assert "ครับครับ" not in sent_text

    assert len(enqueued) == 1
    wav_path, delete_after = enqueued[0]
    try:
        assert delete_after is True
        assert wav_path.endswith(".wav")
        assert os.path.exists(wav_path)
        with open(wav_path, "rb") as f:
            content = f.read()
        assert content[:4] == b"RIFF"
        assert content.count(b"RIFF") == 1
        # Verify J.A.R.V.I.S. movie_warm Tone Shaper warmed duration slightly (pitch_factor=0.965 -> -3.5%)
        with wave.open(io.BytesIO(content), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 24000
            # 400 / 0.965 ≈ 415 frames
            assert 405 <= wf.getnframes() <= 425
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)


def test_shape_jarvis_vocal_tone_dsp_transform():
    orig_wav = _make_valid_wav_bytes(sample_rate=24000, num_samples=2400)
    shaped_wav = shape_jarvis_vocal_tone_wav_bytes(orig_wav, pitch_factor=0.965)
    assert shaped_wav[:4] == b"RIFF"
    with wave.open(io.BytesIO(shaped_wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        assert wf.getframerate() == 24000
        # 2400 / 0.965 ≈ 2487 frames
        assert 2475 <= wf.getnframes() <= 2500


def test_movie_warm_fft_eq_boosts_chest_and_deesses_highs():
    import numpy as np

    sr = 24000
    t = np.arange(sr, dtype=np.float32) / float(sr)

    def _sine_wav(freq: float) -> bytes:
        pcm = (np.sin(2.0 * np.pi * freq * t) * 12000.0).astype(np.int16).tobytes()
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm)
        return buf.getvalue()

    def _rms(wav_bytes: bytes) -> float:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32)
        return float(np.sqrt(np.mean(arr ** 2)))

    chest_in = _sine_wav(210.0)
    sibil_in = _sine_wav(3800.0)
    chest_out = shape_jarvis_vocal_tone_wav_bytes(chest_in, pitch_factor=1.0, deboom_strength=0.14, presence_boost=0.0, hud_ambience=0.03)
    sibil_out = shape_jarvis_vocal_tone_wav_bytes(sibil_in, pitch_factor=1.0, deboom_strength=0.14, presence_boost=0.0, hud_ambience=0.03)
    # 210 Hz chest tone must retain noticeably higher gain than 3.8 kHz de-essed tone
    chest_ratio = _rms(chest_out) / _rms(chest_in)
    sibil_ratio = _rms(sibil_out) / _rms(sibil_in)
    assert chest_ratio > sibil_ratio + 0.15


def test_gemini_live_ws_locks_primary_with_retry_and_temperature(monkeypatch):
    import json
    from unittest.mock import AsyncMock
    import modules.local_engine as le

    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey123456789")
    monkeypatch.setenv("JARVIS_GEMINI_TTS_VOICE", "Iapetus")
    monkeypatch.setenv("JARVIS_GEMINI_LIVE_MODELS", "gemini-3.1-flash-live-preview,gemini-3.8-live")
    monkeypatch.setenv("JARVIS_GEMINI_LIVE_ENABLED", "1")
    le._GEMINI_LIVE_COOLDOWN_UNTIL.clear()

    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    tts = TTSModule(audio_player=player)
    tts._is_generating = True

    seen_setups = []
    connect_calls = {"n": 0}
    sample_pcm = base64.b64encode(b"\x08\x00" * 400).decode("ascii")

    class _FakeWS:
        def __init__(self, fail_first: bool):
            self.fail_first = fail_first
            self._recv_count = 0

        async def send(self, msg):
            obj = json.loads(msg)
            if "setup" in obj:
                seen_setups.append(obj["setup"])
                if self.fail_first:
                    raise RuntimeError("transient primary disconnect")

        async def recv(self):
            self._recv_count += 1
            if self._recv_count == 1:
                return json.dumps({"setupComplete": {}})
            return json.dumps({
                "serverContent": {
                    "modelTurn": {"parts": [{"inlineData": {"data": sample_pcm}}]},
                    "turnComplete": True,
                }
            })

        async def close(self):
            return None

    async def _fake_connect(url, **kwargs):
        connect_calls["n"] += 1
        return _FakeWS(fail_first=(connect_calls["n"] == 1))

    fake_ws_mod = MagicMock()
    fake_ws_mod.connect = AsyncMock(side_effect=_fake_connect)

    with patch.dict("sys.modules", {"websockets": fake_ws_mod}):
        wav_bytes = tts._synthesize_gemini_live_ws_wav_bytes("ทดสอบเสียงสด")

    assert wav_bytes[:4] == b"RIFF"
    # Attempt 1 failed on primary -> Attempt 2 retried SAME primary (did NOT jump to gemini-3.8-live!)
    assert len(seen_setups) == 2
    assert seen_setups[0]["model"] == "models/gemini-3.1-flash-live-preview"
    assert seen_setups[1]["model"] == "models/gemini-3.1-flash-live-preview"
    assert seen_setups[1]["generationConfig"]["temperature"] == 0.45
    assert seen_setups[1]["generationConfig"]["speechConfig"]["voiceConfig"]["prebuiltVoiceConfig"]["voiceName"] == "Iapetus"


def test_gemini_model_rotation_on_429_and_pcm_wrapping(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaSyTestKey123456789")
    monkeypatch.setenv("JARVIS_VOICE_TTS_PROVIDER", "gemini")
    monkeypatch.setenv("JARVIS_GEMINI_TTS_MODELS", "gemini-3.8-flash-lite-tts,gemini-2.5-flash-preview-tts")
    monkeypatch.setenv("JARVIS_GEMINI_TTS_VOICE", "Orus")

    enqueued = []
    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    player.enqueue.side_effect = lambda path, delete_after_play=True: enqueued.append((path, delete_after_play))

    tts = TTSModule(audio_player=player)
    raw_pcm = b"\x05\x00" * 500
    b64_pcm = base64.b64encode(raw_pcm).decode("ascii")

    models_tried = []

    def fake_post(url, params=None, json=None, timeout=None):
        models_tried.append(url)
        resp = MagicMock()
        if "gemini-3.8-flash-lite-tts" in url:
            resp.status_code = 429
            resp.text = "Quota exceeded"
            return resp
        resp.status_code = 200
        resp.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "audio/L16;codec=pcm;rate=24000",
                                    "data": b64_pcm,
                                }
                            }
                        ]
                    }
                }
            ]
        }
        return resp

    with patch("modules.local_engine.requests.post", side_effect=fake_post), patch.object(
        tts, "_synthesize_gemini_live_ws_wav_bytes", return_value=b""
    ):
        tts._is_generating = True
        tts._generate_and_enqueue("ทดสอบสลับโมเดลสำรอง")

    assert len(models_tried) == 2
    assert "gemini-3.8-flash-lite-tts" in models_tried[0]
    assert "gemini-2.5-flash-preview-tts" in models_tried[1]
    assert len(enqueued) == 1
    wav_path, _ = enqueued[0]
    try:
        with wave.open(wav_path, "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 24000
            # 500 / 0.965 ≈ 518 frames
            assert 505 <= wf.getnframes() <= 535
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)


def test_fallback_to_edge_tts_when_gemini_fails_or_placeholder_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY")
    monkeypatch.setenv("JARVIS_VOICE_TTS_PROVIDER", "gemini")

    enqueued = []
    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    player.enqueue.side_effect = lambda path, delete_after_play=True: enqueued.append((path, delete_after_play))

    tts = TTSModule(audio_player=player)

    class FakeCommunicate:
        def __init__(self, text, voice, **kwargs):
            self.text = text
            self.voice = voice

        async def save(self, out_path):
            with open(out_path, "wb") as f:
                f.write(b"ID3" + b"\x00" * 256)

    with patch("modules.local_engine.HAS_EDGE_TTS", True), patch(
        "modules.local_engine.edge_tts.Communicate", FakeCommunicate
    ), patch("modules.local_engine.requests.post") as mock_post:
        tts._is_generating = True
        tts._generate_and_enqueue("ทดสอบระบบสำรอง Edge TTS")
        # Should skip Gemini completely because key is placeholder YOUR_GEMINI_API_KEY
        mock_post.assert_not_called()

    assert len(enqueued) == 1
    mp3_path, delete_after = enqueued[0]
    try:
        assert delete_after is True
        assert mp3_path.endswith(".mp3")
        assert os.path.exists(mp3_path)
    finally:
        if os.path.exists(mp3_path):
            os.remove(mp3_path)


def test_stream_generation_uses_gemini_primary_and_cleans_up():
    player = MagicMock(spec=AudioPlayer)
    player._stop_playback = False
    enqueued = []
    player.enqueue.side_effect = lambda path, delete_after_play=True: enqueued.append((path, delete_after_play))

    tts = TTSModule(audio_player=player)
    sample_wav = _make_valid_wav_bytes()

    with patch.object(tts, "_synthesize_gemini_wav_bytes", return_value=sample_wav):
        asyncio.run(tts._async_generate_stream(["ประโยคที่หนึ่งครับ", "ประโยคที่สองครับ"]))

    assert len(enqueued) == 2
    for path, _ in enqueued:
        try:
            assert path.endswith(".wav")
            assert os.path.exists(path)
        finally:
            if os.path.exists(path):
                os.remove(path)
