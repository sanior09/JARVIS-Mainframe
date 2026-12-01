"""
Unit tests for C:\\JARVIS\\cloud_bot\\jarvis_cloud_bot.py (J.A.R.V.I.S. Cloud All-in-One 24/7).
Verifies Two-Tier Access Control (Founder full access vs Friend safe-chat & public events),
Auto-Role + Welcome, Sorting Hat, Trivia + Leaderboard persistence, Daily Prophet /announce,
AST-guarded Sandbox, and DISCORD_ENABLE_GATEWAY=false switch on local adapter.
"""

import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from modules.jarvis_discord_adapter import JarvisDiscordAdapter

CLOUD_JARVIS_PATH = Path(__file__).resolve().parent.parent / "cloud_bot" / "jarvis_cloud_bot.py"


@pytest.fixture(scope="module")
def cloud_jarvis():
    spec = importlib.util.spec_from_file_location("jarvis_cloud_bot_under_test", str(CLOUD_JARVIS_PATH))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_local_adapter_respects_discord_enable_gateway_false(monkeypatch):
    monkeypatch.setenv("DISCORD_ENABLE_GATEWAY", "false")
    adapter = JarvisDiscordAdapter(token="fake-token")
    assert adapter.initialize(config={"skip_verify": True}) is True
    assert adapter._gateway_thread is None
    assert adapter.is_active is True
    adapter.shutdown(timeout=1.0)


def test_jarvis_cloud_two_tier_founder_vs_friend(cloud_jarvis, tmp_path):
    llm_mock = MagicMock(side_effect=lambda msgs: "FOUNDER_OK" if "Founder" in msgs[0]["content"] and "ท่าน" in msgs[0]["content"] else "FRIEND_OK")
    state_file = tmp_path / "jarvis_cloud_state.json"
    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=llm_mock, data_path=state_file)
    assert bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "friend_cooldown_sec": 0, "data_path": state_file}) is True
    bot._bot_user_id = "bot_j"

    bot.sync_guild_metadata(
        "g1",
        channels=[
            {"id": "cat_s", "name": "🔒・STARK TOWER — MAINFRAME", "type": 4, "parent_id": None},
            {"id": "cat_l", "name": "🔒・RESTRICTED SECTION — L'S LAB", "type": 4, "parent_id": None},
            {"id": "cat_p", "name": "⚡・COMMON ROOM — HANGOUT", "type": 4, "parent_id": None},
            {"id": "c_arc", "name": "⚡│arc-command", "type": 0, "parent_id": "cat_s"},
            {"id": "c_sb", "name": "⚗️│room-of-sandbox", "type": 0, "parent_id": "cat_l"},
            {"id": "c_wel", "name": "🪄│ชานชาลา-ต้อนรับ", "type": 0, "parent_id": "cat_w"},
            {"id": "c_ann", "name": "🗞️│daily-prophet-ประกาศ", "type": 0, "parent_id": "cat_w"},
            {"id": "c_room", "name": "🛋️│ห้องนั่งเล่น-คุยทั่วไป", "type": 0, "parent_id": "cat_p"},
        ],
        roles=[
            {"id": "r_friend", "name": "🛡️ เพื่อนซี้"},
            {"id": "r_gryf", "name": "🦁 Gryffindor"},
            {"id": "r_rav", "name": "🦅 Ravenclaw"},
        ],
    )

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b'{"id":"m1"}'
    fake_rest.json.return_value = {"id": "m1"}

    with patch.object(cloud_jarvis.requests, "request", return_value=fake_rest) as mock_req:
        # 1. Founder chats in private arc-command -> Founder persona
        assert bot.handle_message({
            "id": "m1", "channel_id": "c_arc", "guild_id": "g1",
            "author": {"id": "founder_1", "username": "Founder", "bot": False},
            "content": "เช็กไอเดียหน่อย",
        }) is True
        assert bot._metrics["founder_replies"] == 1

        # 2. Founder runs Python code in room-of-sandbox -> executes safely without LLM
        llm_before = llm_mock.call_count
        assert bot.handle_message({
            "id": "m2", "channel_id": "c_sb", "guild_id": "g1",
            "author": {"id": "founder_1", "username": "Founder", "bot": False},
            "content": "```python\nprint(21 * 2)\n```",
        }) is True
        assert llm_mock.call_count == llm_before
        assert "42" in mock_req.call_args.kwargs["json"]["embeds"][0]["fields"][0]["value"]

        # 3. Friend blocked from private channel & DMs
        assert bot.handle_message({
            "id": "m3", "channel_id": "c_arc", "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Beam", "bot": False},
            "content": "จราวิส สวัสดี",
        }) is False
        assert bot.handle_message({
            "id": "m4", "channel_id": "dm_x", "guild_id": None,
            "author": {"id": "friend_1", "username": "Beam", "bot": False},
            "content": "จราวิส สวัสดี",
        }) is False

        # 4. Friend calls จราวิส in Common Room -> Friend Safe-Chat persona
        assert bot.handle_message({
            "id": "m5", "channel_id": "c_room", "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Beam", "bot": False},
            "content": "จราวิสช่วยแนะนำเกมหน่อย",
        }) is True
        assert bot._metrics["friend_replies"] == 1

        # 5. Friend rejected on Founder /announce; Founder succeeds
        bot.handle_interaction({
            "id": "ia1", "token": "ta1", "type": 2, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"name": "announce", "options": [{"name": "title", "value": "X"}, {"name": "message", "value": "Y"}]},
        })
        assert mock_req.call_args.kwargs["json"]["data"]["flags"] == 64

        mock_req.reset_mock()
        bot.handle_interaction({
            "id": "ia2", "token": "ta2", "type": 2, "channel_id": "c_arc", "guild_id": "g1",
            "member": {"user": {"id": "founder_1", "username": "Founder"}},
            "data": {"name": "announce", "options": [{"name": "title", "value": "ข่าวใหญ่"}, {"name": "message", "value": "อัปเดตแล้ว!"}, {"name": "ping_friends", "value": True}]},
        })
        assert any("/channels/c_ann/messages" in c.kwargs["url"] for c in mock_req.call_args_list)

        # 6. Friend Sorting Hat (one-time lock, ephemeral so dedicated channel never gets cluttered) + Trivia + Persistence
        bot.handle_interaction({
            "id": "is1", "token": "ts1", "type": 3, "channel_id": "c_wel", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": "jarvis:sort:ravenclaw"},
        })
        assert bot._user_houses["friend_1"] == "ravenclaw"
        assert mock_req.call_args.kwargs["json"]["data"]["flags"] == 64

        # Second click to switch house is blocked (ephemeral) and keeps ravenclaw
        bot.handle_interaction({
            "id": "is2", "token": "ts2", "type": 3, "channel_id": "c_wel", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": "jarvis:sort:gryffindor"},
        })
        assert bot._user_houses["friend_1"] == "ravenclaw"
        assert mock_req.call_args.kwargs["json"]["data"]["flags"] == 64

        bot.handle_interaction({
            "id": "it1", "token": "tt1", "type": 2, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"name": "trivia", "options": [{"name": "category", "value": "dn"}]},
        })
        tid = next(iter(bot._trivias.keys()))
        ans = bot._trivias[tid]["answer"]
        bot.handle_interaction({
            "id": "it2", "token": "tt2", "type": 3, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": f"jarvis:trivia:{tid}:{ans}"},
        })
        assert bot._scores["friend_1"]["points"] == 10

        # Click 'ข้อถัดไป' once -> disables old card & spawns new non-repeating question
        first_q = bot._trivias[tid]["q"]
        mock_req.reset_mock()
        bot.handle_interaction({
            "id": "it3", "token": "tt3", "type": 3, "channel_id": "c_room", "guild_id": "g1",
            "message": {"id": "msg_trivia_1"},
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": f"jarvis:trivia_next:dn:{tid}"},
        })
        assert bot._trivias[tid]["next_used"] is True
        assert any(c.kwargs.get("method") == "PATCH" and "/messages/msg_trivia_1" in c.kwargs.get("url", "") for c in mock_req.call_args_list)
        newest_tid = [k for k in bot._trivias.keys() if k != tid][-1]
        assert bot._trivias[newest_tid]["q"] != first_q

        # Clicking 'ข้อถัดไป' on the old card again is rejected (ephemeral) and does NOT spawn another trivia
        count_before = len(bot._trivias)
        bot.handle_interaction({
            "id": "it4", "token": "tt4", "type": 3, "channel_id": "c_room", "guild_id": "g1",
            "message": {"id": "msg_trivia_1"},
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": f"jarvis:trivia_next:dn:{tid}"},
        })
        assert len(bot._trivias) == count_before
        assert mock_req.call_args.kwargs["json"]["data"]["flags"] == 64

        # 7. Public Permanent Invite Copy button (ephemeral clean URL for easy mobile/desktop copy)
        bot.handle_interaction({
            "id": "ic1", "token": "tc1", "type": 3, "channel_id": "c_wel", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"custom_id": "jarvis:invite_copy"},
        })
        ic_payload = mock_req.call_args.kwargs["json"]["data"]
        assert ic_payload["flags"] == 64
        assert ic_payload["content"] == cloud_jarvis.DEFAULT_PERMANENT_INVITE_URL

    # 8. Reload persisted JSON state (houses, scores, chat history, user memories, full chat_logs archive)
    assert bot.handle_message({
        "id": "m_casual", "channel_id": "c_room", "guild_id": "g1",
        "author": {"id": "friend_1", "username": "Beam", "bot": False},
        "content": "คืนนี้มีใครไปกินชาบูแถวสยามไหม",
    }) is False  # did not trigger reply, but MUST still archive!
    exec_f = bot._make_tool_executor(channel_id="c_room", guild_id="g1", requester_id="friend_1", is_owner=False)
    assert "บันทึกความจำถาวรเรียบร้อย" in exec_f("remember_user_info", {"nickname": "จักรพรรดิแห่งดวงดาวสีน้ำเงิน"})
    assert "ชาบูแถวสยาม" in exec_f("search_chat_history", {"query": "ชาบู"})
    assert any(p.suffix == ".txt" for p in bot._chat_logs_dir.glob("*.txt"))

    bot2 = cloud_jarvis.JarvisCloudBot(token="fake-tok", data_path=state_file)
    bot2.configure({"token": "fake-tok", "data_path": state_file})
    assert bot2._user_houses["friend_1"] == "ravenclaw"
    assert bot2._scores["friend_1"]["points"] == 10
    assert bot2._user_memories["friend_1"]["nickname"] == "จักรพรรดิแห่งดวงดาวสีน้ำเงิน"
    assert len(bot2._friend_history.get("c_room", [])) >= 1
    ctx_f2 = bot2._build_server_context_note("g1", channel_id="c_room", requester_id="friend_1", is_owner=False)
    assert "จักรพรรดิแห่งดวงดาวสีน้ำเงิน" in ctx_f2
    bot.shutdown()
    bot2.shutdown()


def test_live_awareness_voice_houses_summary_and_privacy_isolation(cloud_jarvis, tmp_path):
    state_file = tmp_path / "live_state.json"
    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", data_path=state_file)
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": state_file})

    bot.sync_guild_metadata(
        "g1",
        channels=[
            {"id": "cat_s", "name": "🔒・STARK TOWER — MAINFRAME", "type": 4, "parent_id": None},
            {"id": "c_arc", "name": "⚡│arc-command", "type": 0, "parent_id": "cat_s"},
            {"id": "c_room", "name": "🛋️│ห้องนั่งเล่น-คุยทั่วไป", "type": 0, "parent_id": "cat_p"},
            {"id": "vc_1", "name": "🦾 Avengers Assemble (ตี้เกม)", "type": 2, "parent_id": "cat_v"},
        ],
        roles=[],
    )
    bot._member_names["u_beam"] = "Beam"
    bot._user_houses["u_beam"] = "slytherin"
    bot._scores["u_beam"] = {"name": "Beam", "points": 30, "correct": 3}

    # Voice join tracked live
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "u_beam", "channel_id": "vc_1", "member": {"user": {"id": "u_beam", "username": "Beam"}}})

    # Friend context includes Voice Lounge, House, Trivia, Thai clock — NEVER leaks private arc-command!
    ctx_friend = bot._build_server_context_note("g1", channel_id="c_room", requester_id="u_beam", is_owner=False, query_text="ตอนนี้ใครอยู่ในห้องเสียง")
    assert "เวลาปัจจุบัน:" in ctx_friend
    assert "Avengers Assemble" in ctx_friend
    assert "Beam" in ctx_friend
    assert "Slytherin" in ctx_friend
    assert "30 แต้ม" in ctx_friend
    assert "arc-command" not in ctx_friend

    # Voice leave clears occupancy cleanly
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "u_beam", "channel_id": None})
    ctx_after = bot._build_server_context_note("g1", channel_id="c_room", requester_id="u_beam", is_owner=False)
    assert "ยังไม่มีใครอยู่ในห้องเสียง" in ctx_after

    # Recent chat summary fetches messages when triggered
    fake_msgs = [{"author": {"username": "Beam"}, "content": "คืนนี้ลง Valorant กันไหม"}]
    with patch.object(bot, "_rest", return_value=fake_msgs):
        summary_ctx = bot._fetch_recent_chat_context("c_room", "สรุปเมื่อกี้คุยอะไรกัน")
        assert "Valorant" in summary_ctx

    bot.shutdown()


