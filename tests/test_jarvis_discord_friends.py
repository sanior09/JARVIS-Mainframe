"""
Unit tests for modules/jarvis_discord_friends.py & Two-Tier Public Hangout Access Control.
Verifies:
- Feature A: /party RSVP cards & /pick randomizer/team splitter
- Feature B: /poll interactive button voting & live percentages
- Feature C: Friend Safe-Chat isolation (zero access to owner _chat_handler/OS tools,
  strict per-user cooldown & daily quota cap, blocked in DMs/private channels)
"""

from unittest.mock import MagicMock, patch

import pytest

from modules.jarvis_discord_adapter import JarvisDiscordAdapter, SLASH_COMMAND_DEFINITIONS
from modules.jarvis_discord_friends import (
    FRIEND_SAFE_SYSTEM_PROMPT,
    JarvisDiscordFriends,
    build_pick_embed,
)


def test_slash_commands_include_party_pick_poll():
    names = {c["name"] for c in SLASH_COMMAND_DEFINITIONS}
    assert {"party", "pick", "poll", "sort", "trivia", "leaderboard", "announce"}.issubset(names)
    assert len(names) == 13


def test_feature_a_party_rsvp_lifecycle_and_toggle():
    friends = JarvisDiscordFriends()
    friends.initialize()

    embed, comps = friends.create_party(game="Valorant", host_id="u_host", time_str="21:00", note="แรงค์ชิลๆ")
    assert "Valorant" in embed["title"]
    assert "<@u_host>" in embed["fields"][0]["value"]
    pid = comps[0]["components"][0]["custom_id"].split(":")[2]

    # Friend joins
    e2, _ = friends.handle_party_rsvp(pid, "u_friend1", "join")
    assert "(2)" in e2["fields"][0]["name"]
    assert "<@u_friend1>" in e2["fields"][0]["value"]

    # Friend switches to maybe
    e3, _ = friends.handle_party_rsvp(pid, "u_friend1", "maybe")
    assert "(1)" in e3["fields"][0]["name"]
    assert "(1)" in e3["fields"][1]["name"]
    assert "<@u_friend1>" in e3["fields"][1]["value"]

    # Clicking same bucket again toggles off
    e4, _ = friends.handle_party_rsvp(pid, "u_friend1", "maybe")
    assert "(0)" in e4["fields"][1]["name"]


def test_feature_a_pick_one_and_teams():
    one_embed = build_pick_embed("Valorant, Apex, Minecraft", mode="one")
    assert "ผลการสุ่มเลือก" in one_embed["title"]
    assert any(g in one_embed["description"] for g in ("Valorant", "Apex", "Minecraft"))

    team_embed = build_pick_embed("Alice, Bob, Charlie, Dave, Eve", mode="teams")
    assert "แบ่งทีม" in team_embed["title"]
    assert len(team_embed["fields"]) == 2
    assert "(3)" in team_embed["fields"][0]["name"]
    assert "(2)" in team_embed["fields"][1]["name"]

    err_embed = build_pick_embed("OnlyOne", mode="one")
    assert "น้อยเกินไป" in err_embed["title"]


def test_feature_b_poll_vote_switch_and_unvote():
    friends = JarvisDiscordFriends()
    friends.initialize()

    embed, comps, err = friends.create_poll("เย็นนี้กินไรดี", "ชาบู, หมูกระทะ, ส้มตำ", author_id="u1")
    assert err == ""
    assert len(comps[0]["components"]) == 3
    poll_id = comps[0]["components"][0]["custom_id"].split(":")[2]

    # u1 votes option 0 -> 100%
    e1, _ = friends.handle_poll_vote(poll_id, "u1", 0)
    assert "100%" in e1["description"]
    assert "1 โหวต" in e1["description"]

    # u2 votes option 1 -> 50% / 50%
    e2, _ = friends.handle_poll_vote(poll_id, "u2", 1)
    assert "50%" in e2["description"]
    assert "รวมทั้งหมด 2 โหวต" in e2["footer"]["text"]

    # u2 switches to option 0 -> 100% on option 0
    e3, _ = friends.handle_poll_vote(poll_id, "u2", 0)
    assert "2 โหวต" in e3["description"]

    # u2 clicks option 0 again -> unvotes -> total 1
    e4, _ = friends.handle_poll_vote(poll_id, "u2", 0)
    assert "รวมทั้งหมด 1 โหวต" in e4["footer"]["text"]

    # < 2 options returns clean error
    bad_embed, _, bad_err = friends.create_poll("Test", "OnlyOne", author_id="u1")
    assert bad_embed is None
    assert bad_err


