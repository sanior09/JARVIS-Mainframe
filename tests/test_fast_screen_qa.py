"""Unit tests for Fast-Path Screen Q&A."""

from types import SimpleNamespace
from PIL import Image

from jarvis_core.perception.fast_screen_qa import (
    is_fast_screen_qa_query,
    run_fast_screen_qa,
)


def test_is_fast_screen_qa_query():
    assert is_fast_screen_qa_query("ดูหน้าจอแล้วเฉลยข้อนี้ให้หน่อย") is True
    assert is_fast_screen_qa_query("ช่วยดูจอหน่อย") is True
    assert is_fast_screen_qa_query("What's on my screen right now?") is True
    assert is_fast_screen_qa_query("เปิดเพลงให้หน่อย") is False
    assert is_fast_screen_qa_query("") is False


def test_run_fast_screen_qa_resizes_and_returns_structured_answer():
    seen = []

    class _FakeModel:
        def generate_content(self, payload):
            seen.append(payload)
            return SimpleNamespace(text="1. B\n2. E")

    huge_screen = Image.new("RGB", (1920, 1080), (20, 30, 40))
    res = run_fast_screen_qa(
        question="เฉลยข้อนี้",
        include_island=False,
        grab_fn=lambda: huge_screen,
        model=_FakeModel(),
        max_width=1024,
    )
    assert res["ok"] is True
    assert res["fast_path"] is True
    assert "1. B" in res["answer"]
    assert res["latency_ms"] >= 0
    # Image was resized down to <= 1024px wide for speed & lower tokens
    assert len(seen) == 1
    assert seen[0][1].size[0] == 1024