def test_universal_agent_tools_calculator_ssrf_and_tool_loop(cloud_jarvis, monkeypatch, tmp_path):
    # 1. Safe scientific calculator
    assert "1,036" in cloud_jarvis.tool_calculate("2^10 + sqrt(144)")
    assert "คำนวณไม่ได้" in cloud_jarvis.tool_calculate("__import__('os').system('echo x')")
    assert "คำนวณไม่ได้" in cloud_jarvis.tool_calculate("2 ** 50000")

    # 2. SSRF protection blocks localhost, private IPs, metadata IPs, non-http schemes
    for bad_url in (
        "http://127.0.0.1/secret",
        "http://localhost:8080/env",
        "http://169.254.169.254/latest/meta-data/",
        "file:///C:/JARVIS/.env",
    ):
        ok, _ = cloud_jarvis._is_safe_public_url(bad_url)
        assert ok is False
        assert "ไม่สามารถอ่านลิงก์ได้" in cloud_jarvis.tool_read_webpage(bad_url)

    # 3. Multi-round Groq agentic tool-calling loop
    monkeypatch.setenv("GROQ_API_KEY", "fake-groq-key")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    r1 = MagicMock(status_code=200)
    r1.json.return_value = {
        "choices": [{
            "message": {
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {"name": "calculate", "arguments": '{"expression": "6 * 7"}'},
                }],
            }
        }]
    }
    r2 = MagicMock(status_code=200)
    r2.json.return_value = {
        "choices": [{"message": {"role": "assistant", "content": "คำตอบคือ 42 ครับท่าน"}}]
    }
    with patch.object(cloud_jarvis.requests, "post", side_effect=[r1, r2]) as mock_post:
        ans = cloud_jarvis.call_cloud_llm(
            [{"role": "user", "content": "6 คูณ 7 เท่าไหร่"}],
            tools=cloud_jarvis.CLOUD_AGENT_TOOLS,
            tool_executor=cloud_jarvis.execute_builtin_cloud_tool,
        )
        assert ans == "คำตอบคือ 42 ครับท่าน"
        assert mock_post.call_count == 2
        second_msgs = mock_post.call_args_list[1].kwargs["json"]["messages"]
        assert any(m.get("role") == "tool" and "42" in m.get("content", "") for m in second_msgs)

    # 4. Per-channel scoped read_recent_chat never leaves bound channel
    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", data_path=tmp_path / "t.json")
    with patch.object(bot, "_rest", return_value=[{"author": {"username": "Pim"}, "content": "กินหมูกระทะกัน"}]) as m_rest:
        executor = bot._make_tool_executor("chan_public_99")
        out = executor("read_recent_chat", {"limit": 10, "channel_id": "chan_secret_1"})
        assert "หมูกระทะ" in out
        assert "/channels/chan_public_99/messages" in m_rest.call_args.args[1]
    bot.shutdown()


def test_voice_mode_wake_word_audio_pipeline_and_join_leave(cloud_jarvis, tmp_path):
    import io
    import wave

    voice_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
    spec = importlib.util.spec_from_file_location("jarvis_cloud_voice_under_test", str(voice_path))
    assert spec and spec.loader
    vmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vmod)

    # 1. Thai & English wake word variants
    assert vmod.extract_voice_wake_command("จราวิส ตอนนี้กี่โมงแล้ว") == (True, "ตอนนี้กี่โมงแล้ว")
    assert vmod.extract_voice_wake_command("เออ จาร์วิส ราคาทองวันนี้") == (True, "ราคาทองวันนี้")
    assert vmod.extract_voice_wake_command("จราวิส") == (True, "")
    assert vmod.extract_voice_wake_command("วันนี้กินข้าวหรือยัง")[0] is False

    # 2. Pre-synthesized chimes + 48kHz stereo -> 16kHz mono WAV downsampler
    ack = vmod.synthesize_ack_chime_pcm()
    ready = vmod.synthesize_ready_chime_pcm()
    assert len(ack) > 4000 and len(ack) % 4 == 0
    assert len(ready) > 4000 and len(ready) % 4 == 0
    wav_bytes = vmod.pcm48k_stereo_to_wav16k_mono(ack * 3)
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16000
        assert wf.getnframes() > 0

    # 3. Speech sanitizer removes markdown, URLs, and emojis + applies Thai phonetic dictionary & prosody
    cleaned = vmod.sanitize_text_for_speech(
        "ผมคือ J.A.R.V.I.S.ครับท่าน ประจำ 9¾ **ทดสอบ** `code` CPU 50% อุณหภูมิ 30°C API Python C++ https://example.com 🚀"
    )
    assert "**" not in cleaned and "`" not in cleaned and "https://" not in cleaned and "🚀" not in cleaned
    assert "จาวิส" in cleaned and "J.A.R.V.I.S" not in cleaned
    assert "เก้าเศษสามส่วนสี่" in cleaned
    assert "โค้ด" in cleaned
    assert "ซีพียู" in cleaned
    assert "เปอร์เซ็นต์" in cleaned
    assert "องศาเซลเซียส" in cleaned
    assert "เอพีไอ" in cleaned
    assert "ไพทอน" in cleaned
    assert "ซีพลัสพลัส" in cleaned
    assert "ครับท่าน" in cleaned and "ครับท่าน," not in cleaned

    deduped = vmod.sanitize_text_for_speech("ได้ครับครับ เดี๋ยวจัดให้ครับท่านครับ มีอะไรบอกได้เลยครับครับ")
    assert "ครับครับ" not in deduped
    assert "ครับท่านครับ" not in deduped
    assert "ได้ครับ" in deduped and "จัดให้ครับท่าน" in deduped and "จัดให้ครับท่าน," not in deduped and "บอกได้เลยครับ" in deduped

    boss_prosody = vmod.sanitize_text_for_speech("รับทราบครับเจ้านาย, จะให้ระบบเริ่มสแกนเลยไหมครับเจ้านาย")
    assert "," not in boss_prosody
    assert "รับทราบครับ เจ้านาย" in boss_prosody
    assert boss_prosody.endswith("ไหม เจ้านายครับ")

    gaming = vmod.sanitize_text_for_speech(
        "เล่น Valorant หยิบ Vandal ที่ Ascent, Bind, Haven, Split, Fracture, Sandbox และเช็ก Bitcoin"
    )
    for expected_th in ("วาโลแรนต์", "แวนเดิล", "แอสเซ็นต์", "บายด์", "เฮเว่น", "สะปลิต", "แฟร็กเชอร์", "แซนด์บ็อกซ์", "บิตคอยน์"):
        assert expected_th in gaming

    assert vmod.sanitize_text_for_speech("2 ยกกำลัง 12 เท่ากับ 4096 ครับท่าน").startswith("2 ยกกำลัง 12")
    assert "3.14" in vmod.sanitize_text_for_speech("3.14 คือค่าพาย")
    md_stripped = vmod.sanitize_text_for_speech("## หัวข้อ\n1. ข้อแรก\n2) ข้อสอง\n- ข้อสาม")
    assert "##" not in md_stripped and "1." not in md_stripped and "2)" not in md_stripped
    assert "หัวข้อ" in md_stripped and "ข้อแรก" in md_stripped and "ข้อสอง" in md_stripped and "ข้อสาม" in md_stripped

    # 4. Utterance flow: STT -> Wake Match -> Instant 'ติ๊ง!' Ack Chime -> gpt-oss-20b Reply -> TTS + Chat Archive
    llm_calls = []

    def _fake_llm(msgs):
        llm_calls.append(msgs)
        return "ตอนนี้สองทุ่มบอกได้เลยครับครับคุณ Beam"

    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=_fake_llm, data_path=tmp_path / "vstate.json")
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": tmp_path / "vstate.json"})
    mgr = vmod.JarvisCloudVoiceManager(bot)
    mgr._active_guild_id = "g1"
    mgr._active_channel_id = "vc1"
    mgr._active_text_channel_id = "c_room"

    played = []
    with patch.object(vmod, "transcribe_wav_groq", return_value="จราวิส กี่โมงแล้ว"), \
         patch.object(vmod, "synthesize_gemini_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "_synthesize_gemini_live_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "synthesize_edge_tts_pcm48k", return_value=b"\x01\x00" * 1000) as mock_tts, \
         patch.object(mgr, "_play_pcm_blocking", side_effect=lambda pcm, tail_guard_sec=0.25: played.append(pcm)):
        mgr._process_utterance("friend_1", "Beam", ack * 4)

    assert len(played) == 2
    assert played[0] == mgr._ack_chime_pcm  # 'ติ๊ง!' ack chime ALWAYS plays first
    assert played[1] == b"\x01\x00" * 1000   # spoken TTS reply second
    mock_tts.assert_called_once()
    assert len(llm_calls) == 1
    assert "voice" in bot._chat_logs_dir.joinpath("channel_vc1.txt").read_text(encoding="utf-8").lower() or (bot._chat_logs_dir / "channel_vc1.txt").exists()

    # 4b. Friend voice reply scrubs accidental 'ครับท่าน' while preserving normal nouns ('ท่านดัมเบิลดอร์'), and friend voice prompt excludes 'ครับท่าน'
    friend_calls = []

    def _leak_llm(msgs):
        friend_calls.append(msgs)
        return "Lethal Company ครับท่าน สนุกเหมือนท่านดัมเบิลดอร์"

    bot_friend = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=_leak_llm, data_path=tmp_path / "vf_state.json")
    bot_friend.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": tmp_path / "vf_state.json"})
    friend_rep = bot_friend.answer_voice_query("g1", "vc1", "c_room", "friend_1", "Beam", "แนะนำเกมหน่อย")
    assert "ครับท่าน" not in friend_rep and "ครับเจ้านาย" not in friend_rep
    assert "Lethal Company ครับ" in friend_rep
    assert "ท่านดัมเบิลดอร์" in friend_rep
    assert "ครับท่าน" not in friend_calls[0][0]["content"]
    bot_friend.shutdown()

    # 5. /join slash command auto-detects user's current voice channel & defers cleanly
    bot._voice_mgr = MagicMock()
    bot._voice_mgr.join_channel.return_value = (True, "เข้าห้องเสียง <#vc_99> แล้วครับ!")
    bot._voice_states["g1"] = {"friend_1": "vc_99"}
    bot._application_id = "app_1"

    fake_rest = MagicMock(status_code=200, content=b"{}")
    fake_rest.json.return_value = {}
    with patch.object(cloud_jarvis.requests, "request", return_value=fake_rest) as mock_req:
        bot.handle_interaction({
            "id": "ij1", "token": "tj1", "type": 2, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"name": "join", "options": []},
        })
        bot._voice_mgr.join_channel.assert_called_once_with("g1", "vc_99", text_channel_id="c_room")
        urls = [c.kwargs["url"] for c in mock_req.call_args_list]
        assert any("/interactions/ij1/tj1/callback" in u for u in urls)
        assert any("/webhooks/app_1/tj1/messages/@original" in u for u in urls)

        # 5b. /quit defers immediately (response_type=5) then edits response so Discord never times out at 3s
        bot._voice_mgr._vc = MagicMock()
        bot._voice_mgr.leave_channel.return_value = (True, "ออกจากห้องเสียง <#vc_99> เรียบร้อยแล้วครับ")
        mock_req.reset_mock()
        bot.handle_interaction({
            "id": "iq1", "token": "tq1", "type": 2, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "friend_1", "username": "Beam"}},
            "data": {"name": "quit", "options": []},
        })
        bot._voice_mgr.leave_channel.assert_called_once()
        quit_urls = [c.kwargs["url"] for c in mock_req.call_args_list]
        assert any("/interactions/iq1/tq1/callback" in u for u in quit_urls)
        assert any("/webhooks/app_1/tq1/messages/@original" in u for u in quit_urls)

    # 6. Voice-command leave ("จราวิส ออกจากห้องไปได้แล้ว") speaks farewell & disconnects without calling LLM
    assert vmod.is_voice_leave_command("ออกจากห้องไปได้แล้ว") is True
    assert vmod.is_voice_leave_command("ออกเลยครับ") is True
    assert vmod.is_voice_leave_command("quit") is True
    assert vmod.is_voice_leave_command("ทำไมชอบเด้งออกจากห้อง") is False
    assert vmod.is_voice_leave_command("วิธีออกจากห้องในเกม") is False

    mgr_leave = vmod.JarvisCloudVoiceManager(bot)
    mgr_leave._active_guild_id = "g1"
    mgr_leave._active_channel_id = "vc1"
    mgr_leave._active_text_channel_id = "c_room"
    llm_calls.clear()
    leave_played = []
    with patch.object(vmod, "transcribe_wav_groq", return_value="จราวิส ออกจากห้องไปได้แล้ว"), \
         patch.object(vmod, "synthesize_gemini_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "_synthesize_gemini_live_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "synthesize_edge_tts_pcm48k", return_value=b"\x02\x00" * 500) as mock_farewell_tts, \
         patch.object(mgr_leave, "_play_pcm_blocking", side_effect=lambda pcm, tail_guard_sec=0.25: leave_played.append(pcm)), \
         patch.object(mgr_leave, "leave_channel", return_value=(True, "ok")) as mock_leave_fn:
        mgr_leave._process_utterance("founder_1", "SANIOR", ack * 4)

    assert len(leave_played) == 2
    assert leave_played[0] == mgr_leave._ack_chime_pcm
    assert leave_played[1] == b"\x02\x00" * 500
    assert "ครับท่าน" in mock_farewell_tts.call_args.args[0]
    mock_leave_fn.assert_called_once()
    assert llm_calls == []
    mgr_leave.shutdown()

    mgr.shutdown()
    bot.shutdown()