def test_feature_c_friend_safe_chat_cooldown_and_daily_cap():
    llm_mock = MagicMock(return_value="สวัสดีครับคุณ Beam ยินดีที่ได้คุยกันครับ")
    friends = JarvisDiscordFriends(safe_llm_fn=llm_mock)
    friends.initialize(config={"friend_cooldown_sec": 30, "friend_daily_limit": 2})

    # 1st message succeeds
    reply1, called1 = friends.generate_friend_reply("ch_hang", "u_beam", "Beam", "แนะนำเกมหน่อย", now_ts=1000.0)
    assert called1 is True
    assert "Beam" in reply1
    assert llm_mock.call_count == 1
    sent_messages = llm_mock.call_args.args[0]
    assert sent_messages[0]["role"] == "system"
    assert sent_messages[0]["content"] == FRIEND_SAFE_SYSTEM_PROMPT

    # Immediate 2nd message within 30s -> blocked by cooldown (0 LLM calls!)
    reply2, called2 = friends.generate_friend_reply("ch_hang", "u_beam", "Beam", "ถามอีกข้อ", now_ts=1005.0)
    assert called2 is False
    assert "วินาที" in reply2
    assert llm_mock.call_count == 1

    # Different friend at t=1006 succeeds (uses 2nd of 2 daily quota)
    _, called3 = friends.generate_friend_reply("ch_hang", "u_earth", "Earth", "หวัดดีบอท", now_ts=1006.0)
    assert called3 is True
    assert llm_mock.call_count == 2

    # 3rd message after cooldown -> blocked by global daily cap (2/2)!
    reply4, called4 = friends.generate_friend_reply("ch_hang", "u_beam", "Beam", "อีกที", now_ts=1050.0)
    assert called4 is False
    assert "ครบ 2 ครั้ง" in reply4
    assert llm_mock.call_count == 2


def test_two_tier_security_isolation_blocks_friends_from_owner_brain_and_tools():
    owner_chat_mock = MagicMock(return_value="OWNER_MAINFRAME_SHOULD_NOT_BE_CALLED")
    friend_llm_mock = MagicMock(return_value="สวัสดีครับคุณ FriendBot ผมตอบได้เฉพาะเรื่องทั่วไปนะครับ")

    adapter = JarvisDiscordAdapter(chat_handler=owner_chat_mock, token="fake-token")
    adapter.friends._safe_llm_fn = friend_llm_mock
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "owner_ids": "owner_999",
            "automation_config": {
                "channels": {
                    "command_center": "ch_private_cmd",
                    "hangout_general": "ch_pub_hangout",
                    "hangout_games": "ch_pub_games",
                }
            },
            "friends_config": {"friend_cooldown_sec": 0, "friend_daily_limit": 50},
        }
    )
    adapter._bot_user_id = "bot_111"

    fake_rest = MagicMock()
    fake_rest.status_code = 200
    fake_rest.content = b'{"id": "m1"}'
    fake_rest.json.return_value = {"id": "m1"}

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req:
        # 1. Friend in DM -> completely ignored (no chat_handler, no friend_llm)
        adapter._process_incoming_message({
            "id": "m_dm",
            "channel_id": "dm_stranger",
            "guild_id": None,
            "author": {"id": "friend_1", "username": "Friend1", "bot": False},
            "content": "<@bot_111> ล็อกคอมให้หน่อย",
        })
        owner_chat_mock.assert_not_called()
        friend_llm_mock.assert_not_called()

        # 2. Friend in private channel -> completely ignored
        adapter._process_incoming_message({
            "id": "m_priv",
            "channel_id": "ch_private_cmd",
            "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Friend1", "bot": False},
            "content": "<@bot_111> !screenshot",
        })
        owner_chat_mock.assert_not_called()
        friend_llm_mock.assert_not_called()

        # 3. Friend in hangout WITHOUT mention -> ignored (doesn't butt into friend banter)
        adapter._process_incoming_message({
            "id": "m_chatter",
            "channel_id": "ch_pub_hangout",
            "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Friend1", "bot": False},
            "content": "คืนนี้ลงแรงค์กันไหมทุกคน",
        })
        friend_llm_mock.assert_not_called()

        # 4. Friend in hangout WITH mention trying !clear -> routed ONLY to safe chat, NEVER clears or calls owner_chat_mock!
        adapter._process_incoming_message({
            "id": "m_mention",
            "channel_id": "ch_pub_hangout",
            "guild_id": "g1",
            "author": {"id": "friend_1", "username": "Friend1", "bot": False},
            "content": "<@bot_111> !clear",
        })
        owner_chat_mock.assert_not_called()
        friend_llm_mock.assert_called_once()
        # Ensure bulk-delete was NEVER called!
        assert not any("/bulk-delete" in c.kwargs["url"] for c in mock_req.call_args_list)

        # 5. Friend can run /party and click RSVP buttons in public channel
        adapter._process_interaction({
            "id": "int_p1",
            "token": "tok_p1",
            "type": 2,
            "channel_id": "ch_pub_games",
            "guild_id": "g1",
            "member": {"user": {"id": "friend_1"}},
            "data": {"name": "party", "options": [{"name": "game", "value": "Apex"}, {"name": "time", "value": "22:00"}]},
        })
        party_payload = mock_req.call_args.kwargs["json"]
        assert party_payload["type"] == 4
        assert "Apex" in party_payload["data"]["embeds"][0]["title"]
        join_custom_id = party_payload["data"]["components"][0]["components"][0]["custom_id"]

        # Another friend clicks "ไปด้วย" -> updates card in place (type=7)
        adapter._process_interaction({
            "id": "int_p2",
            "token": "tok_p2",
            "type": 3,
            "channel_id": "ch_pub_games",
            "guild_id": "g1",
            "member": {"user": {"id": "friend_2"}},
            "data": {"custom_id": join_custom_id},
        })
        update_payload = mock_req.call_args.kwargs["json"]
        assert update_payload["type"] == 7
        assert "<@friend_2>" in update_payload["data"]["embeds"][0]["fields"][0]["value"]

        # 6. Friend tries owner /pc or owner approve button -> rejected ephemerally (flags=64)
        for bad_interaction in (
            {
                "id": "int_bad1",
                "token": "tok_b1",
                "type": 2,
                "channel_id": "ch_pub_hangout",
                "guild_id": "g1",
                "member": {"user": {"id": "friend_1"}},
                "data": {"name": "pc", "options": [{"name": "action", "value": "lock"}]},
            },
            {
                "id": "int_bad2",
                "token": "tok_b2",
                "type": 3,
                "channel_id": "ch_pub_hangout",
                "guild_id": "g1",
                "member": {"user": {"id": "friend_1"}},
                "data": {"custom_id": "jarvis:approve:req_secret"},
            },
        ):
            adapter._process_interaction(bad_interaction)
            rej = mock_req.call_args.kwargs["json"]
            assert rej["type"] == 4
            assert rej["data"]["flags"] == 64

    adapter.shutdown(timeout=1.0)


