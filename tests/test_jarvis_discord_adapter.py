"""
Unit tests for modules/jarvis_discord_adapter.py
Follows pytest-mock-master: zero real network calls, zero sleeping loops, clean teardown.
"""

from unittest.mock import MagicMock, patch

import pytest

from modules.jarvis_discord_adapter import (
    JarvisDiscordAdapter,
    format_reply_for_discord,
    split_discord_message,
)


@pytest.fixture(autouse=True)
def _isolate_discord_env(monkeypatch):
    monkeypatch.delenv("DISCORD_OWNER_USER_ID", raising=False)
    monkeypatch.delenv("DISCORD_ALLOWED_CHANNELS", raising=False)


def test_format_reply_preserves_markdown_and_strips_internal_tags():
    raw = (
        "[WINDOW:HUD][SYSTEM_NOTE] สวัสดีครับ**เจ้านาย**<br>"
        "โค้ดคือ `print(1)`<img src='/static/a.png'> [END_WINDOW]"
    )
    cleaned = format_reply_for_discord(raw)
    assert "**เจ้านาย**" in cleaned
    assert "`print(1)`" in cleaned
    assert "\n" in cleaned
    assert "[WINDOW:HUD]" not in cleaned
    assert "[END_WINDOW]" not in cleaned
    assert "<img" not in cleaned


def test_format_reply_preserves_multiline_lists_and_headings():
    raw = (
        "รับทราบครับ ### 1. ตรวจสอบสถานี S340\n"
        "- **ตรวจวัดอุณหภูมิ**: ปกติ ≈48°C\n"
        "- **Full Diagnostic**: ตรวจเช็ก RAM\n\n"
        "### 2. งานประกอบ\n"
        "1. ตัดแผ่นอะคริลิค\n"
        "2. วัดค่าตัวต้านทาน"
    )
    cleaned = format_reply_for_discord(raw)
    lines = cleaned.splitlines()
    assert lines[0] == "รับทราบครับ"
    assert "### 1. ตรวจสอบสถานี S340" in lines
    assert "- **ตรวจวัดอุณหภูมิ**: ปกติ ≈48°C" in lines
    assert "- **Full Diagnostic**: ตรวจเช็ก RAM" in lines
    assert "### 2. งานประกอบ" in lines
    assert "1. ตัดแผ่นอะคริลิค" in lines
    assert "2. วัดค่าตัวต้านทาน" in lines


def test_router_cadence_and_screen_context_guards():
    from jarvis_core.ai_router import sanitize_thai_cadence
    from modules.jarvis_screen_context import enrich_messages_with_screen_context

    sample = (
        "รับทราบครับ\n"
        "### 1. ตรวจสอบระบบ\n"
        "- **CPU**: ปกติ\n"
        "  - **RAM**: 78%\n\n"
        "### 2. ขั้นตอนถัดไป\n"
        "- ดำเนินการต่อ"
    )
    cleaned = sanitize_thai_cadence(sample)
    assert "\n### 1. ตรวจสอบระบบ\n- **CPU**: ปกติ" in cleaned
    assert "\n\n### 2. ขั้นตอนถัดไป\n- ดำเนินการต่อ" in cleaned

    internal_msgs = [
        {
            "role": "user",
            "content": "ข้อมูลบริบทและระบบปัจจุบัน:\nหน้าจอที่เปิดอยู่\n\nโจทย์ที่ต้องวางแผน: มีอะไรแนะนำผมมั้ยทำไรดี",
        }
    ]
    enrich_messages_with_screen_context(internal_msgs)
    assert isinstance(internal_msgs[-1]["content"], str)


def test_split_discord_message_respects_limit():
    long_text = ("บรรทัดทดสอบระบบ J.A.R.V.I.S.\n" * 120).strip()
    chunks = split_discord_message(long_text, max_len=500)
    assert len(chunks) >= 3
    assert all(len(c) <= 500 for c in chunks)


