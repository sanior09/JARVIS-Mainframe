"""
Module: modules/jarvis_discord_automation.py
Author: J.A.R.V.I.S. Systems Engineering
Description:
  Channel-Aware Intelligence & Automation Subsystem for J.A.R.V.I.S. Discord:
  - Auto-discovers private command/office channels (system-alerts, daily-brief,
    ideas-grill, dev-logs, sandbox-lab, command-center) with env-var overrides
  - Real-time System Watchdog (CPU/RAM/Disk/Battery alerts + dynamic Bot Presence)
  - Remote Security Approval Gate cards with interactive [Allow]/[Deny] buttons
  - Scheduled & on-demand Daily Briefing (System + AI Quota + Gmail + Bot metrics)
  - Auto-Grill & Auto-Thread prompt routing for ideas-grill
  - Git Dev-Logs reporter for dev-logs
  - AST-guarded isolated subprocess Python sandbox for sandbox-lab
"""

from __future__ import annotations

import ast
import datetime
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

logger = logging.getLogger("JARVIS.DiscordAutomation")

COLOR_CYAN = 0x38BDF8
COLOR_EMERALD = 0x34D399
COLOR_AMBER = 0xFBBF24
COLOR_ROSE = 0xF43F5E
COLOR_INDIGO = 0x818CF8

CHANNEL_ROLE_TOKENS: Dict[str, Tuple[str, ...]] = {
    "command_center": ("command-center", "command_center", "arc-command", "stark-command"),
    "system_alerts": ("system-alerts", "system_alerts", "shinigami-alerts", "kira-alerts"),
    "daily_brief": ("daily-brief", "daily_brief", "owl-daily-brief", "owl-brief"),
    "ideas_grill": ("ideas-grill", "ideas_grill", "pensieve-grill", "pensieve"),
    "dev_logs": ("dev-logs", "dev_logs", "death-dev-logs"),
    "sandbox_lab": ("sandbox-lab", "sandbox_lab", "room-of-sandbox", "sandbox"),
    "welcome": ("ต้อนรับ", "welcome", "ชานชาลา"),
    "announce": ("ประกาศ", "daily-prophet", "announce"),
    "hangout_general": ("คุยเล่นทั่วไป", "ห้องนั่งเล่น", "คุยทั่วไป", "general", "hangout"),
    "hangout_memes": ("แชร์รูป", "ภาพเคลื่อนไหว", "มีม", "meme"),
    "hangout_games": ("นัดเล่นเกม", "avengers", "game", "party"),
}

PUBLIC_HANGOUT_ROLES: Set[str] = {
    "hangout_general",
    "hangout_memes",
    "hangout_games",
}

PRIVATE_ROLES: Set[str] = {
    "command_center",
    "system_alerts",
    "daily_brief",
    "ideas_grill",
    "dev_logs",
    "sandbox_lab",
}

ENV_ROLE_KEYS: Dict[str, str] = {
    "command_center": "DISCORD_COMMAND_CHANNEL_ID",
    "system_alerts": "DISCORD_ALERTS_CHANNEL_ID",
    "daily_brief": "DISCORD_BRIEF_CHANNEL_ID",
    "ideas_grill": "DISCORD_IDEAS_CHANNEL_ID",
    "dev_logs": "DISCORD_DEVLOGS_CHANNEL_ID",
    "sandbox_lab": "DISCORD_SANDBOX_CHANNEL_ID",
    "welcome": "DISCORD_WELCOME_CHANNEL_ID",
    "announce": "DISCORD_ANNOUNCE_CHANNEL_ID",
    "hangout_general": "DISCORD_HANGOUT_CHANNEL_ID",
    "hangout_memes": "DISCORD_MEMES_CHANNEL_ID",
    "hangout_games": "DISCORD_GAMES_CHANNEL_ID",
}

SANDBOX_BLOCKED_MODULES: Set[str] = {
    "os",
    "sys",
    "subprocess",
    "shutil",
    "socket",
    "http",
    "urllib",
    "requests",
    "ctypes",
    "winreg",
    "pathlib",
    "importlib",
    "builtins",
    "multiprocessing",
    "threading",
    "signal",
    "pty",
    "fcntl",
    "webbrowser",
    "pyautogui",
    "wmi",
    "psutil",
    "pickle",
    "marshal",
    "tempfile",
    "glob",
    "io",
    "inspect",
    "code",
    "runpy",
}

SANDBOX_BLOCKED_CALLS: Set[str] = {
    "open",
    "eval",
    "exec",
    "compile",
    "__import__",
    "getattr",
    "setattr",
    "delattr",
    "globals",
    "locals",
    "vars",
    "input",
    "breakpoint",
    "memoryview",
}