def test_item3_hogwarts_sorting_hat_assigns_role_swaps_old_and_persists(tmp_path):
    mock_adapter = MagicMock()
    mock_adapter.assign_role.return_value = True
    mock_adapter.remove_role.return_value = True
    data_file = tmp_path / "friends_data.json"

    friends = JarvisDiscordFriends(adapter=mock_adapter)
    friends.initialize(config={"data_path": str(data_file)})
    mapped = friends.sync_house_roles([
        {"id": "r_gryf", "name": "🦁 Gryffindor"},
        {"id": "r_slyth", "name": "🐍 Slytherin"},
        {"id": "r_rav", "name": "🦅 Ravenclaw"},
        {"id": "r_huff", "name": "🦡 Hufflepuff"},
        {"id": "r_friend", "name": "🛡️ เพื่อนซี้"},
    ])
    assert mapped == {
        "gryffindor": "r_gryf",
        "slytherin": "r_slyth",
        "ravenclaw": "r_rav",
        "hufflepuff": "r_huff",
    }

    embed = friends.sort_user_into_house(guild_id="g1", user_id="u_harry", choice="ravenclaw")
    assert "Ravenclaw" in embed["title"]
    assert "<@&r_rav>" in embed["description"]
    mock_adapter.assign_role.assert_called_once_with("g1", "u_harry", "r_rav")
    # Removed other 3 house roles, never touched r_friend!
    removed_roles = {c.args[2] for c in mock_adapter.remove_role.call_args_list}
    assert removed_roles == {"r_gryf", "r_slyth", "r_huff"}
    assert "r_friend" not in removed_roles

    # Reload into a new instance -> persists house assignment
    friends2 = JarvisDiscordFriends()
    friends2.initialize(config={"data_path": str(data_file)})
    assert friends2._user_houses["u_harry"] == "ravenclaw"