def test_should_respond_routing_rules():
    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter._bot_user_id = "999999"
    adapter._allowed_channels = {"chan_allowed"}

    # Ignore bot messages
    ok, _ = adapter.should_respond_to_message({"author": {"id": "1", "bot": True}, "content": "!jarvis hi"})
    assert not ok

    # Respond in DM
    ok, text = adapter.should_respond_to_message({"author": {"id": "123", "bot": False}, "guild_id": None, "channel_id": "dm1", "content": "สวัสดี"})
    assert ok and text == "สวัสดี"

    # Respond on @mention and strip mention
    ok, text = adapter.should_respond_to_message({"author": {"id": "123", "bot": False}, "guild_id": "g1", "channel_id": "c1", "content": "<@999999> เช็กสถานะ"})
    assert ok and text == "เช็กสถานะ"

    # Respond on !jarvis prefix
    ok, text = adapter.should_respond_to_message({"author": {"id": "123", "bot": False}, "guild_id": "g1", "channel_id": "c1", "content": "!jarvis รายงานระบบ"})
    assert ok and text == "รายงานระบบ"

    # Ignore unmentioned chatter in non-allowed channel
    ok, _ = adapter.should_respond_to_message({"author": {"id": "123", "bot": False}, "guild_id": "g1", "channel_id": "c_other", "content": "คุยเล่นทั่วไป"})
    assert not ok

    # Respond in explicitly allowed channel
    ok, text = adapter.should_respond_to_message({"author": {"id": "123", "bot": False}, "guild_id": "g1", "channel_id": "chan_allowed", "content": "เปิดไฟ"})
    assert ok and text == "เปิดไฟ"

    # Thai wake prefixes (with space, without space, and standalone)
    for raw, expected in [
        ("จราวิส ช่วยคิดหน่อย", "ช่วยคิดหน่อย"),
        ("จราวิสช่วยคิดหน่อย", "ช่วยคิดหน่อย"),
        ("จาร์วิส วันนี้กินไรดี", "วันนี้กินไรดี"),
        ("จาวิส, เช็กสถานะ", "เช็กสถานะ"),
        ("จราวิส", "สวัสดีครับ มีอะไรให้ช่วยไหม"),
    ]:
        ok, text = adapter.should_respond_to_message({
            "author": {"id": "123", "bot": False},
            "guild_id": "g1",
            "channel_id": "c_other",
            "content": raw,
        })
        assert ok and text == expected, f"Failed for {raw!r}: got ({ok}, {text!r})"


def test_lifecycle_and_execute_intent_mocked(monkeypatch):
    monkeypatch.delenv("DISCORD_OWNER_USER_ID", raising=False)
    monkeypatch.delenv("DISCORD_ALLOWED_CHANNELS", raising=False)
    fake_resp = MagicMock()
    fake_resp.status_code = 200
    fake_resp.content = b'{"id": "1573284364500865075", "username": "J.A.R.V.I.S."}'
    fake_resp.json.return_value = {"id": "1573284364500865075", "username": "J.A.R.V.I.S."}

    chat_mock = MagicMock(return_value="รับทราบครับเจ้านาย")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token-for-test")

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_resp) as mock_req:
        assert adapter.initialize(config={"start_gateway": False, "notify_channel_id": "ch_1"}) is True
        telemetry = adapter.get_telemetry()
        assert telemetry["active"] is True
        assert telemetry["bot_username"] == "J.A.R.V.I.S."

        res = adapter.execute_intent("notify", {"title": "Test", "message": "System online", "level": "success"})
        assert res["status"] == "success"

        adapter._process_incoming_message({
            "id": "m_1",
            "channel_id": "ch_1",
            "guild_id": None,
            "author": {"id": "u_1", "username": "Nachapol", "bot": False},
            "content": "สถานะระบบ",
        })
        chat_mock.assert_called_once()
        assert adapter.get_telemetry()["metrics"]["messages_replied"] == 1
        assert mock_req.call_count >= 3

    adapter.shutdown(timeout=1.0)
    assert adapter.get_telemetry()["active"] is False


