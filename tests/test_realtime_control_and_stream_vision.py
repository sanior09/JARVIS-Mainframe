"""
Unit tests for Real-Time Computer Control Safety & Continuous Stream Vision:
1. Voice barge-in & InterruptibleActionGuard mid-flight abort + goal redirection
2. MouseTakeoverGuard detecting human mouse move vs AI move + ESC key
3. DangerousActionGate blocking permanent delete / external messaging / destructive OS
4. ContinuousStreamObserver temporal ring buffer, motion detection, filmstrip & multi-frame prompt
5. Flask /api/v2/computer/status and /api/v2/computer/interrupt endpoints
"""

import io
import threading
import time
from flask import Flask
from PIL import Image

from jarvis_core.perception.realtime_control import (
    DangerousActionGate,
    InterruptibleActionGuard,
    MouseTakeoverGuard,
)
from jarvis_core.perception.vision_pipeline import ContinuousStreamObserver
from jarvis_core.perception.voice_pipeline import VoicePipelineController
from jarvis_core.web_v2_blueprint import register_subsystems_v2_routes


def test_barge_in_interrupts_and_redirects_action_guard():
    guard = InterruptibleActionGuard(subscribe_bus=True)
    vc = VoicePipelineController()

    guard.begin_session("เปิด Notepad แล้วพิมพ์ข้อความ")
    assert not guard.should_abort()

    # Trigger barge-in with redirect from another thread
    def _fire_barge_in():
        time.sleep(0.05)
        vc.trigger_barge_in(redirect_goal="เปิด Calculator แทน", reason="voice_redirect")

    t = threading.Thread(target=_fire_barge_in, daemon=True)
    t.start()

    interrupted = guard.interruptible_sleep(1.5, poll_interval=0.02)
    t.join(timeout=1.0)

    assert interrupted is True
    assert guard.should_abort() is True
    assert guard.abort_reason == "voice_redirect"
    assert guard.redirect_goal == "เปิด Calculator แทน"
    guard.end_session()


def test_mouse_takeover_guard_ignores_ai_moves_and_catches_human_move():
    pos = [500, 500]
    esc = [False]

    guard = MouseTakeoverGuard(
        jitter_threshold_px=15,
        cursor_provider=lambda: (pos[0], pos[1]),
        esc_provider=lambda: esc[0],
    )
    guard.arm()
    assert guard.check_takeover() is False

    # AI-initiated move must NOT trigger human takeover
    guard.begin_ai_move()
    pos[0], pos[1] = 900, 600
    assert guard.check_takeover() is False
    guard.end_ai_move((900, 600))
    assert guard.check_takeover() is False

    # Minor 5px jitter must NOT trigger takeover
    pos[0] = 905
    assert guard.check_takeover() is False

    # Human moves mouse 80px outside AI move -> instant takeover!
    pos[0] = 985
    assert guard.check_takeover() is True
    assert "human_mouse_moved_" in guard.takeover_reason

    # ESC key also triggers takeover
    guard.arm()
    assert guard.check_takeover() is False
    esc[0] = True
    assert guard.check_takeover() is True
    assert guard.takeover_reason == "human_esc_key"


def test_dangerous_action_gate_blocks_until_confirmed():
    # Safe task passes
    assert DangerousActionGate.assess("เปิด Chrome แล้วค้นหาราคาทอง").requires_confirmation is False

    # Permanent delete blocked unless confirmed
    res_del = DangerousActionGate.assess("ลบไฟล์ถาวรในโฟลเดอร์ Downloads")
    assert res_del.requires_confirmation is True
    assert res_del.risk_category == "permanent_delete"
    assert DangerousActionGate.assess("ลบไฟล์ถาวรในโฟลเดอร์ Downloads", confirmed=True).requires_confirmation is False

    # External messaging blocked unless confirmed
    res_msg = DangerousActionGate.assess("ส่งข้อความ LINE หาเพื่อน")
    assert res_msg.requires_confirmation is True
    assert res_msg.risk_category == "external_message"
    assert DangerousActionGate.assess("ยืนยัน ส่งข้อความ LINE หาเพื่อน").requires_confirmation is False

    # Destructive OS command blocked unless confirmed
    res_sys = DangerousActionGate.assess("รัน shutdown /s /t 0")
    assert res_sys.requires_confirmation is True
    assert res_sys.risk_category == "destructive_system"