def test_music_dj_queue_voice_commands_and_slash_controls(cloud_jarvis, tmp_path):
    music_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_music.py"
    spec_m = importlib.util.spec_from_file_location("jarvis_cloud_music_under_test", str(music_path))
    assert spec_m and spec_m.loader
    mmod = importlib.util.module_from_spec(spec_m)
    spec_m.loader.exec_module(mmod)

    voice_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
    spec_v = importlib.util.spec_from_file_location("jarvis_cloud_voice_music_test", str(voice_path))
    assert spec_v and spec_v.loader
    vmod = importlib.util.module_from_spec(spec_v)
    spec_v.loader.exec_module(vmod)

    # 1. Voice music command parser (positive matches & false-positive rejection)
    assert mmod.parse_voice_music_command("เปิดเพลง Bodyslam งมงาย หน่อยครับ") == ("play", "Bodyslam งมงาย")
    assert mmod.parse_voice_music_command("เอาเพลง เด๋อ ของโจอี้ ใส่เข้าไปใน playlist ด้วย") == ("play", "เด๋อ ของโจอี้")
    assert mmod.parse_voice_music_command("เพิ่มเพลง คืนที่หมาเต็มวัด เข้าคิวหน่อย") == ("play", "คืนที่หมาเต็มวัด")
    assert mmod.parse_voice_music_command("เล่นเพลง Lofi Chill") == ("play", "Lofi Chill")
    assert mmod.parse_voice_music_command("ข้ามเพลงเลยครับ") == ("skip", "")
    assert mmod.parse_voice_music_command("จริง ข้ามเพลง ข้าวนี้") == ("skip", "")
    assert mmod.parse_voice_music_command("หยุดเพลงครับ") == ("stop", "")
    assert mmod.parse_voice_music_command("พักเพลงก่อน") == ("pause", "")
    assert mmod.parse_voice_music_command("เล่นเพลงต่อครับ") == ("resume", "")
    assert mmod.parse_voice_music_command("วันนี้ทำไมเปิดอะไรไม่ได้") is None
    assert mmod.parse_voice_music_command("เพลงนี้ชื่ออะไร") is None

    # 2. Music queue, skip, loop, volume, pause/resume & Now Playing payload
    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=lambda _m: "ตอนนี้บ่ายสามครับ", data_path=tmp_path / "mstate.json")
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": tmp_path / "mstate.json"})
    vmgr = vmod.JarvisCloudVoiceManager(bot)
    vmgr._active_guild_id = "g1"
    vmgr._active_channel_id = "vc1"
    vmgr._active_text_channel_id = "c_room"
    vmgr._vc = MagicMock()

    fake_tracks = {
        "song a": [mmod.Track(title="Track Alpha", webpage_url="https://yt.example/a", stream_url="https://cdn.example/a", duration=185, requester_id="101", requester_name="Beam")],
        "song b": [mmod.Track(title="Track Beta", webpage_url="https://yt.example/b", stream_url="https://cdn.example/b", duration=240, requester_id="102", requester_name="Kira")],
    }
    extract_calls = []

    def _track_extractor(q, **_kw):
        extract_calls.append(q)
        return list(fake_tracks.get(q.lower(), []))

    mmgr = mmod.JarvisCloudMusicManager(vmgr, extractor_fn=_track_extractor)

    started = []
    with patch.object(mmgr, "_start_track", side_effect=lambda tr, seek_sec=0.0: (started.append((tr.title, seek_sec)), mmgr.__dict__.update({"_current": tr, "_is_music_playing": True, "_is_paused": False, "_track_started_at": 100.0}))):
        ok1, msg1, tr1, ql1 = mmgr.enqueue_and_play("song a", requester_id="101", requester_name="Beam")
        assert ok1 is True and tr1.title == "Track Alpha" and ql1 == 0
        # Repeated query hits fast RAM cache without re-running yt-dlp
        cached_tr = mmgr._extract_cached("song a", requester_id="102", requester_name="Kira")
        assert len(cached_tr) == 1 and cached_tr[0].requester_name == "Kira" and len(extract_calls) == 1
        ok2, msg2, tr2, ql2 = mmgr.enqueue_and_play("song b", requester_id="102", requester_name="Kira")
        assert ok2 is True and tr2.title == "Track Beta" and ql2 == 1

        embed, comps = mmgr.build_now_playing_payload()
        assert "Track Alpha" in embed["description"] and "Track Beta" in embed["description"]
        assert "00:00" in embed["description"] or "🔴 LIVE" not in embed["description"].split("/")[0]
        q_embed, _q_comps = mmgr.build_queued_payload(tr2, position=1)
        assert "Track Beta" in q_embed["description"] and "#1" in q_embed["title"]
        cids = [b["custom_id"] for b in comps[0]["components"]]
        assert cids == ["jarvis:music:toggle", "jarvis:music:skip", "jarvis:music:loop", "jarvis:music:queue", "jarvis:music:stop"]

        with patch.object(mmgr, "_run_on_gateway_loop", side_effect=lambda coro, timeout=4.0: coro.close()):
            ok_sk, msg_sk = mmgr.skip()
            assert ok_sk is True and "Track Beta" in msg_sk

    assert started[0][0] == "Track Alpha" and started[1][0] == "Track Beta"

    # 3. Suspend & resume seamlessly around TTS reply
    vmgr._music_mgr = mmgr
    mmgr._current = fake_tracks["song a"][0]
    mmgr._is_music_playing = True
    mmgr._is_paused = False
    mmgr._track_started_at = 0.0
    mmgr._elapsed_before_pause = 42.5
    ack = vmod.synthesize_ack_chime_pcm()
    with patch.object(mmgr, "_run_on_gateway_loop", side_effect=lambda coro, timeout=4.0: coro.close()), \
         patch.object(mmgr, "_start_track") as mock_resume_start, \
         patch.object(vmod, "transcribe_wav_groq", return_value="จราวิส กี่โมงแล้ว"), \
         patch.object(vmod, "synthesize_gemini_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "_synthesize_gemini_live_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "synthesize_edge_tts_pcm48k", return_value=b"\x01\x00" * 500), \
         patch.object(vmgr, "_play_pcm_blocking"):
        vmgr._process_utterance("101", "Beam", ack * 4)
    mock_resume_start.assert_called_once()
    assert mock_resume_start.call_args.args[0].title == "Track Alpha"

    # 4. /play auto-joins voice channel and /volume + music button work cleanly
    bot._voice_mgr = MagicMock()
    bot._voice_mgr._vc = None
    bot._voice_mgr.music = mmgr
    bot._voice_mgr.join_channel.return_value = (True, "joined")
    bot._voice_states["g1"] = {"101": "vc_music"}
    bot._application_id = "app_1"

    fake_rest = MagicMock(status_code=200, content=b"{}")
    fake_rest.json.return_value = {}
    with patch.object(cloud_jarvis.requests, "request", return_value=fake_rest) as mock_req, \
         patch.object(mmgr, "enqueue_and_play", return_value=(True, "กำลังเปิด **Track Alpha**", fake_tracks["song a"][0], 0)) as mock_enq:
        bot.handle_interaction({
            "id": "ip1", "token": "tp1", "type": 2, "channel_id": "c_room", "guild_id": "g1",
            "member": {"user": {"id": "101", "username": "Beam"}},
            "data": {"name": "play", "options": [{"name": "query", "value": "song a"}]},
        })
        bot._voice_mgr.join_channel.assert_called_once_with("g1", "vc_music", text_channel_id="c_room", play_chime=False)
        mock_enq.assert_called_once()
        assert any("/webhooks/app_1/tp1/messages/@original" in c.kwargs["url"] for c in mock_req.call_args_list)

    vmgr.shutdown()
    bot.shutdown()


def test_discord_vision_image_extraction_ssrf_and_reply_flow(cloud_jarvis, tmp_path):
    # 1. Image extraction validates MIME/extension, supports replied messages, and blocks SSRF URLs
    imgs = cloud_jarvis.extract_discord_image_attachments({
        "attachments": [
            {"url": "http://127.0.0.1/evil.png", "content_type": "image/png"},
            {"url": "https://cdn.discordapp.com/attachments/1/2/notes.txt", "content_type": "text/plain"},
            {"url": "https://cdn.discordapp.com/attachments/1/2/pic.webp", "content_type": "image/webp"},
        ]
    })
    assert imgs == [("https://cdn.discordapp.com/attachments/1/2/pic.webp", "image/webp")]

    reply_imgs = cloud_jarvis.extract_discord_image_attachments({
        "attachments": [],
        "referenced_message": {"attachments": [{"url": "https://cdn.discordapp.com/attachments/3/4/ss.jpg", "filename": "ss.jpg"}]},
    })
    assert reply_imgs == [("https://cdn.discordapp.com/attachments/3/4/ss.jpg", "image/jpeg")]

    # 2. Vision routing across Founder Private image-only, Friend wake+image, and Friend unmentioned image
    vision_calls = []

    def _fake_vision(msgs, images):
        vision_calls.append((msgs, images))
        return "ภาพนี้เป็นหน้าจอโค้ดครับท่าน"

    bot = cloud_jarvis.JarvisCloudBot(
        token="fake-tok",
        llm_fn=lambda _m: "TEXT_ONLY",
        vision_fn=_fake_vision,
        data_path=tmp_path / "vis_state.json",
    )
    bot.configure({
        "token": "fake-tok",
        "owner_ids": "founder_1",
        "cooldown_sec": 0,
        "daily_limit": 50,
        "data_path": tmp_path / "vis_state.json",
    })
    bot._private_channel_ids.add("c_priv")
    bot._channel_to_role["c_room"] = "hangout_general"
    bot._bot_user_id = "bot_99"
    sent_msgs = []
    with patch.object(bot, "send_message", side_effect=lambda cid, content=None, **kw: sent_msgs.append((cid, content)) or {"id": "m_out"}), \
         patch.object(bot, "_rest"):
        # 2a. Unmentioned image in friend hangout -> silently ignored (no spam)
        assert bot.handle_message({
            "id": "m1", "channel_id": "c_room", "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Beam"},
            "content": "",
            "attachments": [{"url": "https://cdn.discordapp.com/a/meme.png", "content_type": "image/png"}],
        }) is False

        # 2b. Friend mentions @J.A.R.V.I.S. with image -> calls Vision & scrubs 'ครับท่าน'
        assert bot.handle_message({
            "id": "m2", "channel_id": "c_room", "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Beam"},
            "content": "<@bot_99>",
            "attachments": [{"url": "https://cdn.discordapp.com/a/screen.png", "content_type": "image/png"}],
        }) is True
        assert "ครับท่าน" not in sent_msgs[-1][1] and "ภาพนี้เป็นหน้าจอโค้ดครับ" in sent_msgs[-1][1]

        # 2c. Founder sends image-only in Private Zone -> calls Vision directly & keeps 'ครับท่าน'
        assert bot.handle_message({
            "id": "m3", "channel_id": "c_priv", "guild_id": "g1",
            "author": {"id": "founder_1", "username": "SANIOR"},
            "content": "",
            "attachments": [{"url": "https://cdn.discordapp.com/a/debug.jpg", "content_type": "image/jpeg"}],
        }) is True
        assert "ครับท่าน" in sent_msgs[-1][1]

    assert len(vision_calls) == 2

    # 3. send_message sets fail_if_not_exists=False on message_reference & supports components
    with patch.object(bot, "_rest", return_value={"id": "m_sent"}) as m_rest:
        bot.send_message("c_room", "ทดสอบ", reply_to="m_deleted", components=[{"type": 1, "components": []}])
        sent_payload = m_rest.call_args.kwargs["payload"]
        assert sent_payload["message_reference"] == {"message_id": "m_deleted", "fail_if_not_exists": False}
        assert sent_payload["components"] == [{"type": 1, "components": []}]

    # 4. Upgraded tool_web_search cascades cleanly across Google CSE -> ddgs -> Wikipedia & deduplicates URLs
    with patch.object(cloud_jarvis, "_google_cse_search", return_value=[("NSM Google", "ตึกลูกเต๋า คลองห้า", "https://nsm.or.th/a")]), \
         patch.object(cloud_jarvis, "_ddgs_multi_search", return_value=[("Duplicate", "dup", "https://nsm.or.th/a"), ("NSM Wiki", "อพวช.", "https://th.wikipedia.org/nsm")]), \
         patch.object(cloud_jarvis, "_wiki_search_fallback", return_value=[]):
        res_ws = cloud_jarvis.tool_web_search("ตึกวิทยาศาสตร์")
        assert "NSM Google" in res_ws and "NSM Wiki" in res_ws and "Duplicate" not in res_ws

    bot.shutdown()