def test_auto_role_on_member_join():
    fake_resp = MagicMock()
    fake_resp.status_code = 204
    fake_resp.content = b""

    adapter = JarvisDiscordAdapter(token="fake-token-for-test")
    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_resp) as mock_req:
        assert adapter.initialize(
            config={
                "start_gateway": False,
                "skip_verify": True,
                "auto_role_id": "role_friend_123",
                "welcome_channel_id": "chan_welcome_456",
            }
        ) is True

        # Bots must be ignored
        adapter._process_member_join({"guild_id": "g1", "user": {"id": "b1", "username": "OtherBot", "bot": True}})
        assert mock_req.call_count == 0

        # Human join assigns role + sends welcome embed
        adapter._process_member_join({"guild_id": "g1", "user": {"id": "u_new", "username": "NewFriend", "bot": False}})
        assert adapter.get_telemetry()["metrics"]["auto_roles_assigned"] == 1
        assert mock_req.call_count == 2
        put_call = mock_req.call_args_list[0].kwargs
        assert put_call["method"] == "PUT"
        assert "/guilds/g1/members/u_new/roles/role_friend_123" in put_call["url"]

    adapter.shutdown(timeout=1.0)


def test_clear_command_preserves_welcome_embed_and_bypasses_llm():
    import time as _time
    chat_mock = MagicMock(return_value="should not be called")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token-for-test")
    adapter._clear_toast_delay = 0.0

    # Generate fresh Discord snowflake IDs (< 14 days old) so bulk-delete path is deterministically tested
    now_ms = int(_time.time() * 1000)
    sf_1 = str(((now_ms - 10_000) - 1420070400000) << 22 | 1)
    sf_2 = str(((now_ms - 20_000) - 1420070400000) << 22 | 2)
    sf_welcome = str(((now_ms - 60_000) - 1420070400000) << 22 | 3)

    # Mock GET messages, POST bulk-delete, POST toast
    fake_messages = [
        {"id": sf_1, "author": {"id": "b1", "bot": True}, "content": "hi", "embeds": [], "pinned": False},
        {"id": sf_2, "author": {"id": "u1", "bot": False}, "content": "!clear", "embeds": [], "pinned": False},
        {"id": sf_welcome, "author": {"id": "b1", "bot": True}, "content": "", "embeds": [{"title": "WELCOME"}], "pinned": False},
    ]

    def fake_request(method, url, headers=None, json=None, timeout=15.0):
        resp = MagicMock()
        if method == "GET" and "/messages" in url:
            resp.status_code = 200
            resp.content = b"[...]"
            resp.json.return_value = fake_messages
        elif method == "POST" and "/bulk-delete" in url:
            resp.status_code = 204
            resp.content = b""
        else:
            resp.status_code = 200
            resp.content = b'{"id": "toast_1"}'
            resp.json.return_value = {"id": "toast_1"}
        return resp

    with patch("modules.jarvis_discord_adapter.requests.request", side_effect=fake_request) as mock_req:
        assert adapter.initialize(config={"start_gateway": False, "skip_verify": True}) is True
        adapter._process_incoming_message({
            "id": sf_2,
            "channel_id": "ch_cmd",
            "guild_id": "g1",
            "author": {"id": "u1", "username": "neon63445654", "bot": False},
            "content": "!clear",
        })
        chat_mock.assert_not_called()
        bulk_calls = [c for c in mock_req.call_args_list if "/bulk-delete" in c.kwargs["url"]]
        assert len(bulk_calls) == 1
        deleted_ids = bulk_calls[0].kwargs["json"]["messages"]
        assert sf_welcome not in deleted_ids  # Welcome Embed preserved!
        assert set(deleted_ids) == {sf_1, sf_2}

    adapter.shutdown(timeout=1.0)