def _make_solid_jpeg(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (160, 90), color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def test_continuous_stream_observer_captures_motion_and_builds_filmstrip():
    observer = ContinuousStreamObserver(max_buffer_frames=4, motion_threshold=0.02)

    f1 = _make_solid_jpeg((10, 20, 30))
    f2 = _make_solid_jpeg((10, 20, 30))  # static duplicate
    f3 = _make_solid_jpeg((220, 40, 40))  # clear visual change
    f4 = _make_solid_jpeg((40, 220, 120))  # another visual change

    kept1, _ = observer.push_frame(f1, timestamp=100.0, force_keep_static=True)
    kept2, score2 = observer.push_frame(f2, timestamp=100.5)
    kept3, score3 = observer.push_frame(f3, timestamp=101.0)
    kept4, score4 = observer.push_frame(f4, timestamp=101.5)

    assert kept1 is True
    assert kept2 is False and score2 == 0.0
    assert kept3 is True and score3 >= 0.02
    assert kept4 is True and score4 >= 0.02

    window = observer.get_temporal_window(max_frames=4)
    assert len(window) == 3

    prompt = observer.build_multiframe_prompt("ดูวิดีโอบนจอว่าเกิดอะไรขึ้น", window)
    assert "CONTINUOUS SCREEN/VIDEO STREAM (3 chronological frames" in prompt
    assert "t+0.00s" in prompt and "t+1.50s" in prompt

    strip = observer.build_filmstrip_image(window)
    assert strip is not None
    assert strip.size == (160 * 3, 90)


def test_web_v2_computer_control_routes():
    app = Flask(__name__)
    register_subsystems_v2_routes(app)
    client = app.test_client()

    r1 = client.get("/api/v2/computer/status")
    assert r1.status_code == 200
    assert r1.get_json()["ok"] is True

    r2 = client.post("/api/v2/computer/interrupt", json={"reason": "test_stop", "redirect_goal": "เปิด Notepad"})
    assert r2.status_code == 200
    assert r2.get_json()["ok"] is True


def test_analyze_screen_stream_defaults_to_single_filmstrip():
    from types import SimpleNamespace
    from modules.jarvis_computer_agent import AgenticComputerController

    ctrl = AgenticComputerController.__new__(AgenticComputerController)
    ctrl.action_guard = None
    ctrl.stream_observer = ContinuousStreamObserver(max_buffer_frames=4, motion_threshold=0.02)

    frames = [
        SimpleNamespace(frame_bytes=_make_solid_jpeg((10, 20, 30)), timestamp=100.0, motion_score=1.0),
        SimpleNamespace(frame_bytes=_make_solid_jpeg((200, 40, 40)), timestamp=100.8, motion_score=0.9),
    ]
    ctrl.stream_observer.capture_live_window = lambda duration_sec=2.0, stop_check=None: frames

    captured_payload = []

    class _FakeModel:
        def generate_content(self, payload):
            captured_payload.append(payload)
            return SimpleNamespace(text="วิเคราะห์ Filmstrip สำเร็จ")

    ctrl.model = _FakeModel()
    out = ctrl.analyze_screen_stream(question="ดูคลิปบนจอ", duration_sec=1.0)
    assert out == "วิเคราะห์ Filmstrip สำเร็จ"
    assert len(captured_payload) == 1
    # [prompt, single_filmstrip_image] -> 2 items total instead of 1 prompt + N images
    assert len(captured_payload[0]) == 2
    assert captured_payload[0][1].size == (160 * 2, 90)
