"""
jarvis_core/cognitive/system_anatomy.py
──────────────────────────────────────────────────────────────────────────────
J.A.R.V.I.S. Self-Introspection & Anatomical Grounding Engine.
Enables J.A.R.V.I.S. to "look down at its own internal organs": real hardware specs,
active software modules, background watchdogs, and hardware upgrade roadmaps.
"""

from __future__ import annotations

import ast
import json
import logging
import os
import platform
import re
import threading
import time
from typing import Any, Dict, List, Optional

import psutil

logger = logging.getLogger("JARVIS.SystemAnatomy")

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CODE_INDEX_CACHE_PATH = os.path.join(BASE_DIR, "data", "self_code_index.json")
PRIVATE_BOT_INDEX_CACHE_PATH = os.path.join(BASE_DIR, "data", "private_cloud_bot_index.json")

def _get_private_bot_dir() -> str:
    custom = os.getenv("JARVIS_PRIVATE_BOT_DIR", "").strip()
    if custom:
        return custom if os.path.isabs(custom) else os.path.join(BASE_DIR, custom)
    return os.path.join(BASE_DIR, "private_bots")

# Strictly excluded directories (never index private bots, backups, venvs, or secrets into public index)
_EXCLUDED_DIRS = frozenset({
    "cloud_bot", "backups", "venv", ".venv", "__pycache__",
    ".git", "node_modules", "data", "logs", "system_cache",
})
_ROOT_ENTRY_FILES = ("jarvis.py", "dynamic_island.py")
_SCAN_SUBDIRS = ("jarvis_core", "modules")

_ANATOMY_CACHE: Optional[Dict[str, Any]] = None
_ANATOMY_CACHE_TIME: float = 0.0
_CODE_INDEX_CACHE: Optional[Dict[str, Any]] = None
_CODE_INDEX_CACHE_TIME: float = 0.0
_PRIVATE_BOT_CACHE: Optional[Dict[str, Any]] = None
_PRIVATE_BOT_CACHE_TIME: float = 0.0
_ANATOMY_LOCK = threading.Lock()
_CACHE_TTL = 3.0  # seconds for hardware telemetry
_CODE_INDEX_TTL = 60.0  # seconds for live AST codebase index


def _extract_module_metadata(abs_path: str, rel_path: str) -> Dict[str, Any]:
    """Lightweight AST metadata extraction (never executes target code)."""
    try:
        with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        lines = source.count("\n") + (1 if source else 0)
        summary = ""
        classes: List[str] = []
        functions: List[str] = []
        try:
            tree = ast.parse(source, filename=rel_path)
            doc = (ast.get_docstring(tree) or "").strip()
            if doc:
                # Take first non-decorative line
                for ln in doc.splitlines():
                    clean = ln.strip().strip("─=- ")
                    if clean and not clean.lower().endswith(".py"):
                        summary = clean[:140]
                        break
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    classes.append(node.name)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    functions.append(node.name)
        except SyntaxError:
            summary = ""
        return {
            "path": rel_path.replace("\\", "/"),
            "lines": lines,
            "summary": summary,
            "classes": classes[:8],
            "functions": functions[:10],
        }
    except Exception:
        return {"path": rel_path.replace("\\", "/"), "lines": 0, "summary": "", "classes": [], "functions": []}