class ChannelRegistry:
    """Thread-safe map between semantic Discord channel roles and real channel IDs."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._role_to_id: Dict[str, str] = {}
        self._id_to_role: Dict[str, str] = {}
        self._private_ids: Set[str] = set()
        self._channel_names: Dict[str, str] = {}

    def load_from_env(self, overrides: Optional[Dict[str, str]] = None) -> None:
        cfg = overrides or {}
        with self._lock:
            for role, env_key in ENV_ROLE_KEYS.items():
                val = (cfg.get(role) if role in cfg else os.getenv(env_key, "") or "").strip()
                if not val and role == "system_alerts":
                    val = (os.getenv("DISCORD_NOTIFY_CHANNEL_ID", "") or "").strip()
                if val:
                    self._role_to_id[role] = val
                    self._id_to_role[val] = role
                    if role in PRIVATE_ROLES:
                        self._private_ids.add(val)

    def sync_from_guild_channels(self, channels: List[Dict[str, Any]]) -> Dict[str, str]:
        """Auto-discovers semantic channels by name without overwriting explicit env overrides."""
        if not isinstance(channels, list):
            return self.snapshot()

        private_category_ids: Set[str] = set()
        for ch in channels:
            if ch.get("type") == 4:  # Category
                cname = str(ch.get("name") or "").lower()
                if any(tok in cname for tok in ("🔒", "j.a.r.v.i.s", "agentic", "stark tower", "restricted section")):
                    if ch.get("id"):
                        private_category_ids.add(str(ch["id"]))

        with self._lock:
            for ch in channels:
                cid = str(ch.get("id") or "")
                cname = str(ch.get("name") or "")
                if not cid:
                    continue
                self._channel_names[cid] = cname
                lower_name = cname.lower()
                parent_id = str(ch.get("parent_id") or "")

                if parent_id in private_category_ids or "🔒" in lower_name:
                    self._private_ids.add(cid)

                if ch.get("type") in (0, 5):  # text or announcement
                    for role, tokens in CHANNEL_ROLE_TOKENS.items():
                        if any(tok in lower_name for tok in tokens):
                            if role not in self._role_to_id:
                                self._role_to_id[role] = cid
                            self._id_to_role.setdefault(cid, role)
                            if role in PRIVATE_ROLES:
                                self._private_ids.add(cid)
                            break

            return dict(self._role_to_id)

    def get_channel_id(self, role: str) -> str:
        with self._lock:
            return self._role_to_id.get(role, "")

    def get_channel_role(self, channel_id: str) -> Optional[str]:
        with self._lock:
            return self._id_to_role.get(str(channel_id))

    def get_channel_name(self, channel_id: str) -> str:
        with self._lock:
            return self._channel_names.get(str(channel_id), "")

    def is_private_channel(self, channel_id: str, guild_id: Optional[str] = None) -> bool:
        """DMs (guild_id is None) and registered private/command/office channels are private."""
        if guild_id is None:
            return True
        cid = str(channel_id)
        with self._lock:
            if cid in self._private_ids:
                return True
            role = self._id_to_role.get(cid)
            return role in PRIVATE_ROLES

    def snapshot(self) -> Dict[str, str]:
        with self._lock:
            return dict(self._role_to_id)


# ==================== PURE HELPERS (TESTABLE / DETERMINISTIC) ====================

def format_ideas_grill_prompt(user_text: str) -> str:
    """Wraps an idea posted in ideas-grill with an engineering stress-test directive."""
    return (
        "[IDEAS_GRILL_MODE] ผู้ใช้โยนไอเดียใหม่เข้าห้อง 💡│ideas-grill "
        "กรุณาช่วยวิเคราะห์และซักค้านเชิงวิศวกรรมอย่างเฉียบคม:\n"
        "1. สรุปแก่นไอเดียและสมมติฐานซ่อนเร้น\n"
        "2. จุดเสี่ยง / ช่องโหว่เชิงฟิสิกส์ ตรรกะ หรือต้นทุน (Failure Modes)\n"
        "3. ข้อเสนอปรับปรุงและขั้น MVP ที่ทดสอบได้เร็วที่สุด\n"
        "4. คำถามสำคัญ 2-3 ข้อที่ควรตอบให้ชัดก่อนลงมือสร้าง\n\n"
        f"ไอเดียจากท่าน:\n{user_text}"
    )


def derive_idea_thread_name(user_text: str) -> str:
    """Derives a clean Discord thread title (<= 80 chars) from an idea message."""
    first_line = (user_text or "").strip().splitlines()[0] if user_text and user_text.strip() else "New Idea"
    clean = re.sub(r"\s+", " ", first_line).strip()
    if len(clean) > 72:
        clean = clean[:69].rstrip() + "..."
    return f"💡 {clean}"


def extract_python_code(text: str) -> Optional[str]:
    """Extracts Python code from ```python ... ``` / ```py ... ``` block or !run prefix."""
    if not text:
        return None
    stripped = text.strip()
    fence = re.search(r"```(?:python|py)?\s*\n([\s\S]*?)```", stripped, flags=re.IGNORECASE)
    if fence:
        code = fence.group(1).strip()
        return code if code else None
    m = re.match(r"^(?:!run|!py|!sandbox)\s+([\s\S]+)$", stripped, flags=re.IGNORECASE)
    if m:
        code = m.group(1).strip()
        return code if code else None
    return None


def validate_sandbox_code(code: str) -> Tuple[bool, str]:
    """Static AST safety check preventing filesystem/OS/network/MRO escape in sandbox."""
    if not code or not code.strip():
        return False, "ไม่พบโค้ดสำหรับรันครับท่าน"
    if len(code) > 4000:
        return False, "โค้ดยาวเกินขีดจำกัด Sandbox (สูงสุด 4,000 ตัวอักษร)"

    try:
        tree = ast.parse(code, mode="exec")
    except SyntaxError as exc:
        return False, f"SyntaxError (บรรทัด {exc.lineno}): {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root_mod = alias.name.split(".")[0]
                if root_mod in SANDBOX_BLOCKED_MODULES:
                    return False, f"Sandbox ไม่อนุญาตให้ import โมดูล '{root_mod}'"
        elif isinstance(node, ast.ImportFrom):
            root_mod = (node.module or "").split(".")[0]
            if root_mod in SANDBOX_BLOCKED_MODULES:
                return False, f"Sandbox ไม่อนุญาตให้ import จากโมดูล '{root_mod}'"
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in SANDBOX_BLOCKED_CALLS:
                return False, f"Sandbox ไม่อนุญาตให้เรียกฟังก์ชัน '{node.func.id}()'"
            if isinstance(node.func, ast.Attribute) and node.func.attr in SANDBOX_BLOCKED_CALLS:
                return False, f"Sandbox ไม่อนุญาตให้เรียกเมธอด '.{node.func.attr}()'"
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                return False, f"Sandbox บล็อกการเข้าถึง dunder attribute '{node.attr}'"
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") and node.id.endswith("__"):
                return False, f"Sandbox บล็อกการเข้าถึงตัวแปรระบบ '{node.id}'"

    return True, ""


def run_isolated_python_sandbox(code: str, timeout_sec: float = 5.0) -> Dict[str, Any]:
    """Validates and executes Python code in an isolated child process with strict timeout."""
    ok, err = validate_sandbox_code(code)
    if not ok:
        return {
            "ok": False,
            "blocked": True,
            "stdout": "",
            "stderr": err,
            "returncode": -1,
            "duration_ms": 0,
        }

    start = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", code],
            capture_output=True,
            text=True,
            timeout=max(1.0, min(timeout_sec, 10.0)),
            encoding="utf-8",
            errors="replace",
        )
        duration_ms = int((time.monotonic() - start) * 1000)
        return {
            "ok": proc.returncode == 0,
            "blocked": False,
            "stdout": (proc.stdout or "")[:1800],
            "stderr": (proc.stderr or "")[:1200],
            "returncode": proc.returncode,
            "duration_ms": duration_ms,
        }
    except subprocess.TimeoutExpired:
        duration_ms = int((time.monotonic() - start) * 1000)
        return {
            "ok": False,
            "blocked": False,
            "stdout": "",
            "stderr": f"Timeout: โค้ดรันเกิน {timeout_sec:.1f} วินาที ระบบตัดการทำงานอัตโนมัติแล้วครับท่าน",
            "returncode": -9,
            "duration_ms": duration_ms,
        }
    except Exception as exc:
        duration_ms = int((time.monotonic() - start) * 1000)
        return {
            "ok": False,
            "blocked": False,
            "stdout": "",
            "stderr": str(exc)[:500],
            "returncode": -1,
            "duration_ms": duration_ms,
        }


def collect_system_snapshot() -> Dict[str, Any]:
    """Collects current host telemetry safely via psutil with graceful fallback."""
    snap: Dict[str, Any] = {
        "cpu_percent": 0.0,
        "ram_percent": 0.0,
        "ram_used_gb": 0.0,
        "ram_total_gb": 0.0,
        "disk_percent": 0.0,
        "battery_percent": None,
        "battery_plugged": None,
        "uptime_hours": 0.0,
    }
    if psutil is None:
        return snap

    try:
        snap["cpu_percent"] = float(psutil.cpu_percent(interval=0.1))
    except Exception:
        pass
    try:
        vm = psutil.virtual_memory()
        snap["ram_percent"] = float(vm.percent)
        snap["ram_used_gb"] = round(vm.used / (1024 ** 3), 1)
        snap["ram_total_gb"] = round(vm.total / (1024 ** 3), 1)
    except Exception:
        pass
    try:
        root_path = "C:\\" if os.name == "nt" else "/"
        du = psutil.disk_usage(root_path)
        snap["disk_percent"] = float(du.percent)
    except Exception:
        pass
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            snap["battery_percent"] = round(float(batt.percent), 1)
            snap["battery_plugged"] = bool(batt.power_plugged)
    except Exception:
        pass
    try:
        boot_ts = psutil.boot_time()
        snap["uptime_hours"] = round(max(0.0, time.time() - boot_ts) / 3600.0, 1)
    except Exception:
        pass
    return snap


def build_status_components() -> List[Dict[str, Any]]:
    """Builds Discord Action Row interactive buttons for the Live Status Dashboard."""
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 1,  # Primary (Blurple)
                    "label": "🔄 รีเฟรช Telemetry",
                    "custom_id": "jarvis:refresh_status",
                },
                {
                    "type": 2,
                    "style": 2,  # Secondary (Grey)
                    "label": "📸 แคปหน้าจอ",
                    "custom_id": "jarvis:screenshot",
                },
                {
                    "type": 2,
                    "style": 4,  # Danger (Red)
                    "label": "🧹 เคลียร์แชท",
                    "custom_id": "jarvis:clear_chat",
                },
            ],
        }
    ]


def build_approval_components(req_id: str) -> List[Dict[str, Any]]:
    """Builds interactive [Allow] / [Deny] buttons for remote Security Approval Gate."""
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 3,  # Success (Green)
                    "label": "✅ อนุมัติ (Allow)",
                    "custom_id": f"jarvis:approve:{req_id}",
                },
                {
                    "type": 2,
                    "style": 4,  # Danger (Red)
                    "label": "❌ ปฏิเสธ (Deny)",
                    "custom_id": f"jarvis:deny:{req_id}",
                },
            ],
        }
    ]


def build_pc_confirm_components(action: str) -> List[Dict[str, Any]]:
    """Builds confirmation buttons before executing sensitive PC power/lock actions."""
    return [
        {
            "type": 1,
            "components": [
                {
                    "type": 2,
                    "style": 4,
                    "label": f"⚠️ ยืนยัน {action.upper()}",
                    "custom_id": f"jarvis:pc_confirm:{action}",
                },
                {
                    "type": 2,
                    "style": 2,
                    "label": "ยกเลิก",
                    "custom_id": "jarvis:pc_cancel",
                },
            ],
        }
    ]


def build_dev_log_embed(repo_path: Optional[str] = None, limit: int = 5) -> Dict[str, Any]:
    """Reads recent git commits and working tree status and formats a Discord Embed."""
    target_dir = repo_path or str(Path(__file__).resolve().parent.parent)
    count = max(1, min(int(limit), 15))
    commits_text = "ไม่สามารถดึงประวัติ Git ได้"
    status_text = "ไม่ทราบสถานะ"

    try:
        log_proc = subprocess.run(
            ["git", "log", f"-n{count}", "--pretty=format:`%h` (%ad) — %s", "--date=short"],
            cwd=target_dir,
            capture_output=True,
            text=True,
            timeout=5.0,
            encoding="utf-8",
            errors="replace",
        )
        if log_proc.returncode == 0 and log_proc.stdout.strip():
            commits_text = log_proc.stdout.strip()[:1800]
        else:
            commits_text = (log_proc.stderr or "ยังไม่มี Commit ในรีโพนี้").strip()[:400]
    except Exception as exc:
        commits_text = f"Git log error: {exc}"

    try:
        st_proc = subprocess.run(
            ["git", "status", "--short"],
            cwd=target_dir,
            capture_output=True,
            text=True,
            timeout=5.0,
            encoding="utf-8",
            errors="replace",
        )
        if st_proc.returncode == 0:
            lines = [ln for ln in st_proc.stdout.splitlines() if ln.strip()]
            if not lines:
                status_text = "✅ Working tree สะอาด (ไม่มีไฟล์ค้าง)"
            else:
                preview = "\n".join(lines[:10])
                extra = f"\n... และอีก {len(lines) - 10} ไฟล์" if len(lines) > 10 else ""
                status_text = f"```\n{preview}{extra}\n```"
    except Exception as exc:
        status_text = f"Git status error: {exc}"

    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    return {
        "title": f"💻 J.A.R.V.I.S. Dev-Logs ({count} Commits ล่าสุด)",
        "description": commits_text,
        "color": COLOR_INDIGO,
        "fields": [
            {"name": "📂 Working Tree", "value": status_text[:1000], "inline": False},
        ],
        "footer": {"text": f"J.A.R.V.I.S. DevOps • {now_str}"},
    }


class JarvisDiscordAutomation:
    """
    Channel-Aware Intelligence & Background Watchdog/Scheduler for J.A.R.V.I.S. Discord.
    Follows J.A.R.V.I.S. Modular Subsystem Lifecycle Protocol & python-concurrency-guardian.
    """

    def __init__(self, adapter: Optional[Any] = None, core_ref: Optional[Any] = None):
        self.adapter = adapter
        self.core = core_ref
        self.registry = ChannelRegistry()
        self.is_active = False

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

        self._poll_interval: float = 60.0
        self._alert_cooldown: float = 300.0
        self._cpu_threshold: float = 90.0
        self._ram_threshold: float = 90.0
        self._disk_threshold: float = 92.0
        self._battery_low_threshold: float = 15.0
        self._brief_times: List[str] = ["08:00"]

        self._last_alerts: Dict[str, float] = {}
        self._sent_brief_slots: Set[str] = set()
        self._metrics: Dict[str, Any] = {
            "watchdog_ticks": 0,
            "alerts_sent": 0,
            "briefs_sent": 0,
            "approvals_sent": 0,
            "sandbox_runs": 0,
            "devlogs_sent": 0,
        }

    # ==================== LIFECYCLE PROTOCOL ====================

    def initialize(self, config: Optional[Dict[str, Any]] = None) -> bool:
        cfg = config or {}
        try:
            self.registry.load_from_env(cfg.get("channels"))
            self._poll_interval = float(
                cfg.get("poll_interval", os.getenv("DISCORD_WATCHDOG_INTERVAL", "60"))
            )
            self._alert_cooldown = float(cfg.get("alert_cooldown", 300.0))
            self._cpu_threshold = float(cfg.get("cpu_threshold", 90.0))
            self._ram_threshold = float(cfg.get("ram_threshold", 90.0))
            self._disk_threshold = float(cfg.get("disk_threshold", 92.0))
            self._battery_low_threshold = float(cfg.get("battery_low_threshold", 15.0))

            raw_brief_times = str(
                cfg.get("daily_brief_times", os.getenv("DISCORD_DAILY_BRIEF_TIME", "08:00"))
            )
            self._brief_times = [t.strip() for t in raw_brief_times.split(",") if re.match(r"^\d{2}:\d{2}$", t.strip())]

            self.is_active = True
            self._stop_event.clear()

            if cfg.get("start_worker", True):
                self._worker_thread = threading.Thread(
                    target=self._background_loop,
                    daemon=True,
                    name="JARVIS-Discord-Automation",
                )
                self._worker_thread.start()

            logger.info(
                f"[DISCORD-AUTO] Initialized (poll={self._poll_interval}s, "
                f"brief_times={self._brief_times}, worker={'ON' if self._worker_thread else 'OFF'})."
            )
            return True
        except Exception as exc:
            logger.error(f"[DISCORD-AUTO] Initialization failed: {exc}", exc_info=True)
            self.is_active = False
            return False

    def execute_intent(self, intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
        if not self.is_active:
            return {"status": "error", "message": "Discord automation subsystem inactive"}

        action = (intent or "").lower().strip()
        try:
            if action == "daily_brief":
                ok = self.send_daily_brief(channel_id=params.get("channel_id"))
                return {"status": "success" if ok else "error"}
            if action == "dev_log":
                ok = self.post_dev_log(
                    channel_id=params.get("channel_id"),
                    limit=int(params.get("limit", 5)),
                )
                return {"status": "success" if ok else "error"}
            if action == "approval_card":
                ok = self.send_security_approval_card(
                    req_id=str(params.get("req_id", "")),
                    action=str(params.get("action", "Sensitive Action")),
                    detail=str(params.get("detail", "")),
                    channel_id=params.get("channel_id"),
                )
                return {"status": "success" if ok else "error"}
            if action == "sandbox_run":
                res = run_isolated_python_sandbox(
                    code=str(params.get("code", "")),
                    timeout_sec=float(params.get("timeout_sec", 5.0)),
                )
                with self._lock:
                    self._metrics["sandbox_runs"] += 1
                return {"status": "success" if res["ok"] else "error", "result": res}
            if action == "status":
                return {"status": "success", "result": self.get_telemetry()}
            return {"status": "error", "message": f"Unsupported automation intent: {intent}"}
        except Exception as exc:
            logger.error(f"[DISCORD-AUTO] execute_intent({intent}) failed: {exc}", exc_info=True)
            return {"status": "error", "message": str(exc)}

    def get_telemetry(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "name": "JarvisDiscordAutomation",
                "active": self.is_active,
                "channels": self.registry.snapshot(),
                "brief_times": list(self._brief_times),
                "metrics": dict(self._metrics),
            }

    def shutdown(self, timeout: float = 5.0) -> None:
        self.is_active = False
        self._stop_event.set()
        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=timeout)
            if self._worker_thread.is_alive():
                logger.warning(f"[DISCORD-AUTO] Worker thread did not stop within {timeout}s.")
        logger.info("[DISCORD-AUTO] Shut down cleanly.")

    # ==================== EMBED BUILDERS ====================

    def build_telemetry_embed(self) -> Dict[str, Any]:
        snap = collect_system_snapshot()
        quota_line = "ไม่พบข้อมูลโควต้า AI"
        try:
            from modules.ai_quota_tracker import get_quota_stats

            q = get_quota_stats()
            quota_line = (
                f"Groq: `{q['groq']['calls']}/{q['groq']['limit']}` ({q['groq']['pct']}%)\n"
                f"Gemini: `{q['gemini']['calls']}/{q['gemini']['limit']}` ({q['gemini']['pct']}%)\n"
                f"Ollama Local: `{q['ollama']['calls']}` calls"
            )
        except Exception:
            pass

        bot_line = "Offline"
        if self.adapter:
            tel = self.adapter.get_telemetry()
            m = tel.get("metrics", {})
            state = "🟢 Online" if tel.get("connected") else "🟡 REST-Only"
            bot_line = (
                f"{state} (`{tel.get('intents_mode', 'full')}`)\n"
                f"Replied: `{m.get('messages_replied', 0)}` • Alerts: `{m.get('notifications_sent', 0)}`"
            )

        batt_str = "AC / Desktop"
        if snap["battery_percent"] is not None:
            plug = "⚡ กำลังชาร์จ" if snap["battery_plugged"] else "🔋 แบตเตอรี่"
            batt_str = f"{snap['battery_percent']}% ({plug})"

        color = COLOR_EMERALD
        if snap["cpu_percent"] >= self._cpu_threshold or snap["ram_percent"] >= self._ram_threshold:
            color = COLOR_ROSE
        elif snap["cpu_percent"] >= 75.0 or snap["ram_percent"] >= 80.0:
            color = COLOR_AMBER

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return {
            "title": "📡 J.A.R.V.I.S. Live System Telemetry",
            "color": color,
            "fields": [
                {"name": "🧠 CPU", "value": f"`{snap['cpu_percent']:.1f}%`", "inline": True},
                {
                    "name": "💾 RAM",
                    "value": f"`{snap['ram_percent']:.1f}%` ({snap['ram_used_gb']}/{snap['ram_total_gb']} GB)",
                    "inline": True,
                },
                {"name": "💿 Disk (C:)", "value": f"`{snap['disk_percent']:.1f}%`", "inline": True},
                {"name": "🔋 Power", "value": batt_str, "inline": True},
                {"name": "⏱️ Uptime", "value": f"`{snap['uptime_hours']} ชม.`", "inline": True},
                {"name": "🤖 Discord Bot", "value": bot_line, "inline": True},
                {"name": "⚡ AI API Quota (วันนี้)", "value": quota_line, "inline": False},
            ],
            "footer": {"text": f"J.A.R.V.I.S. Mainframe • อัปเดตเมื่อ {now_str}"},
        }

    def build_daily_brief_embed(self) -> Dict[str, Any]:
        snap = collect_system_snapshot()
        now = datetime.datetime.now()
        date_str = now.strftime("%d %b %Y • %H:%M")

        # 1. AI Quota
        quota_val = "พร้อมใช้งาน"
        try:
            from modules.ai_quota_tracker import get_quota_stats

            q = get_quota_stats()
            quota_val = (
                f"• Groq: `{q['groq']['calls']:,}/{q['groq']['limit']:,}` ({q['groq']['pct']}%)\n"
                f"• Gemini: `{q['gemini']['calls']:,}/{q['gemini']['limit']:,}` ({q['gemini']['pct']}%)\n"
                f"• Ollama Local: `{q['ollama']['calls']:,}` ครั้ง"
            )
        except Exception:
            pass

        # 2. Gmail unread check (only if credentials exist in env)
        mail_val = "ยังไม่ได้ตั้งค่าบัญชี Gmail"
        if os.getenv("EMAIL_USER") or os.getenv("GMAIL_USER"):
            try:
                from modules.jarvis_gmail import check_unread_emails

                unread = check_unread_emails(limit=3)
                if isinstance(unread, str) and unread.strip():
                    mail_val = unread.strip()[:900]
                elif isinstance(unread, list):
                    if not unread:
                        mail_val = "✅ ไม่มีอีเมลค้างอ่านครับท่าน"
                    else:
                        lines = [f"• **{m.get('subject', '(ไม่มีหัวข้อ)')}** — {m.get('from', '')}" for m in unread[:3]]
                        mail_val = "\n".join(lines)[:900]
            except Exception as exc:
                mail_val = f"ตรวจสอบอีเมลไม่สำเร็จ: {str(exc)[:120]}"

        # 3. Discord adapter summary
        bot_val = "Standby"
        if self.adapter:
            tel = self.adapter.get_telemetry()
            m = tel.get("metrics", {})
            bot_val = (
                f"• รับข้อความ: `{m.get('messages_received', 0)}` | ตอบแล้ว: `{m.get('messages_replied', 0)}`\n"
                f"• แจ้งเตือน: `{m.get('notifications_sent', 0)}` | Reconnects: `{m.get('reconnects', 0)}`"
            )

        return {
            "title": f"📋 J.A.R.V.I.S. Daily Brief — {date_str}",
            "description": "อรุณสวัสดิ์ครับท่าน สรุปภาพรวมระบบและภารกิจประจำวันพร้อมให้ตรวจทานแล้วครับ",
            "color": COLOR_CYAN,
            "fields": [
                {
                    "name": "🖥️ สุขภาพเครื่องหลัก",
                    "value": (
                        f"• CPU: `{snap['cpu_percent']:.1f}%` | RAM: `{snap['ram_percent']:.1f}%` "
                        f"({snap['ram_used_gb']}/{snap['ram_total_gb']} GB)\n"
                        f"• Disk: `{snap['disk_percent']:.1f}%` | Uptime: `{snap['uptime_hours']} ชม.`"
                    ),
                    "inline": False,
                },
                {"name": "⚡ โควต้า AI ประจำวัน", "value": quota_val, "inline": False},
                {"name": "📧 อีเมลยังไม่อ่าน", "value": mail_val, "inline": False},
                {"name": "🤖 สถิติ Discord Mainframe", "value": bot_val, "inline": False},
            ],
            "footer": {"text": "J.A.R.V.I.S. Daily Intelligence Brief • Nachapol Industries"},
        }

    # ==================== DISPATCH ACTIONS ====================

    def send_daily_brief(self, channel_id: Optional[str] = None) -> bool:
        if not self.adapter:
            return False
        target = (channel_id or self.registry.get_channel_id("daily_brief") or "").strip()
        if not target:
            logger.debug("[DISCORD-AUTO] Daily brief skipped: daily_brief channel not mapped.")
            return False
        embed = self.build_daily_brief_embed()
        res = self.adapter.send_message(target, "", embed=embed)
        if res:
            with self._lock:
                self._metrics["briefs_sent"] += 1
            return True
        return False

    def post_dev_log(self, channel_id: Optional[str] = None, limit: int = 5) -> bool:
        if not self.adapter:
            return False
        target = (channel_id or self.registry.get_channel_id("dev_logs") or "").strip()
        if not target:
            logger.debug("[DISCORD-AUTO] Dev-log skipped: dev_logs channel not mapped.")
            return False
        embed = build_dev_log_embed(limit=limit)
        res = self.adapter.send_message(target, "", embed=embed)
        if res:
            with self._lock:
                self._metrics["devlogs_sent"] += 1
            return True
        return False

    def send_security_approval_card(
        self,
        req_id: str,
        action: str,
        detail: str,
        channel_id: Optional[str] = None,
    ) -> bool:
        """Dispatches an interactive [Allow]/[Deny] card to system-alerts for remote approval."""
        if not self.adapter:
            return False
        target = (
            channel_id
            or self.registry.get_channel_id("system_alerts")
            or getattr(self.adapter, "_notify_channel_id", "")
            or ""
        ).strip()
        if not target:
            return False

        embed = {
            "title": "🛡️ Security Approval Gate — ขออนุมัติคำสั่ง",
            "description": (
                f"ระบบตรวจพบคำสั่งที่ต้องการการยืนยันจากท่านก่อนดำเนินการครับ:\n"
                f"**Action:** `{action}`\n"
                f"**Detail:** ```\n{detail[:800]}\n```\n"
                f"**Request ID:** `{req_id}`"
            ),
            "color": COLOR_AMBER,
            "footer": {"text": "กดปุ่มด้านล่างเพื่ออนุมัติหรือปฏิเสธจากมือถือได้ทันที"},
        }
        res = self.adapter.send_components_message(
            channel_id=target,
            content="",
            embed=embed,
            components=build_approval_components(req_id),
        )
        if res:
            with self._lock:
                self._metrics["approvals_sent"] += 1
            return True
        return False

    # ==================== WATCHDOG & SCHEDULER ====================

    def _should_send_alert(self, key: str) -> bool:
        now = time.time()
        with self._lock:
            last_ts = self._last_alerts.get(key, 0.0)
            if (now - last_ts) < self._alert_cooldown:
                return False
            self._last_alerts[key] = now
            return True

    def _watchdog_tick(self, now_dt: Optional[datetime.datetime] = None) -> Dict[str, Any]:
        """Single deterministic tick: check resources, update presence, check brief schedule."""
        snap = collect_system_snapshot()
        alerts_triggered: List[str] = []

        with self._lock:
            self._metrics["watchdog_ticks"] += 1

        # 1. Dynamic Presence update on Gateway
        if self.adapter and hasattr(self.adapter, "update_presence"):
            try:
                activity = f"CPU {snap['cpu_percent']:.0f}% • RAM {snap['ram_percent']:.0f}%"
                self.adapter.update_presence(activity_name=activity, status="online", activity_type=3)
            except Exception as exc:
                logger.debug(f"[DISCORD-AUTO] Presence update skipped: {exc}")

        # 2. Resource Threshold Alerts -> system-alerts
        alerts_channel = self.registry.get_channel_id("system_alerts")
        if self.adapter and alerts_channel:
            checks = [
                (
                    "cpu_high",
                    snap["cpu_percent"] >= self._cpu_threshold,
                    "🔥 แจ้งเตือน CPU ทำงานหนักผิดปกติ",
                    f"การใช้งาน CPU พุ่งสูงถึง **{snap['cpu_percent']:.1f}%** (เกณฑ์เตือน {self._cpu_threshold:.0f}%)",
                    "error",
                ),
                (
                    "ram_high",
                    snap["ram_percent"] >= self._ram_threshold,
                    "⚠️ แจ้งเตือนหน่วยความจำ RAM ใกล้เต็ม",
                    f"การใช้งาน RAM อยู่ที่ **{snap['ram_percent']:.1f}%** ({snap['ram_used_gb']}/{snap['ram_total_gb']} GB)",
                    "warning",
                ),
                (
                    "disk_high",
                    snap["disk_percent"] >= self._disk_threshold,
                    "💿 แจ้งเตือนพื้นที่ดิสก์ใกล้เต็ม",
                    f"พื้นที่ดิสก์หลักถูกใช้ไปแล้ว **{snap['disk_percent']:.1f}%**",
                    "warning",
                ),
                (
                    "battery_low",
                    snap["battery_percent"] is not None
                    and snap["battery_plugged"] is False
                    and snap["battery_percent"] <= self._battery_low_threshold,
                    "🪫 แจ้งเตือนแบตเตอรี่ต่ำ",
                    f"แบตเตอรี่เหลือ **{snap['battery_percent']}%** และไม่ได้เสียบสายชาร์จครับท่าน",
                    "warning",
                ),
            ]
            for key, triggered, title, msg, level in checks:
                if triggered and self._should_send_alert(key):
                    if self.adapter.send_notification(
                        message=msg,
                        title=title,
                        level=level,
                        channel_id=alerts_channel,
                    ):
                        alerts_triggered.append(key)
                        with self._lock:
                            self._metrics["alerts_sent"] += 1

        # 3. Daily Brief Schedule Check
        current = now_dt or datetime.datetime.now()
        hhmm = current.strftime("%H:%M")
        slot_key = f"{current.strftime('%Y-%m-%d')}@{hhmm}"
        brief_sent = False
        if hhmm in self._brief_times:
            with self._lock:
                already = slot_key in self._sent_brief_slots
                if not already:
                    self._sent_brief_slots.add(slot_key)
                    # Prune old slots cleanly
                    if len(self._sent_brief_slots) > 14:
                        today_prefix = current.strftime("%Y-%m-%d")
                        self._sent_brief_slots = {s for s in self._sent_brief_slots if s.startswith(today_prefix)}
            if not already:
                brief_sent = self.send_daily_brief()

        return {"snapshot": snap, "alerts": alerts_triggered, "brief_sent": brief_sent}

    def _background_loop(self) -> None:
        logger.info("[DISCORD-AUTO] Watchdog & Scheduler background thread started.")
        while self.is_active and not self._stop_event.is_set():
            try:
                self._watchdog_tick()
            except Exception as exc:
                logger.error(f"[DISCORD-AUTO] Watchdog tick error: {exc}", exc_info=True)
                self._stop_event.wait(timeout=2.0)
            self._stop_event.wait(timeout=max(1.0, self._poll_interval))
        logger.info("[DISCORD-AUTO] Watchdog & Scheduler background thread terminated cleanly.")