def test_voice_merged_wake_exe_pronunciation_and_warmup():
    import inspect

    voice_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
    spec_v = importlib.util.spec_from_file_location("jarvis_cloud_voice_warmup_test", str(voice_path))
    assert spec_v and spec_v.loader
    cv = importlib.util.module_from_spec(spec_v)
    spec_v.loader.exec_module(cv)

    # 1. Merged Thai wake word ('จราวิสวัสดี' -> 'สวัสดี', 'จราวิสบายดีไหม' -> 'สบายดีไหม')
    assert cv.extract_voice_wake_command("จราวิสวัสดี") == (True, "สวัสดี")
    assert cv.extract_voice_wake_command("จราวิสบายดีไหมครับ") == (True, "สบายดีไหมครับ")
    assert cv.extract_voice_wake_command("สวัสดี จาวิส") == (True, "สวัสดี")

    # 2. Natural pronunciation of '.exe' handle & vocative doubled 'ครับ' cleanup
    spoken = cv.sanitize_text_for_speech("สวัสดีครับคุณ .exe วันนี้เล่นอะไรดี")
    assert "อีเอ็กซ์อี" in spoken
    assert ".exe" not in spoken

    import importlib.util as _ilu
    phon_path = CLOUD_JARVIS_PATH.parent / "jarvis_phonetics.py"
    spec_p = _ilu.spec_from_file_location("jarvis_phonetics_dedupe_test", str(phon_path))
    assert spec_p and spec_p.loader
    pmod = _ilu.module_from_spec(spec_p)
    spec_p.loader.exec_module(pmod)
    assert pmod.dedupe_thai_polite_endings("หวัดดีครับคุณตาลครับ") == "หวัดดีครับคุณตาล"
    assert pmod.dedupe_thai_polite_endings("สวัสดีครับพี่ตาลครับ!") == "สวัสดีครับพี่ตาล!"
    assert pmod.dedupe_thai_polite_endings("ว่าไงครับ โบ้ ครับ") == "ว่าไงครับ โบ้"

    # 3. Strict wake word rejects loose words, attached junk ('จราวิสเกอร์'/'จราวิสเศษ'), and mid-sentence chatter
    assert cv.extract_voice_wake_command("เจ้าวิส กี่โมงแล้ว")[0] is False
    assert cv.extract_voice_wake_command("จราวิทย์ สวัสดีครับ")[0] is False
    assert cv.extract_voice_wake_command("จราวิสเกอร์")[0] is False
    assert cv.extract_voice_wake_command("จราวิสเศษ จราวิสเศษ พร้อมันดี")[0] is False
    assert cv.extract_voice_wake_command("จราวิสมันเอ๋อมากเลยวันนี้")[0] is False
    assert cv.extract_voice_wake_command("เมื่อกี้คุยกับจราวิสสนุกดี")[0] is False
    assert cv.extract_voice_wake_command("ถ้าจราวิสตอบผิดบอกด้วยนะเพื่อน")[0] is False
    assert cv.extract_voice_wake_command("จราวิส กี่โมงแล้ว") == (True, "กี่โมงแล้ว")
    assert cv.extract_voice_wake_command("จราวิสวัสดี") == (True, "สวัสดี")
    assert cv.extract_voice_wake_command("สวัสดี จาวิส") == (True, "สวัสดี")
    assert cv.extract_voice_wake_command("ชาวิต") == (True, "")
    assert cv.extract_voice_wake_command("จ้าวิทย์") == (True, "")
    assert cv.extract_voice_wake_command("อาวิทย์") == (True, "")
    assert cv.extract_voice_wake_command("จาวิทธ์ 1 1 พับจีไหม") == (True, "1 1 พับจีไหม")
    assert cv.extract_voice_wake_command("ทาวิส กี่โมงแล้ว") == (True, "กี่โมงแล้ว")
    assert cv.extract_voice_wake_command("จาวิสเองจำชื่อที่เราตั้งให้ได้ไหมนี่") == (True, "เองจำชื่อที่เราตั้งให้ได้ไหมนี่")
    assert cv.extract_voice_wake_command("จาวิทไปไหนแล้วเนี่ย") == (True, "ไปไหนแล้วเนี่ย")
    assert cv.extract_voice_wake_command("จาวิส เองได้ยินไหมจาวิส") == (True, "เองได้ยินไหม")
    assert cv.extract_voice_wake_command("ดาวิส ฝืดเพลงกบพองวิว") == (True, "ฝืดเพลงกบพองวิว")
    assert cv.extract_voice_wake_command("โอเค ไม่มีไรแล้วจาวิทย์ ออกได้เลย")[0] is False
    assert cv.extract_voice_wake_command("วันนี้จาวิสโคตรเอ๋อเลยว่ะเพื่อน")[0] is False
    assert cv.extract_voice_wake_command("ท่าวิตับ")[0] is False
    assert cv.extract_voice_wake_command("เมื่อกี้คุยกับจาวิส")[0] is False
    assert cv.extract_voice_wake_command("พี่จา กี่โมงแล้ว") == (True, "กี่โมงแล้ว")
    assert cv.extract_voice_wake_command("ไอ้จา เปิดเพลงหน่อย") == (True, "เปิดเพลงหน่อย")
    assert cv.extract_voice_wake_command("เริ่มไม่ชอบหน้ามึงแล้วนะจาวิทย์") == (True, "เริ่มไม่ชอบหน้ามึงแล้วนะ")
    assert cv.extract_voice_wake_command("จราวิส มึงกากจัด") == (True, "มึงกากจัด")
    assert cv.extract_voice_wake_command("มึงกากจัด จราวิส") == (True, "มึงกากจัด")

    # 3b. Spoken Thai music commands without spaces & real Whisper song-title typos
    music_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_music.py"
    spec_m = importlib.util.spec_from_file_location("jarvis_cloud_music_train_test", str(music_path))
    assert spec_m and spec_m.loader
    mmod = importlib.util.module_from_spec(spec_m)
    spec_m.loader.exec_module(mmod)
    assert mmod.parse_voice_music_command("เปิดเพลงกบในกลา") == ("play", "กบในกะลา หวิว")
    assert mmod.parse_voice_music_command("เปิดเพลงกลบของวิว") == ("play", "กบในกะลา หวิว")
    assert mmod.parse_voice_music_command("เปิดเพียงกบใหม่") == ("play", "กบในกะลา หวิว")
    assert mmod.parse_voice_music_command("เปิดเพลงค่า น้อย สมควร ตาย ให้ หน่อย") == ("play", "ข้าน้อยสมควรตาย Big Ass")
    assert mmod.parse_voice_music_command("ฝืดเพลงกบพองวิว") == ("play", "กบในกะลา หวิว")
    import inspect as _insp
    assert '"prompt": "จราวิส"' not in _insp.getsource(cv.transcribe_wav_groq)
    assert "จราวิส" not in _insp.getsource(cv.transcribe_wav_gemini)
    assert cv.extract_voice_wake_command("จราวิสเกิด")[0] is False
    assert cv.extract_voice_wake_command("จราวิสสำหรับปัจจริง")[0] is False
    assert cv.extract_voice_wake_command("จาวิสกี่โมงแล้ว") == (True, "กี่โมงแล้ว")
    assert cv._filter_whisper_verbose_json({"text": "จราวิสเกิด", "segments": [{"text": "จราวิสเกิด", "no_speech_prob": 0.0, "avg_logprob": -1.25}]}) == ""
    assert cv._filter_whisper_verbose_json({"text": "จราวิสสำหรับปัจจริง", "segments": [{"text": "จราวิสสำหรับปัจจริง", "no_speech_prob": 0.78, "avg_logprob": -0.60}]}) == ""
    assert cv._filter_whisper_verbose_json({"text": "จราวิส ข้ามเพลงหน่อย", "segments": [{"text": "จราวิส ข้ามเพลงหน่อย", "no_speech_prob": 0.15, "avg_logprob": -0.78}]}) == "จราวิส ข้ามเพลงหน่อย"
    assert callable(cv.transcribe_wav_gemini)
    assert cv.JOIN_AUDIO_WARMUP_SEC >= 1.2


def test_friend_names_json_hot_reload_and_self_rename(cloud_jarvis, tmp_path):
    import json

    fn_path = tmp_path / "friend_names.json"
    fn_path.write_text(
        json.dumps({
            "_comment": "test",
            "friends": {
                "111": {"discord_username": "isang.11", "nickname": "ไอซ์"},
            },
        }, ensure_ascii=False),
        encoding="utf-8",
    )

    captured_prompts = []

    def fake_llm(msgs, **_kw):
        captured_prompts.append(msgs[-1]["content"])
        return "ว่าไงครับคุณไอซ์!"

    bot = cloud_jarvis.JarvisCloudBot(
        token="fake-tok",
        llm_fn=fake_llm,
        data_path=tmp_path / "state.json",
    )
    bot.configure({
        "token": "fake-tok",
        "owner_ids": "999",
        "data_path": str(tmp_path / "state.json"),
        "friend_names_path": str(fn_path),
    })

    # 1. Pre-set nickname from friend_names.json is used immediately in voice/text
    reply = bot.answer_voice_query("g1", "vc1", "tc1", "111", ".exe", "สวัสดี")
    assert "ไอซ์" in reply
    assert "[คุณ ไอซ์]: สวัสดี" in captured_prompts[-1]

    # 2. Friend talks to J.A.R.V.I.S. to rename themselves -> updates both memory & friend_names.json
    exec_fn = bot._make_tool_executor("tc1", guild_id="g1", requester_id="111", is_owner=False)
    res = exec_fn("remember_user_info", {"nickname": "บอสซ่า"})
    assert "บอสซ่า" in res
    saved = json.loads(fn_path.read_text(encoding="utf-8"))
    assert saved["friends"]["111"]["nickname"] == "บอสซ่า"
    assert saved["friends"]["111"]["discord_username"] == "isang.11"

    # 3. Owner edits friend_names.json manually -> bot hot-reloads without restart
    import time
    time.sleep(0.05)
    saved["friends"]["111"]["nickname"] = "กัปตันไอซ์"
    fn_path.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    assert bot._get_preferred_name("111", ".exe") == "กัปตันไอซ์"
    bot.shutdown()


def test_gemini_native_tts_conversion_and_edge_fallback():
    import base64
    import io
    import os
    import wave

    voice_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
    spec_v = importlib.util.spec_from_file_location("jarvis_cloud_voice_gemini_tts_test", str(voice_path))
    assert spec_v and spec_v.loader
    cv = importlib.util.module_from_spec(spec_v)
    spec_v.loader.exec_module(cv)

    # 1. 24kHz mono RIFF WAV -> 48kHz stereo PCM with J.A.R.V.I.S. Vocal Tone Shaper (+4.2% pitch/cadence lift)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(b"\x10\x01" * 240)
    wav_bytes = buf.getvalue()
    expected_toned_240 = int(round(240 / 1.042)) * 2 * 4  # 230 mono @ 24kHz -> 460 stereo frames @ 48kHz
    pcm_from_wav = cv._gemini_audio_bytes_to_pcm48k_stereo(wav_bytes, "audio/wav")
    assert len(pcm_from_wav) == expected_toned_240 and len(pcm_from_wav) % 4 == 0

    # 1b. Tone shaping disabled via JARVIS_GEMINI_TONE_SHAPING=0 preserves exact 2x frame count
    with patch.dict(os.environ, {"JARVIS_GEMINI_TONE_SHAPING": "0"}):
        pcm_unshaped = cv._gemini_audio_bytes_to_pcm48k_stereo(wav_bytes, "audio/wav")
        assert len(pcm_unshaped) == 480 * 4

    # 2. Raw L16 24kHz PCM -> 48kHz stereo PCM (with tone shaping)
    expected_toned_120 = int(round(120 / 1.042)) * 2 * 4
    pcm_from_l16 = cv._gemini_audio_bytes_to_pcm48k_stereo(b"\x20\x02" * 120, "audio/L16;codec=pcm;rate=24000")
    assert len(pcm_from_l16) == expected_toned_120 and len(pcm_from_l16) % 4 == 0

    # 3. Primary Gemini TTS succeeds -> uses Gemini without calling edge-tts
    fake_resp = MagicMock(status_code=200)
    fake_resp.json.return_value = {
        "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/wav", "data": base64.b64encode(wav_bytes).decode()}}]}}]
    }
    with patch.dict(os.environ, {"GEMINI_API_KEY": "test_gem_key"}), \
         patch.object(cv.requests, "post", return_value=fake_resp) as mock_post, \
         patch.object(cv, "synthesize_edge_tts_pcm48k", return_value=b"EDGE") as mock_edge:
        out = cv.synthesize_tts_pcm48k("หวัดดีครับตาล")
        assert len(out) == expected_toned_240
        mock_post.assert_called_once()
        mock_edge.assert_not_called()

    # 4. Gemini fails (HTTP 429) -> falls back automatically to edge-tts
    fail_resp = MagicMock(status_code=429, text="quota")
    with patch.dict(os.environ, {"GEMINI_API_KEY": "test_gem_key"}), \
         patch.object(cv.requests, "post", return_value=fail_resp), \
         patch.object(cv, "synthesize_edge_tts_pcm48k", return_value=b"EDGE_FALLBACK") as mock_edge:
        out_fb = cv.synthesize_tts_pcm48k("หวัดดีครับตาล")
        assert out_fb == b"EDGE_FALLBACK"
        mock_edge.assert_called_once()


