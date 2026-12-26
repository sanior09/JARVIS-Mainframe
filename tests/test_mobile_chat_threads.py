"""
Unit tests for Gemini-style persistent mobile chat threads & full in-chat memory.
"""

from pathlib import Path

from modules.jarvis_mobile_api import (
    _append_chat_message,
    _build_thread_context_prompt,
    _ensure_chat_thread,
    _get_thread_messages,
    _polish_conversational_reply,
)


def test_mobile_chat_threads_persistence_and_memory_context(tmp_path: Path):
    db_file = str(tmp_path / "test_threads.db")
    tid = _ensure_chat_thread("chat_test_1", initial_title="แชทใหม่", db_path=db_file)
    assert tid == "chat_test_1"

    _append_chat_message(tid, "user", "จำไว้นะ โปรเจกต์นี้ชื่อ Mark 99", db_path=db_file)
    _append_chat_message(tid, "assistant", "รับทราบครับท่าน ผมจำชื่อโปรเจกต์ Mark 99 แล้วครับ", db_path=db_file)
    _append_chat_message(tid, "user", "และใช้แบต 12V นะ", db_path=db_file)
    _append_chat_message(tid, "assistant", "บันทึกสเปกแบตเตอรี่ 12V เรียบร้อยครับ", db_path=db_file)

    msgs = _get_thread_messages(tid, db_path=db_file)
    assert len(msgs) == 4
    assert msgs[0]["sender"] == "user"
    assert msgs[1]["sender"] == "jarvis"

    prompt_with_mem = _build_thread_context_prompt(tid, "โปรเจกต์นี้ชื่ออะไรและใช้ไฟกี่โวลต์", db_path=db_file)
    assert "Mark 99" in prompt_with_mem
    assert "12V" in prompt_with_mem
    assert "โปรเจกต์นี้ชื่ออะไรและใช้ไฟกี่โวลต์" in prompt_with_mem


def test_polish_conversational_reply_removes_fluff_and_keeps_images():
    raw = (
        "**เสร็จแล้วครับท่าน** เรียบเนียนเลย\n"
        "<img src='/temp_images/gen_img_123.jpg'>\n"
        "หากต้องการแก้ไขหรือเพิ่มรายละเอียดเพิ่มเติม แจ้งได้เลยครับเจ้านาย"
    )
    cleaned_chat = _polish_conversational_reply(raw, for_voice=False)
    assert "<img src='/temp_images/gen_img_123.jpg'>" in cleaned_chat
    assert "แจ้งได้เลย" not in cleaned_chat

    cleaned_voice = _polish_conversational_reply(
        "**มีอีเมลค้าง 3 ฉบับครับท่าน**\n- งานสปอนเซอร์\nหากมีคำถามเพิ่มเติมแจ้งได้เลยครับ",
        for_voice=True,
    )
    assert "**" not in cleaned_voice
    assert "มีอีเมลค้าง 3 ฉบับครับท่าน" in cleaned_voice
    assert "หากมีคำถามเพิ่มเติม" not in cleaned_voice