def test_http_429_rate_limit_retries_cleanly():
    rate_resp = MagicMock()
    rate_resp.status_code = 429
    rate_resp.content = b'{"retry_after": 0.01}'
    rate_resp.json.return_value = {"retry_after": 0.01}
    rate_resp.headers = {}

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.content = b'{"id": "msg_ok"}'
    ok_resp.json.return_value = {"id": "msg_ok"}

    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter.initialize(config={"start_gateway": False, "skip_verify": True})
    with patch("modules.jarvis_discord_adapter.requests.request", side_effect=[rate_resp, ok_resp]) as mock_req:
        res = adapter._rest_request("POST", "/channels/c1/messages", payload={"content": "hi"})
        assert res == {"id": "msg_ok"}
        assert mock_req.call_count == 2
        assert adapter.get_telemetry()["metrics"]["rate_limits"] == 1
    adapter.shutdown(timeout=1.0)


def test_multimodal_attachments_image_audio_and_code():
    chat_mock = MagicMock(return_value="วิเคราะห์ครบแล้วครับเจ้านาย")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token")
    adapter.initialize(config={"start_gateway": False, "skip_verify": True})

    def fake_get(url, timeout=15.0):
        resp = MagicMock()
        resp.status_code = 200
        if "photo.png" in url:
            resp.content = b"\x89PNG\r\n\x1a\nFAKEPNG"
        elif "voice.ogg" in url:
            resp.content = b"OggSFAKEAUDIO"
        else:
            resp.content = b"def hello():\n    return 42\n"
        return resp

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b'{"id": "reply_1"}'
    fake_rest.json.return_value = {"id": "reply_1"}

    with patch("modules.jarvis_discord_adapter.requests.get", side_effect=fake_get), \
         patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest), \
         patch("modules.jarvis_stt_local.transcribe_audio", return_value="ช่วยเช็กโค้ดนี้ให้หน่อย"):
        adapter._process_incoming_message({
            "id": "m_mm_1",
            "channel_id": "dm_1",
            "guild_id": None,
            "author": {"id": "u1", "username": "Owner", "bot": False},
            "content": "",  # attachment-only message in DM!
            "attachments": [
                {"url": "https://cdn.example/photo.png", "filename": "photo.png", "content_type": "image/png", "size": 50},
                {"url": "https://cdn.example/voice.ogg", "filename": "voice.ogg", "content_type": "audio/ogg", "size": 50},
                {"url": "https://cdn.example/app.py", "filename": "app.py", "content_type": "text/plain", "size": 50},
            ],
        })

    chat_mock.assert_called_once()
    sent_text, sent_meta = chat_mock.call_args.args
    assert sent_meta["image_b64"] is not None
    assert "ช่วยเช็กโค้ดนี้ให้หน่อย" in sent_text
    assert "def hello():" in sent_text
    assert adapter.get_telemetry()["metrics"]["attachments_processed"] == 3
    assert len(adapter.get_channel_history("dm_1")) == 1
    adapter.shutdown(timeout=1.0)


def test_screenshot_command_blocked_in_public_allowed_in_private():
    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "automation_config": {"channels": {"command_center": "ch_private"}},
        }
    )

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b'{"id": "m1"}'
    fake_rest.json.return_value = {"id": "m1"}

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req, \
         patch("modules.jarvis_screen_context.get_screen_context_image_b64", return_value="RkFLRV9KUEVH"), \
         patch("modules.jarvis_screen_context.get_active_window_title", return_value="VS Code"):
        # Public channel must be refused without uploading file
        ok_pub, note_pub = adapter._capture_and_send_screenshot("ch_public", guild_id="g1")
        assert ok_pub is False
        assert "ห้องสาธารณะ" in note_pub

        # Private channel succeeds and sends multipart file
        ok_priv, _ = adapter._capture_and_send_screenshot("ch_private", guild_id="g1")
        assert ok_priv is True
        upload_calls = [c for c in mock_req.call_args_list if "files" in c.kwargs]
        assert len(upload_calls) == 1

    adapter.shutdown(timeout=1.0)


