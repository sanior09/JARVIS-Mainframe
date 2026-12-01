"""
Unit tests for modules/jarvis_discord_automation.py
Tests ChannelRegistry auto-discovery, System Watchdog & cooldowns,
Daily Brief scheduling, AST-guarded isolated Python sandbox, and Security Approval cards.
"""

import datetime
from unittest.mock import MagicMock, patch

import pytest

from modules.jarvis_discord_automation import (
    ChannelRegistry,
    JarvisDiscordAutomation,
    derive_idea_thread_name,
    extract_python_code,
    format_ideas_grill_prompt,
    run_isolated_python_sandbox,
    validate_sandbox_code,
)


def test_channel_registry_auto_discovers_sanior_server_layout(monkeypatch):
    for key in (
        "DISCORD_COMMAND_CHANNEL_ID",
        "DISCORD_ALERTS_CHANNEL_ID",
        "DISCORD_BRIEF_CHANNEL_ID",
        "DISCORD_IDEAS_CHANNEL_ID",
        "DISCORD_DEVLOGS_CHANNEL_ID",
        "DISCORD_SANDBOX_CHANNEL_ID",
        "DISCORD_WELCOME_CHANNEL_ID",
        "DISCORD_NOTIFY_CHANNEL_ID",
    ):
        monkeypatch.delenv(key, raising=False)

    reg = ChannelRegistry()
    reg.load_from_env()
    guild_channels = [
        {"id": "cat_cmd", "name": "🔒・J.A.R.V.I.S. COMMAND", "type": 4, "parent_id": None},
        {"id": "cat_off", "name": "🔒・AGENTIC AI OFFICE", "type": 4, "parent_id": None},
        {"id": "cat_pub", "name": "💬・HANGOUT", "type": 4, "parent_id": None},
        {"id": "c_cmd", "name": "🤖│command-center", "type": 0, "parent_id": "cat_cmd"},
        {"id": "c_alert", "name": "📡│system-alerts", "type": 0, "parent_id": "cat_cmd"},
        {"id": "c_brief", "name": "📋│daily-brief", "type": 0, "parent_id": "cat_cmd"},
        {"id": "c_ideas", "name": "💡│ideas-grill", "type": 0, "parent_id": "cat_off"},
        {"id": "c_dev", "name": "💻│dev-logs", "type": 0, "parent_id": "cat_off"},
        {"id": "c_sb", "name": "🧪│sandbox-lab", "type": 0, "parent_id": "cat_off"},
        {"id": "c_hang", "name": "💬│คุยเล่นทั่วไป", "type": 0, "parent_id": "cat_pub"},
    ]
    mapped = reg.sync_from_guild_channels(guild_channels)

    assert mapped["command_center"] == "c_cmd"
    assert mapped["system_alerts"] == "c_alert"
    assert mapped["daily_brief"] == "c_brief"
    assert mapped["ideas_grill"] == "c_ideas"
    assert mapped["dev_logs"] == "c_dev"
    assert mapped["sandbox_lab"] == "c_sb"

    assert reg.is_private_channel("c_cmd", guild_id="g1") is True
    assert reg.is_private_channel("c_sb", guild_id="g1") is True
    assert reg.is_private_channel("c_hang", guild_id="g1") is False
    assert reg.is_private_channel("any_dm", guild_id=None) is True


def test_channel_registry_discovers_arcane_stark_themed_layout(monkeypatch):
    for key in (
        "DISCORD_COMMAND_CHANNEL_ID",
        "DISCORD_ALERTS_CHANNEL_ID",
        "DISCORD_BRIEF_CHANNEL_ID",
        "DISCORD_IDEAS_CHANNEL_ID",
        "DISCORD_DEVLOGS_CHANNEL_ID",
        "DISCORD_SANDBOX_CHANNEL_ID",
        "DISCORD_WELCOME_CHANNEL_ID",
        "DISCORD_NOTIFY_CHANNEL_ID",
        "DISCORD_HANGOUT_CHANNEL_ID",
        "DISCORD_MEMES_CHANNEL_ID",
        "DISCORD_GAMES_CHANNEL_ID",
    ):
        monkeypatch.delenv(key, raising=False)

    reg = ChannelRegistry()
    reg.load_from_env()
    themed_channels = [
        {"id": "cat_stark", "name": "🔒・STARK TOWER — MAINFRAME", "type": 4, "parent_id": None},
        {"id": "cat_lab", "name": "🔒・RESTRICTED SECTION — L'S LAB", "type": 4, "parent_id": None},
        {"id": "cat_pub", "name": "⚡・COMMON ROOM — HANGOUT", "type": 4, "parent_id": None},
        {"id": "c_arc", "name": "⚡│arc-command", "type": 0, "parent_id": "cat_stark"},
        {"id": "c_shini", "name": "🍎│shinigami-alerts", "type": 0, "parent_id": "cat_stark"},
        {"id": "c_owl", "name": "🦉│owl-daily-brief", "type": 0, "parent_id": "cat_stark"},
        {"id": "c_pen", "name": "🔮│pensieve-grill", "type": 0, "parent_id": "cat_lab"},
        {"id": "c_dev", "name": "📓│death-dev-logs", "type": 0, "parent_id": "cat_lab"},
        {"id": "c_sb", "name": "⚗️│room-of-sandbox", "type": 0, "parent_id": "cat_lab"},
        {"id": "c_wel", "name": "🪄│ชานชาลา-ต้อนรับ", "type": 0, "parent_id": "cat_wel"},
        {"id": "c_room", "name": "🛋️│ห้องนั่งเล่น-คุยทั่วไป", "type": 0, "parent_id": "cat_pub"},
        {"id": "c_meme", "name": "🖼️│ภาพเคลื่อนไหว-มีม", "type": 0, "parent_id": "cat_pub"},
        {"id": "c_game", "name": "⚔️│avengers-นัดเล่นเกม", "type": 0, "parent_id": "cat_pub"},
    ]
    mapped = reg.sync_from_guild_channels(themed_channels)

    assert mapped["command_center"] == "c_arc"
    assert mapped["system_alerts"] == "c_shini"
    assert mapped["daily_brief"] == "c_owl"
    assert mapped["ideas_grill"] == "c_pen"
    assert mapped["dev_logs"] == "c_dev"
    assert mapped["sandbox_lab"] == "c_sb"
    assert mapped["welcome"] == "c_wel"
    assert mapped["hangout_general"] == "c_room"
    assert mapped["hangout_memes"] == "c_meme"
    assert mapped["hangout_games"] == "c_game"

    assert reg.is_private_channel("c_arc", guild_id="g1") is True
    assert reg.is_private_channel("c_pen", guild_id="g1") is True
    assert reg.is_private_channel("c_room", guild_id="g1") is False
    assert reg.is_private_channel("c_game", guild_id="g1") is False


