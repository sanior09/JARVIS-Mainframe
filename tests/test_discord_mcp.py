"""
Unit tests for Antigravity Discord MCP Server (discord_mcp.py).
Verifies all 21 tools, multipart upload encoding, .env upload block, and HTTP 429 retry.
"""

import importlib.util
import io
import json
from pathlib import Path
import urllib.error
from unittest.mock import MagicMock, patch

import pytest

MCP_PATH = Path.home() / ".gemini" / "config" / "plugins" / "discord" / "server" / "discord_mcp.py"


@pytest.fixture(scope="module")
def discord_mcp():
    spec = importlib.util.spec_from_file_location("discord_mcp_under_test", str(MCP_PATH))
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_21_tools_registered(discord_mcp):
    names = {t["name"] for t in discord_mcp.TOOLS}
    expected_new = {
        "discord_send_file",
        "discord_edit_message",
        "discord_pin_message",
        "discord_unpin_message",
        "discord_list_roles",
        "discord_assign_role",
        "discord_remove_role",
        "discord_edit_channel",
        "discord_bulk_delete",
    }
    assert expected_new.issubset(names)
    assert len(names) == 21


def test_build_multipart_body_format(discord_mcp):
    body, ctype = discord_mcp._build_multipart_body(
        file_bytes=b"PNGDATA",
        filename="chart.png",
        payload={"content": "รายงานครับ"},
    )
    assert ctype.startswith("multipart/form-data; boundary=")
    assert b'name="payload_json"' in body
    assert b'name="files[0]"; filename="chart.png"' in body
    assert b"PNGDATA" in body


def test_send_file_blocks_env_and_uploads_normal_file(discord_mcp, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("DISCORD_TOKEN=secret", encoding="utf-8")
    with pytest.raises(PermissionError):
        discord_mcp.handle_tool_call("discord_send_file", {"channel_id": "c1", "file_path": str(env_file)})

    report = tmp_path / "report.txt"
    report.write_text("Telemetry OK", encoding="utf-8")
    with patch.object(
        discord_mcp,
        "discord_request",
        return_value={"id": "m_file", "channel_id": "c1", "attachments": [{"url": "https://cdn/report.txt"}], "timestamp": "now"},
    ) as mock_req:
        res = discord_mcp.handle_tool_call(
            "discord_send_file",
            {"channel_id": "c1", "file_path": str(report), "content": "ส่งไฟล์ครับ"},
        )
        assert res["id"] == "m_file"
        assert res["filename"] == "report.txt"
        assert mock_req.call_args.kwargs["content_type"].startswith("multipart/form-data;")


def test_new_management_tools_dispatch_correctly(discord_mcp):
    with patch.object(discord_mcp, "discord_request") as mock_req:
        mock_req.return_value = {"id": "m1", "channel_id": "c1", "edited_timestamp": "t2", "content": "updated"}
        ed = discord_mcp.handle_tool_call(
            "discord_edit_message",
            {"channel_id": "c1", "message_id": "m1", "content": "updated", "embed_title": "Live"},
        )
        assert ed["id"] == "m1"
        assert mock_req.call_args.args[:2] == ("PATCH", "/channels/c1/messages/m1")

        mock_req.return_value = {"ok": True}
        assert discord_mcp.handle_tool_call("discord_pin_message", {"channel_id": "c1", "message_id": "m1"})["ok"] is True
        assert mock_req.call_args.args[:2] == ("PUT", "/channels/c1/pins/m1")

        assert discord_mcp.handle_tool_call("discord_unpin_message", {"channel_id": "c1", "message_id": "m1"})["ok"] is True
        assert mock_req.call_args.args[:2] == ("DELETE", "/channels/c1/pins/m1")

        mock_req.return_value = [
            {"id": "r1", "name": "Founder", "position": 5, "color": 1},
            {"id": "r2", "name": "Friend", "position": 2, "color": 2},
        ]
        roles = discord_mcp.handle_tool_call("discord_list_roles", {"guild_id": "g1"})
        assert [r["id"] for r in roles] == ["r1", "r2"]

        mock_req.return_value = {"ok": True}
        assert discord_mcp.handle_tool_call("discord_assign_role", {"guild_id": "g1", "user_id": "u1", "role_id": "r2"})["ok"] is True
        assert mock_req.call_args.args[:2] == ("PUT", "/guilds/g1/members/u1/roles/r2")

        assert discord_mcp.handle_tool_call("discord_remove_role", {"guild_id": "g1", "user_id": "u1", "role_id": "r2"})["ok"] is True
        assert mock_req.call_args.args[:2] == ("DELETE", "/guilds/g1/members/u1/roles/r2")

        mock_req.return_value = {"id": "c1", "name": "new-name", "topic": "hello", "rate_limit_per_user": 10}
        ch = discord_mcp.handle_tool_call(
            "discord_edit_channel",
            {"channel_id": "c1", "name": "new-name", "topic": "hello", "rate_limit_per_user": 10},
        )
        assert ch["rate_limit_per_user"] == 10
        assert mock_req.call_args.args[:2] == ("PATCH", "/channels/c1")

        # Bulk delete with 2 IDs uses bulk-delete endpoint
        mock_req.return_value = {"ok": True}
        bd = discord_mcp.handle_tool_call("discord_bulk_delete", {"channel_id": "c1", "message_ids": ["1", "2"]})
        assert bd["deleted_count"] == 2
        assert mock_req.call_args.args[:2] == ("POST", "/channels/c1/messages/bulk-delete")

        # Bulk delete with 1 ID falls back to single DELETE
        bd1 = discord_mcp.handle_tool_call("discord_bulk_delete", {"channel_id": "c1", "message_ids": ["9"]})
        assert bd1["deleted_count"] == 1
        assert mock_req.call_args.args[:2] == ("DELETE", "/channels/c1/messages/9")


def test_discord_request_retries_on_http_429(discord_mcp):
    err_429 = urllib.error.HTTPError(
        url="https://discord.com/api/v10/users/@me",
        code=429,
        msg="Too Many Requests",
        hdrs={},
        fp=io.BytesIO(b'{"retry_after": 0.01}'),
    )
    ok_resp = MagicMock()
    ok_resp.__enter__.return_value = ok_resp
    ok_resp.status = 200
    ok_resp.read.return_value = json.dumps({"id": "bot_1"}).encode("utf-8")

    with patch.object(discord_mcp, "load_discord_token", return_value="fake-tok"), \
         patch.object(discord_mcp.urllib.request, "urlopen", side_effect=[err_429, ok_resp]) as mock_open, \
         patch.object(discord_mcp.time, "sleep"):
        res = discord_mcp.discord_request("GET", "/users/@me")
        assert res == {"id": "bot_1"}
        assert mock_open.call_count == 2