def test_ideas_grill_creates_thread_and_wraps_critic_prompt():
    chat_mock = MagicMock(return_value="วิเคราะห์ไอเดียเรียบร้อยครับท่าน")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "automation_config": {"channels": {"ideas_grill": "ch_ideas"}},
        }
    )

    def fake_request(method, url, headers=None, json=None, timeout=15.0):
        resp = MagicMock()
        resp.status_code = 200
        if "/threads" in url:
            resp.content = b'{"id": "thread_999", "name": "idea"}'
            resp.json.return_value = {"id": "thread_999", "name": "idea"}
        else:
            resp.content = b'{"id": "msg_1"}'
            resp.json.return_value = {"id": "msg_1"}
        return resp

    with patch("modules.jarvis_discord_adapter.requests.request", side_effect=fake_request) as mock_req:
        adapter._process_incoming_message({
            "id": "m_idea_1",
            "channel_id": "ch_ideas",
            "guild_id": "g1",
            "author": {"id": "u1", "username": "Owner", "bot": False},
            "content": "สร้างโดรนพลังงานแสงอาทิตย์บิน 24 ชั่วโมง",
        })

    chat_mock.assert_called_once()
    prompt_arg = chat_mock.call_args.args[0]
    assert "[IDEAS_GRILL_MODE]" in prompt_arg
    # Reply should be posted into the newly created thread_999
    posted_urls = [c.kwargs["url"] for c in mock_req.call_args_list if c.kwargs["method"] == "POST"]
    assert any("/channels/thread_999/messages" in u for u in posted_urls)
    adapter.shutdown(timeout=1.0)


def test_sandbox_lab_executes_python_and_bypasses_llm():
    chat_mock = MagicMock(return_value="should not be called")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "automation_config": {"channels": {"sandbox_lab": "ch_sandbox"}},
        }
    )

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b'{"id": "m_out"}'
    fake_rest.json.return_value = {"id": "m_out"}

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req:
        adapter._process_incoming_message({
            "id": "m_sb_1",
            "channel_id": "ch_sandbox",
            "guild_id": "g1",
            "author": {"id": "u1", "username": "Owner", "bot": False},
            "content": "```python\nprint(6 * 7)\n```",
        })

    chat_mock.assert_not_called()
    post_payload = mock_req.call_args.kwargs["json"]
    embed = post_payload["embeds"][0]
    assert "Success" in embed["title"]
    assert "42" in embed["fields"][0]["value"]
    adapter.shutdown(timeout=1.0)


def test_interactions_slash_commands_buttons_and_security_approval():
    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "owner_ids": "owner_1",
            "automation_config": {"channels": {"command_center": "ch_cmd"}},
        }
    )

    fake_rest = MagicMock()
    fake_rest.status_code = 204
    fake_rest.content = b""

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req, \
         patch("modules.security_approval_gate.resolve_approval") as mock_resolve:
        # 1. Non-owner rejected ephemerally
        adapter._process_interaction({
            "id": "int_1",
            "token": "tok_1",
            "type": 2,
            "channel_id": "ch_cmd",
            "guild_id": "g1",
            "member": {"user": {"id": "stranger_9"}},
            "data": {"name": "status"},
        })
        last_payload = mock_req.call_args.kwargs["json"]
        assert last_payload["data"]["flags"] == 64

        # 2. Owner /status returns Telemetry Embed + Buttons
        adapter._process_interaction({
            "id": "int_2",
            "token": "tok_2",
            "type": 2,
            "channel_id": "ch_cmd",
            "guild_id": "g1",
            "member": {"user": {"id": "owner_1"}},
            "data": {"name": "status"},
        })
        status_payload = mock_req.call_args.kwargs["json"]
        assert status_payload["type"] == 4
        assert "embeds" in status_payload["data"]
        assert "components" in status_payload["data"]

        # 3. Owner clicks refresh button -> UPDATE_MESSAGE (type=7)
        adapter._process_interaction({
            "id": "int_3",
            "token": "tok_3",
            "type": 3,
            "channel_id": "ch_cmd",
            "guild_id": "g1",
            "member": {"user": {"id": "owner_1"}},
            "data": {"custom_id": "jarvis:refresh_status"},
        })
        assert mock_req.call_args.kwargs["json"]["type"] == 7

        # 4. Owner clicks Security Approval Gate [Allow] button
        adapter._process_interaction({
            "id": "int_4",
            "token": "tok_4",
            "type": 3,
            "channel_id": "ch_cmd",
            "guild_id": "g1",
            "member": {"user": {"id": "owner_1"}},
            "data": {"custom_id": "jarvis:approve:req_abc123"},
        })
        mock_resolve.assert_called_once_with(allowed=True, request_id="req_abc123")
        approve_payload = mock_req.call_args.kwargs["json"]
        assert approve_payload["type"] == 7
        assert approve_payload["data"]["components"] == []

    adapter.shutdown(timeout=1.0)