def test_sandbox_ast_guards_block_dangerous_code():
    dangerous_snippets = [
        "import os\nprint(os.listdir('.'))",
        "from subprocess import run\nrun(['calc'])",
        "open('secret.txt', 'w').write('x')",
        "eval('1+1')",
        "().__class__.__bases__[0].__subclasses__()",
    ]
    for snippet in dangerous_snippets:
        ok, err = validate_sandbox_code(snippet)
        assert ok is False, f"Expected blocked for: {snippet}"
        assert err

        res = run_isolated_python_sandbox(snippet, timeout_sec=2.0)
        assert res["ok"] is False
        assert res["blocked"] is True


def test_sandbox_runs_safe_python_and_enforces_timeout():
    res = run_isolated_python_sandbox("import math\nprint(round(math.pi, 4))", timeout_sec=3.0)
    assert res["ok"] is True
    assert res["blocked"] is False
    assert "3.1416" in res["stdout"]

    timeout_res = run_isolated_python_sandbox("x = 0\nwhile True:\n    x += 1", timeout_sec=1.0)
    assert timeout_res["ok"] is False
    assert timeout_res["returncode"] == -9
    assert "Timeout" in timeout_res["stderr"]


def test_ideas_and_python_extraction_helpers():
    assert extract_python_code("```python\nprint(123)\n```") == "print(123)"
    assert extract_python_code("!run print('ok')") == "print('ok')"
    assert extract_python_code("just chatting") is None

    prompt = format_ideas_grill_prompt("ทำระบบโซลาร์เซลล์")
    assert "[IDEAS_GRILL_MODE]" in prompt
    assert "ทำระบบโซลาร์เซลล์" in prompt

    title = derive_idea_thread_name("A" * 100)
    assert title.startswith("💡 ")
    assert len(title) <= 80


def test_watchdog_tick_alerts_cooldown_presence_and_daily_brief():
    mock_adapter = MagicMock()
    mock_adapter.send_notification.return_value = True
    mock_adapter.send_message.return_value = {"id": "brief_1"}
    mock_adapter.get_telemetry.return_value = {
        "connected": True,
        "intents_mode": "full",
        "metrics": {"messages_received": 4, "messages_replied": 4, "notifications_sent": 1, "reconnects": 0},
    }

    auto = JarvisDiscordAutomation(adapter=mock_adapter)
    assert auto.initialize(
        config={
            "start_worker": False,
            "daily_brief_times": "08:00",
            "cpu_threshold": 85.0,
            "ram_threshold": 85.0,
            "alert_cooldown": 300.0,
            "channels": {
                "system_alerts": "ch_alerts",
                "daily_brief": "ch_brief",
            },
        }
    ) is True

    hot_snap = {
        "cpu_percent": 94.5,
        "ram_percent": 50.0,
        "ram_used_gb": 8.0,
        "ram_total_gb": 16.0,
        "disk_percent": 40.0,
        "battery_percent": 12.0,
        "battery_plugged": False,
        "uptime_hours": 5.0,
    }
    morning = datetime.datetime(2026, 11, 21, 8, 0, 0)

    with patch("modules.jarvis_discord_automation.collect_system_snapshot", return_value=hot_snap):
        tick1 = auto._watchdog_tick(now_dt=morning)
        assert "cpu_high" in tick1["alerts"]
        assert "battery_low" in tick1["alerts"]
        assert tick1["brief_sent"] is True
        mock_adapter.update_presence.assert_called()

        # Immediate second tick in same minute: cooldown suppresses duplicate alerts & brief!
        tick2 = auto._watchdog_tick(now_dt=morning)
        assert tick2["alerts"] == []
        assert tick2["brief_sent"] is False

    auto.shutdown(timeout=1.0)


def test_security_approval_card_dispatch():
    mock_adapter = MagicMock()
    mock_adapter.send_components_message.return_value = {"id": "card_1"}

    auto = JarvisDiscordAutomation(adapter=mock_adapter)
    auto.initialize(
        config={
            "start_worker": False,
            "channels": {"system_alerts": "ch_alerts"},
        }
    )
    ok = auto.send_security_approval_card("req_999", "run_command", "rm -rf /tmp/test")
    assert ok is True
    kwargs = mock_adapter.send_components_message.call_args.kwargs
    assert kwargs["channel_id"] == "ch_alerts"
    buttons = kwargs["components"][0]["components"]
    assert buttons[0]["custom_id"] == "jarvis:approve:req_999"
    assert buttons[1]["custom_id"] == "jarvis:deny:req_999"
    auto.shutdown(timeout=1.0)