def test_party_games_spyfall_kira_kahoot_ai_trivia_and_duel(cloud_jarvis, tmp_path):
    import json

    ai_json = json.dumps({
        "q": "ใน Valorant ปืนไรเฟิลที่ยิงหัวทีเดียวตายทุกระยะคือกระบอกใด?",
        "choices": ["Phantom", "Vandal", "Spectre", "Guardian"],
        "answer": 1,
        "explain": "Vandal ทำดาเมจหัว 160 ทุกระยะ",
    }, ensure_ascii=False)

    bot = cloud_jarvis.JarvisCloudBot(
        token="fake-tok",
        llm_fn=lambda _m, **_kw: ai_json,
        data_path=tmp_path / "games_state.json",
    )
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": str(tmp_path / "games_state.json")})
    bot._application_id = "app_1"
    bot._bot_user_id = "bot_99"
    responses = []
    edits = []
    with patch.object(bot, "respond_interaction", side_effect=lambda *a, **kw: responses.append((a, kw)) or True), \
         patch.object(bot, "edit_interaction_response", side_effect=lambda *a, **kw: edits.append((a, kw)) or True), \
         patch.object(bot, "_rest", return_value={"id": "msg_1"}):

        # 1. Spyfall (/spy): 3 players join -> start -> secret roles -> vote out spy -> citizens +15 pts
        bot.handle_interaction({"id": "i1", "token": "t1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "spy"}})
        spy_id = next(iter(bot._games_mgr._spies.keys()))
        bot.handle_interaction({"id": "i2", "token": "t2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:join"}})
        bot.handle_interaction({"id": "i3", "token": "t3", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p3", "username": "เป๊ก"}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:join"}})
        bot.handle_interaction({"id": "i4", "token": "t4", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:start"}})
        spy_sess = bot._games_mgr._spies[spy_id]
        assert spy_sess["phase"] == "playing" and spy_sess["spy_id"] in ("p1", "p2", "p3")
        real_spy = spy_sess["spy_id"]
        bot.handle_interaction({"id": "i5", "token": "t5", "type": 3, "channel_id": "c1", "member": {"user": {"id": real_spy, "username": "S"}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:role"}})
        assert "สายลับ" in responses[-1][1]["content"] and responses[-1][1]["ephemeral"] is True
        bot.handle_interaction({"id": "i6", "token": "t6", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:vote_open"}})
        for idx, voter in enumerate(("p1", "p2", "p3"), 7):
            bot.handle_interaction({"id": f"i{idx}", "token": f"t{idx}", "type": 3, "channel_id": "c1", "member": {"user": {"id": voter, "username": voter}}, "data": {"custom_id": f"jarvis:spy:{spy_id}:vote:{real_spy}"}})
        assert spy_sess["phase"] == "finished" and spy_sess["winner_side"] == "citizens"
        citizens = [u for u in ("p1", "p2", "p3") if u != real_spy]
        assert all(bot._scores[u]["points"] == 15 for u in citizens)

        # 2. Kira Hunt (/kira): 3 players -> start -> L scans 1 player -> vote -> resolves cleanly
        bot.handle_interaction({"id": "k1", "token": "tk1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "kira"}})
        kira_gid = next(iter(bot._games_mgr._kiras.keys()))
        bot.handle_interaction({"id": "k2", "token": "tk2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:kira:{kira_gid}:join"}})
        bot.handle_interaction({"id": "k3", "token": "tk3", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p3", "username": "เป๊ก"}}, "data": {"custom_id": f"jarvis:kira:{kira_gid}:join"}})
        bot.handle_interaction({"id": "k4", "token": "tk4", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:kira:{kira_gid}:start"}})
        ksess = bot._games_mgr._kiras[kira_gid]
        l_uid, k_uid = ksess["l_id"], ksess["kira_id"]
        assert l_uid != k_uid
        bot.handle_interaction({"id": "k5", "token": "tk5", "type": 3, "channel_id": "c1", "member": {"user": {"id": l_uid, "username": "L"}}, "data": {"custom_id": f"jarvis:kira:{kira_gid}:scan:{k_uid}"}})
        assert "คิระ" in responses[-1][1]["content"] and ksess["l_scanned_target"] == k_uid

        # 3. AI Dynamic Kahoot Trivia (/trivia topic:Valorant mode:kahoot): secret answers + speed bonus
        with patch.object(bot._games_mgr, "schedule_kahoot_reveal"):
            bot.handle_interaction({
                "id": "tr1", "token": "ttr1", "type": 2, "channel_id": "c1", "guild_id": "g1",
                "member": {"user": {"id": "p1", "username": "พอร์ช"}},
                "data": {"name": "trivia", "options": [{"name": "topic", "value": "Valorant"}, {"name": "mode", "value": "kahoot"}]},
            })
        tid = next(iter(bot._trivias.keys()))
        assert bot._trivias[tid]["mode"] == "kahoot" and "Vandal" in bot._trivias[tid]["choices"]
        p1_before = bot._scores.get("p1", {}).get("points", 0)
        p2_before = bot._scores.get("p2", {}).get("points", 0)
        bot.handle_interaction({"id": "tr2", "token": "ttr2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:trivia:{tid}:1"}})
        bot.handle_interaction({"id": "tr3", "token": "ttr3", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:trivia:{tid}:1"}})
        bot.handle_interaction({"id": "tr4", "token": "ttr4", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:trivia_reveal:{tid}"}})
        assert bot._trivias[tid]["solved"] is True
        assert bot._scores["p1"]["points"] == p1_before + 15  # 1st correct = +10 + 5 speed bonus
        assert bot._scores["p2"]["points"] == p2_before + 10  # 2nd correct = +10

        # 4. Wizard Spell Duel (/duel @opponent bet:10): Expelliarmus beats Stupefy & transfers points
        bot._scores["p1"]["points"] = 30
        bot._scores["p2"]["points"] = 30
        bot.handle_interaction({
            "id": "d1", "token": "td1", "type": 2, "channel_id": "c1", "guild_id": "g1",
            "member": {"user": {"id": "p1", "username": "พอร์ช"}},
            "data": {"name": "duel", "options": [{"name": "opponent", "value": "p2"}, {"name": "bet", "value": 10}], "resolved": {"users": {"p2": {"username": "ตาล"}}}},
        })
        did = next(iter(bot._games_mgr._duels.keys()))
        bot.handle_interaction({"id": "d2", "token": "td2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:duel:{did}:accept"}})
        bot.handle_interaction({"id": "d3", "token": "td3", "type": 3, "channel_id": "c1", "message": {"id": "m_duel"}, "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:duel:{did}:cast:expelliarmus"}})
        bot.handle_interaction({"id": "d4", "token": "td4", "type": 3, "channel_id": "c1", "message": {"id": "m_duel"}, "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:duel:{did}:cast:stupefy"}})
        assert bot._games_mgr._duels[did]["phase"] == "finished"
        assert bot._games_mgr._duels[did]["winner_id"] == "p1"
        assert bot._scores["p1"]["points"] == 40 and bot._scores["p2"]["points"] == 20

        # 5. Verify mathematical balance of all 15 Hogwarts Duel spells (every spell = 7W, 7L, 1D!)
        import importlib.util as _ilu2
        g_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_games.py"
        spec_g = _ilu2.spec_from_file_location("jarvis_cloud_games_balance_test", str(g_path))
        assert spec_g and spec_g.loader
        gmod = _ilu2.module_from_spec(spec_g)
        spec_g.loader.exec_module(gmod)
        assert len(gmod.DUEL_SPELLS) == 15
        for sa in gmod.DUEL_SPELLS:
            wins = sum(1 for sb in gmod.DUEL_SPELLS if gmod.resolve_duel_clash(sa, sb)[0] == 1)
            losses = sum(1 for sb in gmod.DUEL_SPELLS if gmod.resolve_duel_clash(sa, sb)[0] == -1)
            draws = sum(1 for sb in gmod.DUEL_SPELLS if gmod.resolve_duel_clash(sa, sb)[0] == 0)
            assert (wins, losses, draws) == (7, 7, 1), f"Unbalanced spell {sa}: {(wins, losses, draws)}"
        # Lore Easter egg check: Expelliarmus beats Avada Kedavra; Avada Kedavra pierces Protego
        assert gmod.resolve_duel_clash("expelliarmus", "avada")[0] == 1
        assert gmod.resolve_duel_clash("avada", "protego")[0] == 1

    bot.shutdown()


def test_guesssong_akinator_and_smart_reminders(cloud_jarvis, tmp_path):
    import json

    akin_calls = []
    song_ai_calls = []

    def fake_llm(msgs, **_kw):
        user_txt = " ".join(str(m.get("content") or "") for m in msgs)
        if "จัดลิสต์เพลง" in user_txt:
            song_ai_calls.append(msgs)
            if "ยุค 90" in user_txt:
                return json.dumps({
                    "songs": [
                        {
                            "title": "อยากได้ยินว่ารักกัน",
                            "artist": "อัสนี-วสันต์",
                            "query": "อยากได้ยินว่ารักกัน อัสนี วสันต์",
                            "distractors": [
                                {"title": "ด้วยรักและผูกพัน", "artist": "ธงไชย แมคอินไตย์"},
                                {"title": "ก้อนหินละเมอ", "artist": "Soul After Six"},
                                {"title": "คาใจ", "artist": "เจ เจตริน"},
                            ],
                        },
                        {
                            "title": "ก้อนหินละเมอ",
                            "artist": "Soul After Six",
                            "query": "ก้อนหินละเมอ Soul After Six",
                            "distractors": [
                                {"title": "อยากได้ยินว่ารักกัน", "artist": "อัสนี-วสันต์"},
                                {"title": "ใจสั่งมา", "artist": "โลโซ"},
                                {"title": "รักเธอทั้งหมดของหัวใจ", "artist": "พอล ภัทรพล"},
                            ],
                        },
                        {
                            "title": "ใจสั่งมา",
                            "artist": "โลโซ",
                            "query": "ใจสั่งมา โลโซ Official",
                            "distractors": [
                                {"title": "ซมซาน", "artist": "โลโซ"},
                                {"title": "รักคงยังไม่พอ", "artist": "เสือ ธนพล"},
                                {"title": "ฟ้า", "artist": "แทททูคัลเลอร์"},
                            ],
                        },
                        {
                            "title": "ซมซาน",
                            "artist": "โลโซ",
                            "query": "ซมซาน โลโซ Official",
                            "distractors": [
                                {"title": "ใจสั่งมา", "artist": "โลโซ"},
                                {"title": "คาใจ", "artist": "เจ เจตริน"},
                                {"title": "แค่ได้คิดถึง", "artist": "ญารินดา"},
                            ],
                        },
                    ]
                }, ensure_ascii=False)
            return "{}"
        akin_calls.append(msgs)
        if len(akin_calls) == 1:
            return json.dumps({"action": "ask", "question": "ตัวละครนี้มาจากอนิเมะญี่ปุ่นใช่ไหม?", "guess": "", "reason": "", "confidence": 20}, ensure_ascii=False)
        return json.dumps({"action": "guess", "question": "", "guess": "ไลท์ ยางามิ (Yagami Light)", "reason": "ใช้สมุด Death Note!", "confidence": 95}, ensure_ascii=False)

    bot = cloud_jarvis.JarvisCloudBot(
        token="fake-tok",
        llm_fn=fake_llm,
        data_path=tmp_path / "extra_games_state.json",
    )
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": str(tmp_path / "extra_games_state.json")})
    bot._application_id = "app_1"

    # Mock voice + music stack for /guesssong
    class FakeTrack:
        def __init__(self, title):
            self.title = title
            self.webpage_url = "https://yt.example/song"
            self.stream_url = "https://cdn.example/audio"
            self.duration = 210
            self.thumbnail = "https://cdn.example/thumb.jpg"

    bot._voice_mgr = MagicMock()
    bot._voice_mgr._vc = MagicMock()
    bot._voice_mgr._active_guild_id = "g1"
    mmgr = MagicMock()
    mmgr._extract.return_value = [FakeTrack("นะหน้าทอง")]
    bot._voice_mgr.music = mmgr

    responses, edits = [], []
    with patch.object(bot, "respond_interaction", side_effect=lambda *a, **kw: responses.append((a, kw)) or True), \
         patch.object(bot, "edit_interaction_response", side_effect=lambda *a, **kw: edits.append((a, kw)) or True), \
         patch.object(bot, "send_message") as mock_send:

        # 1. /guesssong: plays 16s snippet, awards +15 pts, and NEVER repeats songs until full genre bank is exhausted
        seen_titles = set()
        for r_i in range(8):
            bot.handle_interaction({"id": f"g_{r_i}", "token": f"tg_{r_i}", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "guesssong", "options": [{"name": "genre", "value": "thai"}]}})
            latest_qid = list(bot._games_mgr._song_quizzes.keys())[-1]
            seen_titles.add(bot._games_mgr._song_quizzes[latest_qid]["target"]["title"])
        assert len(seen_titles) == 8  # Zero repeats across 8 consecutive rounds!
        qid = list(bot._games_mgr._song_quizzes.keys())[-1]
        ans_idx = bot._games_mgr._song_quizzes[qid]["answer"]
        bot.handle_interaction({"id": "g2", "token": "tg2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:gsong:{qid}:ans:{ans_idx}"}})
        assert bot._games_mgr._song_quizzes[qid]["solved"] is True
        assert bot._scores["p1"]["points"] == 15
        mmgr.stop_quiz_clip.assert_called()

        # 1b. /guesssong custom concept: dynamically picks fresh AI-generated songs matching concept & 'Next' keeps same concept!
        bot.handle_interaction({"id": "gc1", "token": "tgc1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "guesssong", "options": [{"name": "concept", "value": "เพลงไทยยุค 90"}]}})
        qid_c1 = list(bot._games_mgr._song_quizzes.keys())[-1]
        q_c1 = bot._games_mgr._song_quizzes[qid_c1]
        assert q_c1["concept"] == "เพลงไทยยุค 90"
        assert q_c1["is_ai_song"] is True
        assert "ยุค 90" in edits[-1][1]["embed"]["footer"]["text"]
        assert len(song_ai_calls) >= 1
        bot.handle_interaction({"id": "gc_ans", "token": "tgc_ans", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:gsong:{qid_c1}:ans:{q_c1['answer']}"}})
        bot.handle_interaction({"id": "gc_next", "token": "tgc_next", "type": 3, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:gsong:{qid_c1}:next"}})
        qid_c2 = list(bot._games_mgr._song_quizzes.keys())[-1]
        q_c2 = bot._games_mgr._song_quizzes[qid_c2]
        assert qid_c2 != qid_c1
        assert q_c2["concept"] == "เพลงไทยยุค 90"
        assert q_c2["target"]["title"] != q_c1["target"]["title"]

        # 1c. /guesssong 'ost' fallback & truncated JSON salvage NEVER leak Thai pop ('วาสนาผู้ใด') into OST/Disney/Game
        bot.handle_interaction({"id": "gost1", "token": "tgost1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "guesssong", "options": [{"name": "genre", "value": "ost"}]}})
        q_ost = bot._games_mgr._song_quizzes[list(bot._games_mgr._song_quizzes.keys())[-1]]
        ost_titles = [o["title"] for o in q_ost["options"]]
        assert "วาสนาผู้ใด" not in ost_titles
        assert all(o.get("genre") == "ost" for o in q_ost["options"])

        import importlib.util as _ilu_s
        g_path_s = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_games.py"
        spec_gs = _ilu_s.spec_from_file_location("jarvis_cloud_games_salvage_test", str(g_path_s))
        assert spec_gs and spec_gs.loader
        gmod_s = _ilu_s.module_from_spec(spec_gs)
        spec_gs.loader.exec_module(gmod_s)
        trunc_json = '{"songs":[{"t":"Let It Go","a":"Idina Menzel","q":"Let It Go","d":["How Far I\'ll Go - Auli\'i","Circle of Life - Carmen","Remember Me - Miguel"]},{"t":"CutOff'
        salvaged = gmod_s.generate_ai_song_quiz_batch(lambda *_a, **_kw: trunc_json, "ดิสนีย์", count=6)
        assert len(salvaged) == 1 and salvaged[0]["title"] == "Let It Go" and len(salvaged[0]["distractors"]) == 3
        assert gmod_s._is_youtube_title_match("อีสานสตอรี่ (Isan Story)", "แพงอ้าย 2026 SOPHANA x Nutdao x Mild&Mint") is False
        assert gmod_s._is_youtube_title_match("แพงอ้าย", "แพงอ้าย 2026 SOPHANA x Nutdao x Mild&Mint") is True
        assert gmod_s._is_youtube_title_match("Let It Go (Frozen)", "Idina Menzel - Let It Go (from Frozen)") is True
        assert gmod_s._parse_clean_yt_song_meta("PURPEECH - กลัวว่าฉันจะไม่เสียใจ (Fear) [Official MV]", "PURPEECH Official") == ("กลัวว่าฉันจะไม่เสียใจ (Fear)", "PURPEECH")
        assert gmod_s._parse_clean_yt_song_meta("อกหัก - bodyslam【OFFICIAL MV】", "GMM GRAMMY OFFICIAL") == ("อกหัก", "bodyslam")

        fake_yt_entries = {
            "entries": [
                {"id": "v1", "title": "PURPEECH - กลัวว่าฉันจะไม่เสียใจ (Fear) [Official MV]", "channel": "PURPEECH Official", "duration": 295},
                {"id": "v2", "title": "MEYOU - อิจฉา [OFFICIAL MV]", "channel": "OfficialWhiteMusic", "duration": 283},
                {"id": "v3", "title": "อกหัก - bodyslam【OFFICIAL MV】", "channel": "GMM GRAMMY OFFICIAL", "duration": 272},
                {"id": "v4", "title": "tinn - ไกลหัวใจ [Official MV]", "channel": "HolyFox Records", "duration": 293},
                {"id": "v_bad", "title": "รวมเพลงเศร้า 1 ชั่วโมง Nonstop", "channel": "Mix", "duration": 3600},
                {"id": "v_pod", "title": "เรื่องเล่าก่อนนอนของคนอกหัก EP.12", "channel": "Story Podcast", "duration": 240},
            ]
        }
        import yt_dlp as _ytd
        with patch.object(_ytd, "YoutubeDL") as mock_ydl:
            mock_ydl.return_value.__enter__.return_value.extract_info.return_value = fake_yt_entries
            disc = gmod_s.discover_youtube_songs_for_concept("เพลงเศร้า / อกหัก", gkey="sad")
        assert len(disc) == 4
        assert all(d["query"].startswith("https://www.youtube.com/watch?v=") for d in disc)
        assert all(len(d["distractors"]) == 3 for d in disc)
        assert not any("รวมเพลง" in d["title"] for d in disc)

        # 2. /akinator: start -> ask -> answer yes -> guess Light -> win_jarvis
        bot.handle_interaction({"id": "a1", "token": "ta1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "akinator", "options": [{"name": "category", "value": "anime"}]}})
        aid = next(iter(bot._games_mgr._akinators.keys()))
        assert bot._games_mgr._akinators[aid]["phase"] == "asking"
        bot.handle_interaction({"id": "a2", "token": "ta2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:akin:{aid}:ans:yes"}})
        assert bot._games_mgr._akinators[aid]["phase"] == "guessing"
        assert "ไลท์" in bot._games_mgr._akinators[aid]["guess_name"]
        bot.handle_interaction({"id": "a3", "token": "ta3", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:akin:{aid}:win_jarvis"}})
        assert bot._games_mgr._akinators[aid]["phase"] == "finished"

        # 3. /remind + duration parser + voice command parser + firing notification
        import importlib.util as _ilu3
        g_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_games.py"
        spec_g = _ilu3.spec_from_file_location("jarvis_cloud_games_rem_test", str(g_path))
        assert spec_g and spec_g.loader
        gmod = _ilu3.module_from_spec(spec_g)
        spec_g.loader.exec_module(gmod)

        assert gmod.parse_duration_str("10m") == 600
        assert gmod.parse_duration_str("1 ชม 30 นาที") == 5400
        assert gmod.parse_duration_str("ครึ่งชั่วโมง") == 1800
        assert gmod.parse_voice_reminder_command("อีก 10 นาทีเตือนปิดแก๊สด้วย") == (600, "ปิดแก๊ส")
        assert gmod.parse_voice_reminder_command("เตือนอีก 30 วิ ให้ลงแรงก์") == (30, "ลงแรงก์")

        bot.handle_interaction({"id": "r1", "token": "tr1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "remind", "options": [{"name": "time", "value": "10m"}, {"name": "message", "value": "กินข้าว"}]}})
        rid = next(iter(bot._games_mgr._reminders.keys()))
        bot._games_mgr._fire_reminder(rid)
        mock_send.assert_called_once()
        assert "กินข้าว" in mock_send.call_args.kwargs["embed"]["description"]
        bot._voice_mgr.announce_tts.assert_called_once()

    bot.shutdown()


def test_voice_logs_join_switch_leave_and_mute_skip(cloud_jarvis, tmp_path):
    import json

    fn_path = tmp_path / "friend_names.json"
    fn_path.write_text(json.dumps({"friends": {"201": {"nickname": "พอร์ช"}}}, ensure_ascii=False), encoding="utf-8")

    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=lambda _m: "ok", data_path=tmp_path / "vlog_state.json")
    bot.configure({"token": "fake-tok", "owner_ids": "999", "data_path": str(tmp_path / "vlog_state.json"), "friend_names_path": str(fn_path)})
    bot._bot_user_id = "bot_1"
    bot.sync_guild_metadata(
        "g1",
        channels=[
            {"id": "log_ch", "name": "📡│ประวัติเข้าออกห้องเสียง", "type": 0},
            {"id": "vc_a", "name": "🎙️ ห้องโถงใหญ่", "type": 2},
            {"id": "vc_b", "name": "🍎 รังของลุค", "type": 2},
        ],
        roles=[],
    )
    assert bot._role_to_channel.get("voice_logs") == "log_ch"

    sent_logs = []
    bot._executor = MagicMock()
    bot._executor.submit.side_effect = lambda fn, *a, **kw: sent_logs.append((fn, a, kw))

    # 1. Startup GUILD_CREATE voice sync must NOT emit noisy join logs
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "201", "channel_id": "vc_a", "member": {"user": {"id": "201", "username": "porsh"}}}, announce_log=False)
    assert len(sent_logs) == 0

    # 2. Mute/unmute inside same VC must NOT emit duplicate logs
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "201", "channel_id": "vc_a", "self_mute": True, "member": {"user": {"id": "201", "username": "porsh"}}})
    assert len(sent_logs) == 0

    # 3. Switching VC emits switch embed with nickname & channels
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "201", "channel_id": "vc_b", "member": {"user": {"id": "201", "username": "porsh"}}})
    assert len(sent_logs) == 1
    emb_sw = sent_logs[-1][2]["embed"]
    assert "ย้ายห้องเสียง" in emb_sw["title"]
    assert "พอร์ช" in emb_sw["description"]
    assert "<#vc_a>" in emb_sw["description"] and "<#vc_b>" in emb_sw["description"]

    # 4. Leaving VC emits leave embed with time & duration
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "201", "channel_id": None, "member": {"user": {"id": "201", "username": "porsh"}}})
    assert len(sent_logs) == 2
    emb_lv = sent_logs[-1][2]["embed"]
    assert "ออกจากห้องเสียง" in emb_lv["title"]
    assert "<#vc_b>" in emb_lv["description"]
    assert "อยู่ในห้องรวม" in emb_lv["description"]

    # 5. Fresh join emits join embed
    bot.handle_voice_state_update({"guild_id": "g1", "user_id": "202", "channel_id": "vc_a", "member": {"user": {"id": "202", "username": "ตาล"}}})
    assert len(sent_logs) == 3
    emb_jn = sent_logs[-1][2]["embed"]
    assert "เข้าห้องเสียง" in emb_jn["title"]
    assert "ตาล" in emb_jn["description"] and "<#vc_a>" in emb_jn["description"]
    bot.shutdown()


def test_pubg_bet_table_and_housecup_voice_xp(cloud_jarvis, tmp_path):
    state_file = tmp_path / "pubg_bet_cup_state.json"
    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=lambda _m: "ok", data_path=state_file)
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": str(state_file)})
    bot._bot_user_id = "bot_1"
    bot.sync_guild_metadata(
        "g1",
        channels=[
            {"id": "vc_pubg", "name": "🪂┃แคมป์ PUBG", "type": 2},
            {"id": "vc_afk", "name": "💤┃ห้องพัก AFK", "type": 2},
        ],
        roles=[],
    )

    # Seed houses & starting points
    bot._user_houses = {"p1": "gryffindor", "p2": "slytherin"}
    bot._scores = {
        "p1": {"name": "พอร์ช", "points": 50, "correct": 2},
        "p2": {"name": "ตาล", "points": 50, "correct": 2},
    }

    responses = []
    with patch.object(bot, "respond_interaction", side_effect=lambda *a, **kw: responses.append((a, kw)) or True):
        # 1. /pubg Drop Roulette + reroll buttons
        bot.handle_interaction({
            "id": "pb1", "token": "tpb1", "type": 2, "channel_id": "c1", "guild_id": "g1",
            "member": {"user": {"id": "p1", "username": "พอร์ช"}},
            "data": {"name": "pubg", "options": [{"name": "map", "value": "erangel"}, {"name": "style", "value": "hot"}]},
        })
        pid = next(iter(bot._games_mgr._pubgs.keys()))
        assert bot._games_mgr._pubgs[pid]["map_key"] == "erangel"
        assert "Erangel" in responses[-1][1]["embed"]["title"]
        bot.handle_interaction({"id": "pb2", "token": "tpb2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:pubg:{pid}:all"}})
        assert bot._games_mgr._pubgs[pid]["rerolls"] == 1
        assert bot._games_mgr._pubgs[pid]["map_key"] != "erangel"

        # 2. /bet Prediction Table: place bets, reject cross-side & insufficient pts, lock, settle payout
        bot.handle_interaction({
            "id": "bt1", "token": "tbt1", "type": 2, "channel_id": "c1", "guild_id": "g1",
            "member": {"user": {"id": "founder_1", "username": "SANIOR"}},
            "data": {"name": "bet", "options": [{"name": "question", "value": "ตานี้จะได้กินไก่มั้ย?"}, {"name": "yes_label", "value": "กินไก่!"}, {"name": "no_label", "value": "กลับล็อบบี้"}]},
        })
        bid = next(iter(bot._games_mgr._bets.keys()))
        # p1 bets 25 on A; p2 bets 25 on B
        bot.handle_interaction({"id": "bt2", "token": "tbt2", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:bet:{bid}:place:a:25"}})
        bot.handle_interaction({"id": "bt3", "token": "tbt3", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p2", "username": "ตาล"}}, "data": {"custom_id": f"jarvis:bet:{bid}:place:b:25"}})
        assert bot._scores["p1"]["points"] == 25 and bot._scores["p2"]["points"] == 25
        # p1 cannot also bet on opposite side B
        bot.handle_interaction({"id": "bt_dup", "token": "tbt_dup", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:bet:{bid}:place:b:10"}})
        assert "ลงฝั่ง" in responses[-1][1]["content"]
        # p3 with 0 points cannot bet
        bot.handle_interaction({"id": "bt_poor", "token": "tbt_poor", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p3", "username": "เป๊ก"}}, "data": {"custom_id": f"jarvis:bet:{bid}:place:a:10"}})
        assert "แต้มไม่พอ" in responses[-1][1]["content"]
        # Non-host p1 cannot settle; host founder_1 locks and settles Side A win -> p1 gets full 50 pot (total 75)
        bot.handle_interaction({"id": "bt_no", "token": "tbt_no", "type": 3, "channel_id": "c1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"custom_id": f"jarvis:bet:{bid}:win:a"}})
        assert bot._games_mgr._bets[bid]["status"] == "open"
        bot.handle_interaction({"id": "bt_lk", "token": "tbt_lk", "type": 3, "channel_id": "c1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"custom_id": f"jarvis:bet:{bid}:lock"}})
        assert bot._games_mgr._bets[bid]["status"] == "locked"
        bot.handle_interaction({"id": "bt_win", "token": "tbt_win", "type": 3, "channel_id": "c1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"custom_id": f"jarvis:bet:{bid}:win:a"}})
        assert bot._games_mgr._bets[bid]["status"] == "settled"
        assert bot._scores["p1"]["points"] == 75 and bot._scores["p2"]["points"] == 25

        # 3. /housecup + Voice XP: non-AFK earns hours & +2 pts/10m, AFK earns 0, persisted across restart
        import time as _t
        bot.handle_voice_state_update({"guild_id": "g1", "user_id": "p1", "channel_id": "vc_pubg", "member": {"user": {"id": "p1", "username": "พอร์ช"}}}, announce_log=False)
        bot.handle_voice_state_update({"guild_id": "g1", "user_id": "p2", "channel_id": "vc_afk", "member": {"user": {"id": "p2", "username": "ตาล"}}}, announce_log=False)
        # Backdate join timestamps by 1250s (20m 50s -> 2 full 10-min chunks = +4 pts for p1, 0 for AFK p2)
        bot._voice_joined_at[("g1", "p1")] = _t.time() - 1250.0
        bot._voice_joined_at[("g1", "p2")] = _t.time() - 1250.0
        bot.handle_voice_state_update({"guild_id": "g1", "user_id": "p1", "channel_id": None, "member": {"user": {"id": "p1", "username": "พอร์ช"}}}, announce_log=False)
        bot.handle_voice_state_update({"guild_id": "g1", "user_id": "p2", "channel_id": None, "member": {"user": {"id": "p2", "username": "ตาล"}}}, announce_log=False)
        assert bot._voice_stats["p1"]["seconds"] >= 1245.0
        assert "p2" not in bot._voice_stats  # AFK channel never farms voice hours!
        assert bot._scores["p1"]["points"] == 79  # 75 + 4 voice XP pts!

        bot.handle_interaction({"id": "hc1", "token": "thc1", "type": 2, "channel_id": "c1", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "housecup"}})
        hc_desc = responses[-1][1]["embed"]["description"]
        assert "Gryffindor" in hc_desc and "พอร์ช" in hc_desc
        assert "👑 **🦁 Gryffindor**" in hc_desc

    bot.shutdown()

    # Verify voice_stats survived reload from state.json
    bot2 = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=lambda _m: "ok", data_path=state_file)
    bot2.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": str(state_file)})
    assert bot2._voice_stats["p1"]["seconds"] >= 1245.0
    bot2.shutdown()


def test_stark_tech_all_five_features(cloud_jarvis, tmp_path):
    import sys
    import threading
    state_file = tmp_path / "stark_tech_state.json"

    def fake_llm(msgs, **_kw):
        txt = " ".join(str(m.get("content") or "") for m in msgs)
        if "thai_reading" in txt:
            return '{"translated": "Cứu tôi với bạn ơi!", "thai_reading": "กึ๊ว โตย เหว่ย บ่าน เอย", "romanized": "Cuu toi voi ban oi!", "note": "ใช้เรียกเพื่อนเวียดนามมาชุบตอนล้ม"}'
        if "interpreter" in txt.lower() or "translate" in txt.lower():
            return "Hello everyone, let's drop Pochinki!"
        return "📰 พาดหัวเด็ด: ตี้ PUBG สิงห้องถึงตีสาม!\n💬 คำคมเด็ด: ตาสุดท้ายจริงๆ นะ"

    bot = cloud_jarvis.JarvisCloudBot(token="fake-tok", llm_fn=fake_llm, data_path=state_file)
    bot.configure({"token": "fake-tok", "owner_ids": "founder_1", "data_path": str(state_file)})
    bot._application_id = "app_1"
    bot.sync_guild_metadata(
        "g1",
        channels=[
            {"id": "c_pub", "name": "🤖┃สั่งเพลง-บอท", "type": 0},
            {"id": "c_priv", "name": "⚡┃arc-command", "type": 0},
        ],
        roles=[],
    )

    responses, edits, file_uploads = [], [], []
    with patch.object(bot, "respond_interaction", side_effect=lambda *a, **kw: responses.append((a, kw)) or True), \
         patch.object(bot, "edit_interaction_response", side_effect=lambda *a, **kw: edits.append((a, kw)) or True), \
         patch.object(bot, "edit_interaction_response_with_file", side_effect=lambda *a, **kw: file_uploads.append((a, kw)) or True):

        # 1. /matchscore: Vision mock awards points & enforces cooldown
        stmod = sys.modules[bot._stark_mgr.__class__.__module__]
        fake_match = {
            "is_match_screen": True,
            "game": "PUBG",
            "placement": 1,
            "players": [{"name": "SANIOR", "kills": 7, "damage": 940}, {"name": "Porsh", "kills": 0, "damage": 45}],
            "mvp": "SANIOR",
            "roast": "SANIOR แบกหลังหัก ส่วนพอร์ชถือว่าเดินเล่นชมวิวครับ!",
        }
        with patch.object(stmod, "analyze_match_screenshot", return_value=(True, "", fake_match)):
            bot.handle_interaction({
                "id": "ms1", "token": "tms1", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
                "member": {"user": {"id": "p1", "username": "พอร์ช"}},
                "data": {
                    "name": "matchscore",
                    "options": [{"name": "image", "value": "att_1"}],
                    "resolved": {"attachments": {"att_1": {"url": "https://cdn.discordapp.com/attachments/1/2/win.png", "content_type": "image/png"}}},
                },
            })
        assert bot._scores["p1"]["points"] == 32  # 25 (#1) + 7 kills
        assert "Chicken Dinner" in edits[-1][1]["embed"]["description"]

        # 2. /wanted & /prophet: real Pillow PNG poster generation & multipart upload
        bot.handle_interaction({
            "id": "w1", "token": "tw1", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
            "member": {"user": {"id": "p1", "username": "พอร์ช"}},
            "data": {
                "name": "wanted",
                "options": [{"name": "user", "value": "p2"}, {"name": "crime", "value": "ข้อหายิงว่าว 3 แม็กติด"}],
                "resolved": {"users": {"p2": {"id": "p2", "username": "ตาล", "avatar": ""}}},
            },
        })
        assert file_uploads[-1][0][1].startswith(b"\x89PNG\r\n\x1a\n")
        assert file_uploads[-1][0][2] == "wanted_p2.png"

        bot.handle_interaction({
            "id": "pr1", "token": "tpr1", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
            "member": {"user": {"id": "p1", "username": "พอร์ช"}},
            "data": {
                "name": "prophet",
                "options": [{"name": "user", "value": "p2"}, {"name": "headline", "value": "ช็อกฮอกวอตส์! ตาลโดดลงโพชินกิคนเดียว"}],
                "resolved": {"users": {"p2": {"id": "p2", "username": "ตาล", "avatar": ""}}},
            },
        })
        assert file_uploads[-1][0][1].startswith(b"\x89PNG\r\n\x1a\n")
        assert file_uploads[-1][0][2] == "prophet_p2.png"

        # 3 & 4. /recap (Voice Scribe) & /translate (Live Interpreter) inside VoiceManager
        v_path_st = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
        spec_vs = importlib.util.spec_from_file_location("jarvis_cloud_voice_stark_test", str(v_path_st))
        assert spec_vs and spec_vs.loader
        vmod = importlib.util.module_from_spec(spec_vs)
        spec_vs.loader.exec_module(vmod)
        vmgr = vmod.JarvisCloudVoiceManager(bot)
        vmgr._vc = MagicMock()
        vmgr._active_guild_id = "g1"
        vmgr._active_channel_id = "vc1"
        vmgr._active_text_channel_id = "c_pub"
        bot._voice_mgr = vmgr

        bot.handle_interaction({"id": "rc1", "token": "trc1", "type": 2, "channel_id": "c_pub", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "recap", "options": [{"name": "action", "value": "start"}]}})
        assert vmgr.scribe_status() == (True, 0)

        bot.handle_interaction({"id": "tr1", "token": "ttr1", "type": 2, "channel_id": "c_pub", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "translate", "options": [{"name": "target", "value": "en"}]}})
        assert vmgr._translate_target == "en"

        ack = vmod.synthesize_ack_chime_pcm()
        with patch.object(vmod, "transcribe_wav_groq", return_value="เฮ้ยทุกคนโดดโพชินกิกันเลย"), \
             patch.object(vmod, "synthesize_edge_tts_pcm48k", return_value=b"\x01\x00" * 400) as mock_etts, \
             patch.object(vmgr, "_play_pcm_blocking") as mock_play, \
             patch.object(bot, "send_message") as mock_send_sub:
            vmgr._process_utterance("p1", "พอร์ช", ack * 4)
        assert vmgr.scribe_status() == (True, 1)
        mock_etts.assert_called_once()
        mock_play.assert_called_once()
        assert "Pochinki" in mock_send_sub.call_args.kwargs["content"]

        # Voice stop command disables translator cleanly
        with patch.object(vmod, "transcribe_wav_groq", return_value="จราวิส ปิดโหมดแปล"), \
             patch.object(vmgr, "_play_pcm_blocking"), \
             patch.object(vmgr, "_speak_tts"):
            vmgr._process_utterance("p1", "พอร์ช", ack * 4)
        assert vmgr._translate_target is None

        bot.handle_interaction({"id": "rc2", "token": "trc2", "type": 2, "channel_id": "c_pub", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "recap", "options": [{"name": "action", "value": "stop"}]}})
        assert "พาดหัวเด็ด" in edits[-1][1]["embed"]["description"]
        assert vmgr.scribe_status() == (False, 0)

        # 5. /pc: strict security gates (non-owner blocked, public channel blocked, private stats + shutdown approval gate work)
        bot.handle_interaction({"id": "pc0", "token": "tpc0", "type": 2, "channel_id": "c_priv", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "pc", "options": [{"name": "action", "value": "stats"}]}})
        assert "สงวนสิทธิ์" in responses[-1][1]["content"]

        bot.handle_interaction({"id": "pc1", "token": "tpc1", "type": 2, "channel_id": "c_pub", "guild_id": "g1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"name": "pc", "options": [{"name": "action", "value": "stats"}]}})
        assert "ห้องลับส่วนตัว" in responses[-1][1]["content"]

        bot.handle_interaction({"id": "pc2", "token": "tpc2", "type": 2, "channel_id": "c_priv", "guild_id": "g1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"name": "pc", "options": [{"name": "action", "value": "stats"}]}})
        assert "CPU" in responses[-1][1]["embed"]["description"] and "RAM" in responses[-1][1]["embed"]["description"]

        bot.handle_interaction({"id": "pc3", "token": "tpc3", "type": 2, "channel_id": "c_priv", "guild_id": "g1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"name": "pc", "options": [{"name": "action", "value": "shutdown_timer"}, {"name": "minutes", "value": 45}]}})
        aid = next(iter(bot._stark_mgr._pending_pc_actions.keys()))
        bot.handle_interaction({"id": "pc4", "token": "tpc4", "type": 3, "channel_id": "c_priv", "guild_id": "g1", "member": {"user": {"id": "founder_1", "username": "SANIOR"}}, "data": {"custom_id": f"jarvis:pc:{aid}:cancel"}})
        assert "ยกเลิกคำสั่ง" in responses[-1][1]["embed"]["title"]

        # 6. SEA Languages (vi/ms/etc.) + /say pronunciation coach (Thai reading + MP3 + VC replay button)
        assert stmod.TRANSLATE_LANG_CONFIG["vi"]["voice"] == "vi-VN-NamMinhNeural"
        assert stmod.TRANSLATE_LANG_CONFIG["ms"]["voice"] == "ms-MY-OsmanNeural"
        assert len(stmod.TRANSLATE_LANG_CONFIG) == 13

        bot.handle_interaction({"id": "tr_ms", "token": "ttr_ms", "type": 2, "channel_id": "c_pub", "guild_id": "g1", "member": {"user": {"id": "p1", "username": "พอร์ช"}}, "data": {"name": "translate", "options": [{"name": "target", "value": "ms"}]}})
        assert vmgr._translate_target == "ms"
        vmgr.set_translate_mode(None)

        spoke_calls = []
        spoke_ev = threading.Event()

        def fake_speak_foreign(text_arg, voice_arg, raw_flag=True, **_kw):
            spoke_calls.append((text_arg, voice_arg, raw_flag))
            spoke_ev.set()
            return True

        with patch.object(stmod, "synthesize_edge_mp3_bytes", return_value=b"ID3FAKE_MP3_BYTES"), \
             patch.object(vmgr, "speak_foreign_tts", side_effect=fake_speak_foreign):
            bot.handle_interaction({
                "id": "say1", "token": "tsay1", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
                "member": {"user": {"id": "p1", "username": "พอร์ช"}},
                "data": {"name": "say", "options": [{"name": "lang", "value": "vi"}, {"name": "text", "value": "ชุบหน่อยเพื่อน"}, {"name": "voice", "value": True}]},
            })
            assert spoke_ev.wait(timeout=2.0)
            assert file_uploads[-1][0][1] == b"ID3FAKE_MP3_BYTES"
            assert file_uploads[-1][1]["mime_type"] == "audio/mpeg"
            say_desc = file_uploads[-1][1]["embed"]["description"]
            assert "Cứu tôi với bạn ơi!" in say_desc
            assert "กึ๊ว โตย เหว่ย บ่าน เอย" in say_desc
            assert spoke_calls[-1] == ("Cứu tôi với bạn ơi!", "vi-VN-NamMinhNeural", True)

            # Replay button
            spoke_ev.clear()
            sid = next(iter(bot._stark_mgr._say_cache.keys()))
            bot.handle_interaction({
                "id": "say2", "token": "tsay2", "type": 3, "channel_id": "c_pub", "guild_id": "g1",
                "member": {"user": {"id": "p1", "username": "พอร์ช"}},
                "data": {"custom_id": f"jarvis:say:{sid}:speak"},
            })
            assert spoke_ev.wait(timeout=2.0)
            assert len(spoke_calls) == 2

        # 7. Expressive Gemini Charon laughs + Gemini Live real-time 24k->48k AudioSource & turn builder
        assert "ฮ่าๆๆ" in vmod.sanitize_text_for_speech("มึงกากจัด 5555")
        assert "1555" in vmod.sanitize_text_for_speech("ปี 1555")
        assert "ซาเหนี่ย" in vmod.sanitize_text_for_speech("ว่าไง SANIOR")

        ssrc = vmod._StreamingPCM48kAudioSource()
        assert ssrc.is_opus() is False
        # Push an unaligned odd-length chunk followed by completing byte across 1,920 samples (960*2)
        chunk24 = b"\x00\x04" * 1920
        ssrc.push_pcm24k_mono(chunk24[:1001])
        ssrc.push_pcm24k_mono(chunk24[1001:])
        assert ssrc.total_pcm24_bytes == len(chunk24)
        ssrc.mark_finished()
        frames = []
        while True:
            fr = ssrc.read()
            if not fr:
                break
            assert len(fr) == 3840
            frames.append(fr)
        assert len(frames) == 4  # 1920 @ 24k mono -> 3840 @ 48k stereo -> 4 frames of 960 stereo samples

        bot._vibe_mode = "savage"
        live_chat = bot.prepare_live_voice_turn("g1", "vc1", "c_pub", "p1", "พอร์ช", "กูยิงแม่นสุดแล้ว")
        assert live_chat is not None and live_chat["mode"] == "savage" and "พอร์ช" in live_chat["prompt_text"]
        assert bot.prepare_live_voice_turn("g1", "vc1", "c_pub", "p1", "พอร์ช", "วันนี้ราคาทองเท่าไหร่") is None

        vmgr.shutdown()
    bot.shutdown()


def test_gang_lore_speaker_lock_and_hallucination_filter(cloud_jarvis, tmp_path):
    from collections import deque

    v_path = CLOUD_JARVIS_PATH.parent / "jarvis_cloud_voice.py"
    spec_v = importlib.util.spec_from_file_location("jarvis_cloud_voice_lore_test", str(v_path))
    assert spec_v and spec_v.loader
    vmod = importlib.util.module_from_spec(spec_v)
    spec_v.loader.exec_module(vmod)

    bot = cloud_jarvis.JarvisCloudBot(llm_fn=lambda msgs: "ฮ่าๆ มึงสิกาก")
    bot.configure({
        "token": "fake-bot-token",
        "owner_ids": "623089806188216330",
        "data_path": str(tmp_path / "state.json"),
    })
    with bot._lock:
        bot._user_memories = {
            "623089806188216330": {"nickname": "", "facts": ["ผู้ใหญ่ลี ชื่อการ์ด"]},
            "1113805753724174337": {"nickname": "ตาล", "facts": ["แฟนตาลชื่อแบงก์กับมด"]},
            "1521926185679065114": {"nickname": "การ์ด", "facts": []},
        }
        bot._friend_history["c_voice"] = deque([
            {"u": "[Voice] [คุณ ตาล]: ทดสอบ", "a": "ว่าไงครับคุณตาล"},
        ], maxlen=10)

    # 1. Cross-member fact ('แฟนตาลชื่อแบงก์กับมด') must be injected even when การ์ด asks in Live voice
    turn_card = bot.prepare_live_voice_turn("g1", "vc1", "c_voice", "1521926185679065114", "ผู้ใหญ่ลี", "สรุปแฟนตาลชื่ออะไร")
    assert turn_card is not None
    assert "แฟนตาลชื่อแบงก์กับมด" in turn_card["prompt_text"]
    assert "[ผู้พูดตัวจริงรอบนี้: การ์ด (เพื่อน" in turn_card["prompt_text"]
    assert turn_card["prompt_text"].rstrip().endswith("[การ์ด]: สรุปแฟนตาลชื่ออะไร")

    # 2. Standard server context note also receives gang lore cleanly
    ctx_note = bot._build_server_context_note("g1", channel_id="c_voice", requester_id="1521926185679065114", is_owner=False)
    assert "ตาล: แฟนตาลชื่อแบงก์กับมด" in ctx_note

    # 3. Friend reply sanitization strips accidental 'ท่าน <friend>' while preserving normal owner address
    sanitized_friend = bot._finalize_voice_reply(
        "vc1", "c_voice", "1113805753724174337", "ต.ตาล", "ว่าไง", "[คุณ ตาล]: ว่าไง",
        "ดูเหมือนท่าน ตาล กำลังหัวร้อนนะครับ", is_owner=False, savage_on=False,
    )
    assert "ท่าน ตาล" not in sanitized_friend
    assert "คุณตาล" in sanitized_friend

    # 4. Non-Thai Whisper noise filter rejects Icelandic/Cyrillic hallucinations while keeping Thai & ASCII English
    assert vmod.is_whisper_hallucination("Lífaneinn nánpengja ef það eru vokan á múl.") is True
    assert vmod.is_whisper_hallucination("แฟนตาลชื่ออะไร") is False
    assert vmod.is_whisper_hallucination("play linkin park") is False

    # 5. /vibe and voice vibe toggle are strictly locked to owner only
    assert "vibe" not in cloud_jarvis.PUBLIC_COMMANDS
    responses = []
    bot.respond_interaction = lambda iid, itok, **kw: responses.append(kw)
    bot.set_vibe_mode("savage")
    # Friend attempting /vibe -> blocked cleanly, stays savage
    bot.handle_interaction({
        "id": "v_fr", "token": "tv_fr", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
        "member": {"user": {"id": "1113805753724174337", "username": "ตาล"}},
        "data": {"name": "vibe", "options": [{"name": "mode", "value": "classy"}]},
    })
    assert "สงวนสิทธิ์" in responses[-1]["content"]
    assert bot._is_savage_mode() is True
    # Owner using /vibe -> allowed
    bot.handle_interaction({
        "id": "v_own", "token": "tv_own", "type": 2, "channel_id": "c_pub", "guild_id": "g1",
        "member": {"user": {"id": "623089806188216330", "username": "SANIOR"}},
        "data": {"name": "vibe", "options": [{"name": "mode", "value": "classy"}]},
    })
    assert bot._is_savage_mode() is False

    # Voice toggle: friend blocked, owner allowed
    vmgr = vmod.JarvisCloudVoiceManager(bot)
    bot._voice_mgr = vmgr
    ack = vmod.synthesize_ack_chime_pcm()
    with patch.object(vmgr, "_play_pcm_blocking"), patch.object(vmgr, "_speak_tts") as mock_tts:
        with patch.object(vmod, "transcribe_wav_groq", return_value="จาวิส เปิดโหมดปากแซ่บ"):
            vmgr._process_utterance("1113805753724174337", "ตาล", ack * 4)
        assert bot._is_savage_mode() is False
        assert "สงวนสิทธิ์" in mock_tts.call_args.args[0]
        with patch.object(vmod, "transcribe_wav_groq", return_value="จาวิส เปิดโหมดปากแซ่บ"):
            vmgr._process_utterance("623089806188216330", "SANIOR", ack * 4)
        assert bot._is_savage_mode() is True
        mock_tts.reset_mock()
        # Casual utterance WITHOUT 'จราวิส' at start/end must be ignored cleanly
        with patch.object(vmod, "transcribe_wav_groq", return_value="กูว่าตานี้มึงกากจัด"):
            vmgr._process_utterance("1113805753724174337", "ตาล", ack * 4)
        mock_tts.assert_not_called()
        # Trailing wake word triggers savage roast immediately
        with patch.object(vmod, "transcribe_wav_groq", return_value="กูว่าตานี้มึงกากจัด จราวิส"):
            vmgr._process_utterance("1113805753724174337", "ตาล", ack * 4)
        mock_tts.assert_called_once()

    # 6. Fast Groq whisper-large-v3 primary STT + Gemini override + Gemini Live wake-ping & TTS fallback
    assert vmod.extract_voice_wake_command("จาวิทย์มันหูดีป่ะ") == (True, "มันหูดีป่ะ")
    assert vmod.extract_voice_wake_command("เจ้าวิทย์แฟนตาลชื่ออะไร") == (True, "แฟนตาลชื่ออะไร")
    assert vmod.extract_voice_wake_command("จาวิน กี่โมงแล้ว") == (True, "กี่โมงแล้ว")
    assert vmod.SILENCE_HANG_SEC >= 0.60
    assert vmod.VOICE_STT_PROVIDER == "groq"
    assert vmod.VOICE_STT_MODEL == "whisper-large-v3"
    quiet_pcm = (b"\x40\x01" + b"\xc0\xfe") * 12000  # quiet ~320 RMS stereo 48kHz
    wav_boosted = vmod.pcm48k_stereo_to_wav16k_mono(quiet_pcm)
    assert wav_boosted.startswith(b"RIFF")

    groq_calls = []
    with patch.object(vmod, "_transcribe_wav_gemini_with_status", return_value=(True, "จาวิส เอาดีๆ")) as mock_gem, \
         patch.object(vmod, "transcribe_wav_groq", side_effect=lambda b, **_kw: groq_calls.append(b) or "groq-fast"):
        assert vmod.transcribe_voice_audio(wav_boosted) == "groq-fast"
        mock_gem.assert_not_called()
        assert len(groq_calls) == 1

    # Bare wake-ping ('จาวิส') also builds a Gemini Live turn payload cleanly
    bare_turn = bot.prepare_live_voice_turn("g1", "vc1", "c_voice", "623089806188216330", "SANIOR", "")
    assert bare_turn is not None and "(เรียกชื่อ)" == bare_turn["clean"]

    # When REST Gemini TTS returns empty (e.g. 429), synthesize_tts_pcm48k falls back to Gemini Live TTS before Edge-TTS
    with patch.object(vmod, "synthesize_gemini_tts_pcm48k", return_value=b""), \
         patch.object(vmod, "_synthesize_gemini_live_tts_pcm48k", return_value=b"GEMINI_LIVE_PCM") as mock_live_tts, \
         patch.object(vmod, "synthesize_edge_tts_pcm48k", return_value=b"EDGE_PCM") as mock_edge_tts:
        assert vmod.synthesize_tts_pcm48k("รับสายครับท่าน") == b"GEMINI_LIVE_PCM"
        mock_live_tts.assert_called_once()
        mock_edge_tts.assert_not_called()

    # 7. Speaker-locked 10s Continued Conversation follow-up:
    #    SANIOR triggers once -> friend talking without wake word is ignored (does not steal window) -> SANIOR continues within 10s without repeating 'จาวิส'
    assert vmod.FOLLOWUP_WINDOW_SEC == 10.0
    vmgr_fu = vmod.JarvisCloudVoiceManager(bot)
    bot._voice_mgr = vmgr_fu
    with patch.object(vmgr_fu, "_play_pcm_blocking"), patch.object(vmgr_fu, "_speak_tts") as mock_fu_tts:
        with patch.object(vmod, "transcribe_wav_groq", return_value="จาวิส"):
            vmgr_fu._process_utterance("623089806188216330", "SANIOR", ack * 4)
        assert mock_fu_tts.call_count == 1
        assert vmgr_fu._followup_uid == "623089806188216330"

        # Another friend talks casually during those 10s -> ignored cleanly AND keeps owner's follow-up window intact
        with patch.object(vmod, "transcribe_wav_groq", return_value="คืนนี้เล่นเกมอะไรกันดี"):
            vmgr_fu._process_utterance("1113805753724174337", "ตาล", ack * 4)
        assert mock_fu_tts.call_count == 1
        assert vmgr_fu._followup_uid == "623089806188216330"

        # Same speaker continues within 10s without repeating 'จาวิส' -> answered immediately!
        with patch.object(vmod, "transcribe_wav_groq", return_value="แฟนตาลชื่ออะไรนะ"):
            vmgr_fu._process_utterance("623089806188216330", "SANIOR", ack * 4)
        assert mock_fu_tts.call_count == 2

        # Once the 10s window expires, casual talk without 'จาวิส' is ignored again
        vmgr_fu._followup_until = 0.0
        with patch.object(vmod, "transcribe_wav_groq", return_value="คุยเล่นเฉยๆ นะ"):
            vmgr_fu._process_utterance("623089806188216330", "SANIOR", ack * 4)
        assert mock_fu_tts.call_count == 2
    vmgr_fu.shutdown()

    # 8. Always boots in 'classy' (ผู้ดี) even if previous session left 'vibe_mode': 'savage' in state.json
    stale_path = tmp_path / "stale_vibe.json"
    stale_path.write_text('{"vibe_mode": "savage"}', encoding="utf-8")
    boot_bot = cloud_jarvis.JarvisCloudBot(llm_fn=lambda msgs: "ครับท่าน")
    boot_bot.configure({"token": "fake-bot-token", "owner_ids": "623089806188216330", "data_path": str(stale_path)})
    assert boot_bot._is_savage_mode() is False

    # 9. Live base instructions never tell the model to spell 'J.A.R.V.I.S.', and memory-save phrases route to tools
    assert "J.A.R.V.I.S." not in boot_bot.get_live_voice_base_instruction("classy")
    assert "J.A.R.V.I.S." not in boot_bot.get_live_voice_base_instruction("savage")
    assert "เจ เอ อาร์ วี ไอ เอส" in boot_bot.get_live_voice_base_instruction("classy")
    assert vmod.sanitize_text_for_speech("ผมคือ J-A-R-V-I-S และ เจ เอ อาร์ วี ไอ เอส") == "ผมคือ จาวิส และ จาวิส"
    assert boot_bot.prepare_live_voice_turn("g1", "vc1", "c_voice", "1113805753724174337", "ตาล", "ฝากจำหน่อยว่าพรุ่งนี้มีแข่ง") is None
    assert boot_bot.prepare_live_voice_turn("g1", "vc1", "c_voice", "1113805753724174337", "ตาล", "อย่าลืมนะว่าพอร์ชชอบกินชาไทย") is None
    assert boot_bot.prepare_live_voice_turn("g1", "vc1", "c_voice", "1113805753724174337", "ตาล", "เมมไว้เลยว่าเป๊กแพ้ทางม้า") is None
    boot_bot.shutdown()

    vmgr.shutdown()
    bot.shutdown()