def test_item4_trivia_gameplay_scoring_and_leaderboard_persistence(tmp_path):
    data_file = tmp_path / "trivia_data.json"
    friends = JarvisDiscordFriends()
    friends.initialize(config={"data_path": str(data_file)})
    friends._user_houses["u_winner"] = "gryffindor"

    embed, comps = friends.create_trivia(category="marvel")
    assert "Trivia Challenge" in embed["title"]
    first_btn_id = comps[0]["components"][0]["custom_id"]
    tid = first_btn_id.split(":")[2]
    correct_idx = friends._trivias[tid]["answer"]
    wrong_idx = (correct_idx + 1) % 4

    # Wrong answer gives ephemeral hint and does NOT solve question
    w_res = friends.handle_trivia_answer(tid, "u_other", "Other", wrong_idx)
    assert w_res["status"] == "wrong"
    assert friends._trivias[tid]["solved"] is False

    # Same user cannot answer twice on same question
    dup_res = friends.handle_trivia_answer(tid, "u_other", "Other", correct_idx)
    assert dup_res["status"] == "already_answered"

    # Another user answers correctly -> +10 pts, solved, next button shown
    ok_res = friends.handle_trivia_answer(tid, "u_winner", "Winner", correct_idx)
    assert ok_res["status"] == "correct"
    assert ok_res["points"] == 10
    assert "ปิดคดีสำเร็จ" in ok_res["embed"]["description"]
    assert ok_res["components"][0]["components"][0]["custom_id"] == "jarvis:trivia_next:marvel"

    # Leaderboard persists and displays House emoji + score
    friends_reloaded = JarvisDiscordFriends()
    friends_reloaded.initialize(config={"data_path": str(data_file)})
    lb = friends_reloaded.build_leaderboard_embed()
    assert "🥇" in lb["description"]
    assert "🦁" in lb["description"]
    assert "<@u_winner>" in lb["description"]
    assert "10 แต้ม" in lb["description"]


def test_item1_item3_item4_adapter_interactions_and_themed_welcome(tmp_path):
    adapter = JarvisDiscordAdapter(token="fake-token")
    adapter.initialize(
        config={
            "start_gateway": False,
            "skip_verify": True,
            "owner_ids": "owner_1",
            "auto_role_id": "r_friend",
            "welcome_channel_id": "ch_welcome",
            "automation_config": {
                "channels": {
                    "welcome": "ch_welcome",
                    "hangout_general": "ch_room",
                    "hangout_games": "ch_games",
                }
            },
            "friends_config": {
                "data_path": str(tmp_path / "adapter_friends.json"),
                "house_role_ids": {
                    "gryffindor": "r_g",
                    "slytherin": "r_s",
                    "ravenclaw": "r_r",
                    "hufflepuff": "r_h",
                },
            },
        }
    )

    fake_rest = MagicMock()
    fake_rest.status_code = 204
    fake_rest.content = b""

    with patch("modules.jarvis_discord_adapter.requests.request", return_value=fake_rest) as mock_req:
        # Item 1: Themed Hogwarts x Stark welcome card on join
        adapter._process_member_join({"guild_id": "g1", "user": {"id": "u_new", "username": "Hermione", "bot": False}})
        welcome_embed = mock_req.call_args.kwargs["json"]["embeds"][0]
        assert "ชานชาลา 9¾" in welcome_embed["title"]
        assert "<#ch_room>" in welcome_embed["description"]
        assert "/sort" in welcome_embed["description"]

        # Item 3: Friend invokes /sort and clicks Gryffindor button
        adapter._process_interaction({
            "id": "i_sort1",
            "token": "t_sort1",
            "type": 2,
            "channel_id": "ch_room",
            "guild_id": "g1",
            "member": {"user": {"id": "u_new"}},
            "data": {"name": "sort"},
        })
        assert "พิธีคัดสรร" in mock_req.call_args.kwargs["json"]["data"]["embeds"][0]["title"]

        adapter._process_interaction({
            "id": "i_sort2",
            "token": "t_sort2",
            "type": 3,
            "channel_id": "ch_room",
            "guild_id": "g1",
            "member": {"user": {"id": "u_new"}},
            "data": {"custom_id": "jarvis:sort:gryffindor"},
        })
        assert "Gryffindor" in mock_req.call_args.kwargs["json"]["data"]["embeds"][0]["title"]

        # Item 4: Friend invokes /trivia and /leaderboard
        adapter._process_interaction({
            "id": "i_triv1",
            "token": "t_triv1",
            "type": 2,
            "channel_id": "ch_room",
            "guild_id": "g1",
            "member": {"user": {"id": "u_new"}},
            "data": {"name": "trivia", "options": [{"name": "category", "value": "dn"}]},
        })
        assert "Trivia Challenge" in mock_req.call_args.kwargs["json"]["data"]["embeds"][0]["title"]

        adapter._process_interaction({
            "id": "i_lb1",
            "token": "t_lb1",
            "type": 2,
            "channel_id": "ch_room",
            "guild_id": "g1",
            "member": {"user": {"id": "u_new"}},
            "data": {"name": "leaderboard"},
        })
        assert "Leaderboard" in mock_req.call_args.kwargs["json"]["data"]["embeds"][0]["title"]

    adapter.shutdown(timeout=1.0)