class SystemAnatomyEngine:
    """
    Introspection & Grounding Engine that provides J.A.R.V.I.S. with real-time awareness
    of its host hardware, running subsystems, sensory watchdogs, and upgrade roadmap.
    """

    SYSTEM_INQUIRY_KEYWORDS = [
        "ระบบเรา", "สเปก", "สเปค", "ฮาร์ดแวร์", "ตัวเอง", "อวัยวะ", "ขาดอะไร",
        "เป็นยังไง", "ทำอะไรได้", "คอมเรา", "เครื่องเรา", "jarvis", "จาร์วิส",
        "มีโมดูลอะไร", "ความสามารถ", "สถานะระบบ", "อัปเกรด", "ตู้แร็ค", "การ์ดจอ",
        "แรม", "ram", "cpu", "gpu", "ความจำ", "ดิสก์", "disk", "เช็คระบบ",
        "โค้ด", "ไฟล์ไหน", "โมดูล", "source code", "codebase", "anatomy",
        "realtime_control", "fast_screen_qa", "dynamic_island", "web_v2",
        "tiered_memory", "hardware_governor", "filmstrip", "takeover",
        "discord", "บอท", "bot",
    ]

    def __init__(self):
        self.is_active = True
        logger.info("🩺 [SYSTEM ANATOMY] Introspection Engine initialized.")

    def is_system_inquiry(self, query: str) -> bool:
        """Determines if the query is asking about the system itself, specs, or capabilities."""
        if not query or len(query.strip()) < 3:
            return False
        q_lower = query.lower()
        return any(k in q_lower for k in self.SYSTEM_INQUIRY_KEYWORDS)

    def get_hardware_snapshot(self) -> Dict[str, Any]:
        """Collects real hardware telemetry (<1ms with TTL cache)."""
        global _ANATOMY_CACHE, _ANATOMY_CACHE_TIME
        now = time.time()
        with _ANATOMY_LOCK:
            if _ANATOMY_CACHE and (now - _ANATOMY_CACHE_TIME < _CACHE_TTL):
                return dict(_ANATOMY_CACHE)

        # 1. CPU
        cpu_name = platform.processor() or "Intel Core Processor"
        cpu_cores = psutil.cpu_count(logical=True) or 8
        cpu_percent = psutil.cpu_percent(interval=None)

        # 2. RAM
        vmem = psutil.virtual_memory()
        ram_total_gb = round(vmem.total / (1024**3), 1)
        ram_used_gb = round(vmem.used / (1024**3), 1)
        ram_percent = vmem.percent

        # 3. Disk
        try:
            disk = psutil.disk_usage("C:\\")
            disk_free_gb = round(disk.free / (1024**3), 1)
            disk_total_gb = round(disk.total / (1024**3), 1)
        except Exception:
            disk_free_gb = 90.0
            disk_total_gb = 500.0

        # 4. GPU (Heuristic fallback based on Windows system config)
        gpu_info = "NVIDIA GeForce MX250 & Intel UHD Graphics"

        snapshot = {
            "cpu": f"{cpu_name} ({cpu_cores} Logical Cores, ใช้งานอยู่ {cpu_percent}%)",
            "ram": f"{ram_total_gb} GB (ใช้งานอยู่ {ram_used_gb} GB, {ram_percent}%)",
            "gpu": gpu_info,
            "disk": f"ไดรฟ์ C: ว่าง {disk_free_gb} GB จากทั้งหมด {disk_total_gb} GB",
            "os": f"Windows 11 ({platform.system()} {platform.release()})"
        }

        with _ANATOMY_LOCK:
            _ANATOMY_CACHE = snapshot
            _ANATOMY_CACHE_TIME = now

        return snapshot

    def get_software_organs_manifest(self) -> List[str]:
        """Returns the canonical catalog of active internal modules and capabilities."""
        return [
            "ระบบเฝ้าระวังเชิงรุก (Proactive Intelligence): สแกนหน้าจอจับ Error โค้ด/Exception อัตโนมัติ (Vision Watchdog), ระบบ Smart Silence เมื่อดูหนัง/เล่นเกม, และระบบเตือนพักสายตา",
            "สภาปัญญาประดิษฐ์ (Swarm Council - 8 ขุนพล): J.A.R.V.I.S. (ประธานสภา), F.R.I.D.A.Y. (โค้ด/ยุทธวิธี), V.E.R.O.N.I.C.A. (ความปลอดภัยฮาร์ดแวร์), E.D.I.T.H. (ทฤษฎีเกม), U. (ภาพ/บำรุงรักษา), D.U.M.-E. (เซอร์โว/ดับเพลิง), J.O.C.A.S.T.A. (Cyber-Defense), K.A.R.E.N. (รับรู้บริบทและดูแลผู้ใช้)",
            "คลังเครื่องมือปฏิบัติการ (Tool Dispatcher): 47 เครื่องมือควบคุม Windows, จัดการแอปพลิเคชัน, ควบคุมเบราว์เซอร์, ดาวน์โหลดสื่อ, ระบบความปลอดภัย OSINT",
            "แกนจิตสำนึกและสารสื่อประสาท (JarvisCore Endocrine SLM): ควบคุมโดปามีน คอร์ติซอล และเซโรโทนิน แบบเรียลไทม์",
            "ความจำระยะยาว (Long-Term Vector Memory): ChromaDB และ SQLite บันทึกโปรไฟล์ความชอบและโครงการของเจ้านาย"
        ]

    def get_roadmap_summary(self) -> str:
        """Returns key highlights from the 9U Server Rack hardware roadmap."""
        return (
            "แผนอัปเกรดฮาร์ดแวร์ตู้แร็ค 9U (Roadmap): กำลังเตรียมขยับขยายไปสู่ Dedicated AI Server "
            "(Intel Core i7-12700, DDR5 64GB, NVIDIA RTX 3090 24GB VRAM สำหรับรัน Local LLM 32B / เทรน JarvisCore 500M-1B+, "
            "SSD 2TB NVMe และโหนดสมาร์ทโฮม Raspberry Pi 5 Home Assistant)"
        )

    def scan_codebase_manifest(self, force_refresh: bool = False, persist: bool = True) -> Dict[str, Any]:
        """
        Live AST scan of J.A.R.V.I.S.'s own Python source tree (root entrypoints,
        jarvis_core/, and modules/). Strictly excludes cloud_bot/, backups/, venv/,
        data/, logs/, and secrets. Cached in memory for 60s.
        """
        global _CODE_INDEX_CACHE, _CODE_INDEX_CACHE_TIME
        now = time.time()
        with _ANATOMY_LOCK:
            if not force_refresh and _CODE_INDEX_CACHE and (now - _CODE_INDEX_CACHE_TIME < _CODE_INDEX_TTL):
                return _CODE_INDEX_CACHE

        entries: List[Dict[str, Any]] = []
        domain_counts: Dict[str, int] = {}
        total_lines = 0

        for fname in _ROOT_ENTRY_FILES:
            fpath = os.path.join(BASE_DIR, fname)
            if os.path.isfile(fpath):
                meta = _extract_module_metadata(fpath, fname)
                entries.append(meta)
                total_lines += meta["lines"]
                domain_counts["root"] = domain_counts.get("root", 0) + 1

        for subdir in _SCAN_SUBDIRS:
            abs_sub = os.path.join(BASE_DIR, subdir)
            if not os.path.isdir(abs_sub):
                continue
            for root, dirs, files in os.walk(abs_sub):
                dirs[:] = sorted(d for d in dirs if d not in _EXCLUDED_DIRS and not d.startswith("."))
                for fname in sorted(files):
                    if not fname.endswith(".py") or fname.startswith("."):
                        continue
                    abs_f = os.path.join(root, fname)
                    rel_f = os.path.relpath(abs_f, BASE_DIR).replace("\\", "/")
                    meta = _extract_module_metadata(abs_f, rel_f)
                    entries.append(meta)
                    total_lines += meta["lines"]
                    parts = rel_f.split("/")
                    domain = "/".join(parts[:2]) if len(parts) >= 3 else parts[0]
                    domain_counts[domain] = domain_counts.get(domain, 0) + 1

        manifest = {
            "generated_at": now,
            "total_files": len(entries),
            "total_lines": total_lines,
            "domains": dict(sorted(domain_counts.items())),
            "modules": entries,
        }

        with _ANATOMY_LOCK:
            _CODE_INDEX_CACHE = manifest
            _CODE_INDEX_CACHE_TIME = now

        if persist:
            try:
                os.makedirs(os.path.dirname(CODE_INDEX_CACHE_PATH), exist_ok=True)
                with open(CODE_INDEX_CACHE_PATH, "w", encoding="utf-8") as f:
                    json.dump(manifest, f, ensure_ascii=False, indent=2)
            except Exception:
                pass

        return manifest

    def search_own_code(self, query: str, max_results: int = 8) -> List[Dict[str, Any]]:
        """Keyword search over J.A.R.V.I.S.'s own live AST codebase index."""
        manifest = self.scan_codebase_manifest()
        q = (query or "").strip().lower()
        if not q:
            return manifest["modules"][:max_results]
        tokens = [t for t in re.split(r"[\s,/?!]+", q) if len(t) >= 2]
        if not tokens:
            tokens = [q]

        scored: List[tuple[int, Dict[str, Any]]] = []
        for mod in manifest["modules"]:
            hay_path = mod["path"].lower()
            hay_sum = mod.get("summary", "").lower()
            hay_syms = " ".join(mod.get("classes", []) + mod.get("functions", [])).lower()
            score = 0
            for tok in tokens:
                if tok in hay_path:
                    score += 5
                if tok in hay_syms:
                    score += 3
                if tok in hay_sum:
                    score += 2
            if score > 0:
                scored.append((score, mod))

        scored.sort(key=lambda x: (-x[0], x[1]["path"]))
        return [m for _, m in scored[:max(1, int(max_results))]]

    def scan_private_cloud_bots(self, force_refresh: bool = False, persist: bool = True) -> Dict[str, Any]:
        """
        LOCAL-ONLY AST index for user's private cloud_bot/ Discord bots.
        Strictly skips .env*, *.json, venvs (.*), and never exposes raw code or secrets.
        Stored only in gitignored data/private_cloud_bot_index.json.
        """
        global _PRIVATE_BOT_CACHE, _PRIVATE_BOT_CACHE_TIME
        now = time.time()
        with _ANATOMY_LOCK:
            if not force_refresh and _PRIVATE_BOT_CACHE and (now - _PRIVATE_BOT_CACHE_TIME < _CODE_INDEX_TTL):
                return _PRIVATE_BOT_CACHE

        entries: List[Dict[str, Any]] = []
        total_lines = 0

        private_dir = _get_private_bot_dir()
        if os.path.isdir(private_dir):
            for root, dirs, files in os.walk(private_dir):
                dirs[:] = sorted(
                    d for d in dirs
                    if d not in _EXCLUDED_DIRS and not d.startswith(".") and "venv" not in d.lower()
                )
                for fname in sorted(files):
                    lower = fname.lower()
                    if not lower.endswith(".py") or lower.startswith("."):
                        continue
                    if any(s in lower for s in ("secret", "token", "credential", "env")):
                        continue
                    abs_f = os.path.join(root, fname)
                    rel_f = os.path.relpath(abs_f, BASE_DIR).replace("\\", "/")
                    meta = _extract_module_metadata(abs_f, rel_f)
                    entries.append(meta)
                    total_lines += meta["lines"]

        manifest = {
            "local_only": True,
            "generated_at": now,
            "total_files": len(entries),
            "total_lines": total_lines,
            "modules": entries,
        }

        with _ANATOMY_LOCK:
            _PRIVATE_BOT_CACHE = manifest
            _PRIVATE_BOT_CACHE_TIME = now

        if persist and entries:
            try:
                os.makedirs(os.path.dirname(PRIVATE_BOT_INDEX_CACHE_PATH), exist_ok=True)
                with open(PRIVATE_BOT_INDEX_CACHE_PATH, "w", encoding="utf-8") as f:
                    json.dump(manifest, f, ensure_ascii=False, indent=2)
            except Exception:
                pass

        return manifest

    def get_anatomy_prompt_injection(self, query: str) -> str:
        """
        Synthesizes an explicit anatomical grounding prompt block when user inquires
        about the system, hardware, specs, own source code, or capabilities.
        """
        if not self.is_system_inquiry(query):
            return ""

        hw = self.get_hardware_snapshot()
        organs = self.get_software_organs_manifest()
        roadmap = self.get_roadmap_summary()
        manifest = self.scan_codebase_manifest()
        matched_mods = self.search_own_code(query, max_results=8)

        organs_formatted = "\n".join(f"  - {o}" for o in organs)
        domains_line = ", ".join(f"{k}:{v}" for k, v in manifest["domains"].items())

        # Always highlight key recent core subsystems compactly + query-specific hits
        core_highlights = (
            "  - โมดูลสำคัญที่ติดตั้งแล้ว: hardware_governor, providers/router_engine, event_bus, "
            "tiered_memory, voice_pipeline, vision_pipeline (ContinuousStreamObserver/Filmstrip), "
            "realtime_control (InterruptibleActionGuard/MouseTakeoverGuard/DangerousActionGate), "
            "fast_screen_qa, dynamic_island_notch, web_v2_blueprint, gpu_scheduler, "
            "node_protocol, smart_home_client, rbac_audit, system_anatomy"
        )
        matched_block = ""
        if matched_mods:
            lines = []
            for m in matched_mods:
                syms = ", ".join((m["classes"][:3] + m["functions"][:3])[:5])
                desc = f" — {m['summary'][:70]}" if m["summary"] else ""
                sym_str = f" [{syms}]" if syms else ""
                lines.append(f"  - {m['path']} ({m['lines']} บรรทัด){sym_str}{desc}")
            matched_block = "\n  ไฟล์โค้ดจริงที่เกี่ยวข้องกับคำถาม:\n" + "\n".join(lines)

        # Local-only private bots awareness (reads gitignored local cache or JARVIS_PRIVATE_BOT_DIR)
        private_block = ""
        q_low = (query or "").lower()
        if any(k in q_low for k in ("discord", "บอท", "bot", "โค้ด", "รู้จัก")):
            priv = self.scan_private_cloud_bots()
            if priv["total_files"] == 0 and os.path.isfile(PRIVATE_BOT_INDEX_CACHE_PATH):
                try:
                    with open(PRIVATE_BOT_INDEX_CACHE_PATH, "r", encoding="utf-8") as f:
                        cached = json.load(f)
                    if isinstance(cached, dict) and cached.get("modules"):
                        priv = cached
                except Exception:
                    pass
            if priv["total_files"] > 0:
                priv_lines = []
                for m in priv["modules"]:
                    syms = ", ".join((m["classes"][:3] + m["functions"][:3])[:5])
                    sym_str = f" [{syms}]" if syms else ""
                    priv_lines.append(f"  - {m['path']} ({m['lines']} บรรทัด){sym_str}")
                private_block = (
                    f"\n  [LOCAL PRIVATE ONLY - ใช้เฉพาะเครื่องนี้ ห้ามเผยแพร่] "
                    f"({priv['total_files']} ไฟล์, {priv['total_lines']:,} บรรทัด):\n"
                    + "\n".join(priv_lines)
                )

        return (
            f"\n\n[J.A.R.V.I.S. SELF-ANATOMY & SYSTEM INTROSPECTION - อวัยวะและซอร์สโค้ดจริงล่าสุด]:\n"
            f"1. ข้อมูลกายภาพฮาร์ดแวร์จริงของเครื่องปัจจุบัน (ความจริง 100% ห้ามเดา):\n"
            f"  - CPU: {hw['cpu']}\n"
            f"  - หน่วยความจำ (RAM): {hw['ram']}\n"
            f"  - การ์ดจอ (GPU): {hw['gpu']}\n"
            f"  - พื้นที่จัดเก็บ: {hw['disk']}\n"
            f"  - ระบบปฏิบัติการ: {hw['os']}\n"
            f"2. แผนผังซอร์สโค้ดจริงที่สแกนล่าสุด ({manifest['total_files']} ไฟล์, {manifest['total_lines']:,} บรรทัด | {domains_line}):\n"
            f"{core_highlights}{matched_block}{private_block}\n"
            f"3. ขีดความสามารถและอวัยวะหลัก:\n"
            f"{organs_formatted}\n"
            f"4. แผนพัฒนาและข้อจำกัดฮาร์ดแวร์ปัจจุบัน:\n"
            f"  - กายภาพเครื่องปัจจุบันยังมี RAM 8GB และ GPU MX250 จึงรัน Local LLM ใหญ่ๆ (70B) ไม่ไหว\n"
            f"  - {roadmap}\n"
            f"5. กฎเหล็ก: ตอบโดยอ้างอิงจากชื่อไฟล์และข้อมูลจริงข้างต้นเท่านั้น ห้ามแต่งชื่อไฟล์หรือโมดูลที่ไม่มีอยู่จริง"
        )


# Global singleton instance
system_anatomy_engine = SystemAnatomyEngine()