def test_private_only_bot_mode_splits_cleanly_from_cloud_friday_bot():
    chat_mock = MagicMock(return_value="owner reply")
    adapter = JarvisDiscordAdapter(chat_handler=chat_mock, token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "owner_ids": "owner_1",
            "bot_mode": "private_only",
            "auto_role_id": "r_friend",
            "welcome_channel_id": "ch_welcome",
            "automation_config": {
                "channels": {
                    "command_center": "ch_priv",
                    "hangout_general": "ch_pub",
                }
            },
        }
    )
    adapter._bot_user_id = "bot_jarvis"
    adapter._application_id = "bot_jarvis"

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b"[]"
    fake_rest.json.return_value = []

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req:
        # 1. Syncs ONLY the 6 Founder commands (no party/pick/poll/sort/trivia/leaderboard)
        assert adapter.sync_guild_slash_commands("g1") is True
        synced_names = {c["name"] for c in mock_req.call_args.kwargs["json"]}
        assert synced_names == {"status", "brief", "clear", "devlog", "sandbox", "pc", "announce"}

        mock_req.reset_mock()
        # 2. Ignores member join so F.R.I.D.A.Y. handles it once without duplicate welcome
        adapter._process_member_join({"guild_id": "g1", "user": {"id": "u_new", "username": "New", "bot": False}})
        assert mock_req.call_count == 0

        # 3. Ignores friend mention in public hangout
        ok, _ = adapter.should_respond_to_message({
            "author": {"id": "friend_1", "bot": False},
            "guild_id": "g1",
            "channel_id": "ch_pub",
            "content": "<@bot_jarvis> สวัสดี",
        })
        assert ok is False

    adapter.shutdown(timeout=1.0)


def test_jarvis_core_mode_keeps_friend_chat_but_delegates_events_to_friday():
    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "owner_ids": "owner_1",
            "bot_mode": "jarvis_core",
            "auto_role_id": "r_friend",
            "welcome_channel_id": "ch_welcome",
            "automation_config": {
                "channels": {
                    "command_center": "ch_priv",
                    "hangout_general": "ch_pub",
                }
            },
        }
    )
    adapter._bot_user_id = "bot_jarvis"
    adapter._application_id = "bot_jarvis"

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b"[]"
    fake_rest.json.return_value = []

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req:
        # 1. Syncs ONLY J.A.R.V.I.S. system commands (no event commands)
        assert adapter.sync_guild_slash_commands("g1") is True
        synced_names = {c["name"] for c in mock_req.call_args.kwargs["json"]}
        assert synced_names == {"status", "brief", "clear", "devlog", "sandbox", "pc", "announce"}

        # 2. Skips member join (F.R.I.D.A.Y. handles welcome/auto-role 24/7)
        mock_req.reset_mock()
        adapter._process_member_join({"guild_id": "g1", "user": {"id": "u_new", "username": "New", "bot": False}})
        assert mock_req.call_count == 0

        # 3. Still accepts friend Safe-Chat when calling จราวิส in hangout!
        ok, text = adapter.should_respond_to_message({
            "author": {"id": "friend_1", "bot": False},
            "guild_id": "g1",
            "channel_id": "ch_pub",
            "content": "จราวิส ช่วยแนะนำหนังหน่อย",
        })
        assert ok is True and text == "ช่วยแนะนำหนังหน่อย"

    adapter.shutdown(timeout=1.0)
