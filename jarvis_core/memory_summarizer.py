"""
jarvis_core/memory_summarizer.py
─────────────────────────────────────────────────────
Cross-Time Memory Summarizer (Daily & Weekly) for J.A.R.V.I.S.
Compacts noisy raw history from data/jarvis.db (episodic_memory, memories,
mobile_chat_messages, knowledge_graph) into clean, deduplicated summaries stored
in data/jarvis_tiered_memory.db -> tiered_memories (and mirrors latest_summary.md).
Runs deterministically with zero API quota burn and minimal RAM overhead.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sqlite3
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("JARVIS.MemorySummarizer")

_DIRECTIVE_MARKERS = (
    "โหมดสนทนาธรรมชาติ",
    "โหมดคุยเสียงสด",
    "บริบทความจำจากแชทนี้ก่อนหน้า",
    "โจทย์ที่ต้องวางแผน",
    "กฎสภา AI",
    "ตอบเป็นภาษาไทยเท่านั้น",
)


def _strip_system_directives(text: str) -> str:
    """Remove prepended internal prompt instructions so summaries keep real user text."""
    if not text:
        return ""
    s = str(text).strip()
    if "ข้อความล่าสุดของเจ้านาย:" in s:
        s = s.split("ข้อความล่าสุดของเจ้านาย:")[-1].strip()
    for marker in _DIRECTIVE_MARKERS:
        if s.startswith(marker):
            # Try stripping up to the first sentence break or colon block
            parts = re.split(r"\n+", s)
            cleaned = [p.strip() for p in parts if p.strip() and not any(m in p for m in _DIRECTIVE_MARKERS)]
            s = " ".join(cleaned).strip()
            break
    # Drop obvious garbled/non-text bursts
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_garbled_llm_output(text: str) -> bool:
    """
    Detect BPE token-salad / corrupted fallback output (e.g. 'llvm describesutzer...',
    'FileNotFoundExceptionWritableDatabaseCodigodden...', '*self resolver reads Chanel_CLASS...')
    so corrupted responses are never persisted into episodic or long-term memory.
    """
    if not text:
        return True
    s = str(text).strip()
    if not s:
        return True
    # Known BPE token-salad signatures observed from uncalibrated raw SLM checkpoints
    low = s.lower()
    if any(sig in low for sig in ("describesutzer", "codigodden", "eleanorcreds", "credsabra", "straint_eqkos")):
        return True
    thai_chars = len(re.findall(r"[\u0E00-\u0E7F]", s))
    thai_ratio = thai_chars / max(1, len(s))
    # If text contains genuine Thai prose (>=10% Thai chars), never flag embedded PowerShell/C# code expressions
    if thai_ratio >= 0.10:
        return False
    # Glued pure-alphabetic multi-CamelCase token (>=34 letters with 4+ internal uppercase transitions)
    for tok in s.split():
        if tok.startswith(("http://", "https://", "C:\\", "/", "<img")):
            continue
        if re.fullmatch(r"[A-Za-z]{34,}", tok) and len(re.findall(r"[a-z][A-Z]", tok)) >= 3:
            return True
    # High script-mixing without Thai prose (e.g. Arabic/Vietnamese/CJK/Hangul/Replacement char salad)
    if len(s) >= 40:
        has_cjk = bool(re.search(r"[\u4E00-\u9FFF]", s))
        has_hangul = bool(re.search(r"[\uAC00-\uD7AF]", s))
        has_arabic = bool(re.search(r"[\u0600-\u06FF]", s))
        has_latin_accents = bool(re.search(r"[áéíóúñüưșțÁÉÍÓÚÑÜ]", s))
        has_replacement = "\ufffd" in s
        if sum((has_cjk, has_hangul, has_arabic, has_latin_accents, has_replacement)) >= 2:
            return True
    return False


def _ensure_tiered_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tiered_memories (
            record_id TEXT PRIMARY KEY,
            tier TEXT NOT NULL,
            content TEXT NOT NULL,
            source TEXT,
            timestamp REAL,
            expires_at REAL,
            user_approved INTEGER DEFAULT 0,
            content_hash TEXT,
            metadata_json TEXT,
            embedding_json TEXT
        )
        """
    )
    conn.commit()


def _parse_ts(val: Any) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt).timestamp()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _collect_window_items(jarvis_db_path: str, since_ts: float, max_items: int = 12) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {
        "memories": [],
        "episodes": [],
        "mobile_chats": [],
        "relations": [],
    }
    if not os.path.exists(jarvis_db_path):
        return out

    conn = sqlite3.connect(f"file:{jarvis_db_path}?mode=ro", uri=True)
    try:
        # 1. Explicit saved memories
        try:
            rows = conn.execute(
                "SELECT timestamp, content FROM memories ORDER BY id DESC LIMIT 100"
            ).fetchall()
            for ts_raw, content in rows:
                ts = _parse_ts(ts_raw)
                if ts is not None and ts < since_ts:
                    continue
                txt = _strip_system_directives(content)
                if txt and len(txt) >= 5 and txt not in out["memories"]:
                    out["memories"].append(txt[:200])
                if len(out["memories"]) >= max_items:
                    break
        except sqlite3.OperationalError:
            pass

        # 2. Episodic memory turns
        try:
            rows = conn.execute(
                "SELECT timestamp, user_text FROM episodic_memory ORDER BY id DESC LIMIT 120"
            ).fetchall()
            for ts_raw, user_text in rows:
                ts = _parse_ts(ts_raw)
                if ts is not None and ts < since_ts:
                    continue
                txt = _strip_system_directives(user_text)
                if txt and len(txt) >= 6 and txt not in out["episodes"]:
                    out["episodes"].append(txt[:160])
                if len(out["episodes"]) >= max_items:
                    break
        except sqlite3.OperationalError:
            pass

        # 3. Mobile user turns (skip assistant gibberish/noise safely)
        try:
            rows = conn.execute(
                "SELECT created_at, content FROM mobile_chat_messages "
                "WHERE role = 'user' ORDER BY id DESC LIMIT 80"
            ).fetchall()
            for ts_raw, content in rows:
                ts = _parse_ts(ts_raw)
                if ts is not None and ts < since_ts:
                    continue
                txt = _strip_system_directives(content)
                if txt and len(txt) >= 5 and txt not in out["mobile_chats"]:
                    out["mobile_chats"].append(txt[:160])
                if len(out["mobile_chats"]) >= max_items:
                    break
        except sqlite3.OperationalError:
            pass

        # 4. Recent Knowledge Graph relations
        try:
            rows = conn.execute(
                "SELECT created_at, entity_a, relation, entity_b FROM knowledge_graph "
                "ORDER BY id DESC LIMIT 60"
            ).fetchall()
            for ts_raw, a, rel, b in rows:
                ts = _parse_ts(ts_raw)
                if ts is not None and ts < since_ts:
                    continue
                line = f"{a} -[{rel}]-> {b}"
                if line not in out["relations"]:
                    out["relations"].append(line[:180])
                if len(out["relations"]) >= 8:
                    break
        except sqlite3.OperationalError:
            pass
    finally:
        conn.close()
    return out


def _format_summary(label: str, items: Dict[str, List[str]], window_days: int) -> str:
    lines = [f"# สรุปความจำ {label} (ย้อนหลัง {window_days} วัน)"]
    total = sum(len(v) for v in items.values())
    if total == 0:
        lines.append("- ไม่มีบันทึกกิจกรรมใหม่ในช่วงเวลานี้ครับ")
        return "\n".join(lines)

    if items["memories"]:
        lines.append("\n## ข้อมูลสำคัญที่บันทึกไว้")
        for m in items["memories"]:
            lines.append(f"- {m}")
    if items["mobile_chats"]:
        lines.append("\n## หัวข้อที่คุยผ่านมือถือ")
        for c in items["mobile_chats"]:
            lines.append(f"- {c}")
    if items["episodes"]:
        lines.append("\n## บทสนทนาเด่น")
        for e in items["episodes"]:
            lines.append(f"- {e}")
    if items["relations"]:
        lines.append("\n## ความสัมพันธ์ในกราฟความรู้")
        for r in items["relations"]:
            lines.append(f"- {r}")
    return "\n".join(lines)


def generate_summary(
    jarvis_db_path: str,
    tiered_db_path: str,
    period: str = "daily",
    now: Optional[datetime] = None,
    llm_refiner: Optional[Callable[[str], str]] = None,
    mirror_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build & persist a Daily or Weekly memory summary into jarvis_tiered_memory.db.
    Idempotent by record_id + content_hash so reruns update cleanly without duplicates.
    """
    cur = now or datetime.now()
    p = (period or "daily").lower().strip()
    if p == "weekly":
        iso_year, iso_week, _ = cur.isocalendar()
        record_id = f"weekly_{iso_year}-W{iso_week:02d}"
        window_days = 7
        tier = "weekly_summary"
        label = f"ประจำสัปดาห์ {iso_year}-W{iso_week:02d}"
        expires_days = 180
    else:
        day_str = cur.strftime("%Y-%m-%d")
        record_id = f"daily_{day_str}"
        window_days = 1
        tier = "daily_summary"
        label = f"ประจำวัน {day_str}"
        expires_days = 30

    since_ts = (cur - timedelta(days=window_days)).timestamp()
    items = _collect_window_items(jarvis_db_path, since_ts=since_ts)
    # If daily window has zero new events, widen fallback check? No — stay truthful to the real period.
    content = _format_summary(label, items, window_days)

    if llm_refiner is not None and sum(len(v) for v in items.values()) > 0:
        try:
            refined = llm_refiner(content)
            if refined and refined.strip():
                content = refined.strip()
        except Exception as e:
            logger.warning(f"[MEMORY SUMMARIZER] LLM refiner skipped ({e}); keeping deterministic summary.")

    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()[:24]
    ts_now = cur.timestamp()
    expires_at = (cur + timedelta(days=expires_days)).timestamp()
    meta = {
        "period": p,
        "window_days": window_days,
        "counts": {k: len(v) for k, v in items.items()},
        "generated_at": cur.isoformat(timespec="seconds"),
    }

    os.makedirs(os.path.dirname(tiered_db_path), exist_ok=True)
    conn = sqlite3.connect(tiered_db_path)
    try:
        _ensure_tiered_table(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO tiered_memories
                (record_id, tier, content, source, timestamp, expires_at,
                 user_approved, content_hash, metadata_json, embedding_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record_id,
                tier,
                content,
                "jarvis_memory_summarizer",
                ts_now,
                expires_at,
                1,
                content_hash,
                json.dumps(meta, ensure_ascii=False),
                "[]",
            ),
        )
        conn.commit()
    finally:
        conn.close()

    if mirror_dir:
        try:
            os.makedirs(mirror_dir, exist_ok=True)
            mirror_path = os.path.join(mirror_dir, f"latest_{p}_summary.md")
            with open(mirror_path, "w", encoding="utf-8") as f:
                f.write(content + "\n")
        except OSError as e:
            logger.warning(f"[MEMORY SUMMARIZER] Failed mirroring summary: {e}")

    return {
        "record_id": record_id,
        "tier": tier,
        "counts": meta["counts"],
        "content_hash": content_hash,
        "content": content,
    }


def get_latest_summaries(tiered_db_path: str, limit: int = 4) -> List[Dict[str, Any]]:
    """Return newest daily/weekly summaries from jarvis_tiered_memory.db."""
    if not os.path.exists(tiered_db_path):
        return []
    conn = sqlite3.connect(f"file:{tiered_db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            """
            SELECT record_id, tier, content, timestamp, content_hash, metadata_json
            FROM tiered_memories
            WHERE tier IN ('daily_summary', 'weekly_summary')
            ORDER BY timestamp DESC
            LIMIT ?
            """,
            (max(1, int(limit)),),
        ).fetchall()
        results = []
        for rid, tier, content, ts, chash, meta_raw in rows:
            try:
                meta = json.loads(meta_raw) if meta_raw else {}
            except json.JSONDecodeError:
                meta = {}
            results.append({
                "record_id": rid,
                "tier": tier,
                "content": content,
                "timestamp": ts,
                "content_hash": chash,
                "meta": meta,
            })
        return results
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def get_compact_summary_context(tiered_db_path: str, max_chars: int = 900) -> str:
    """Return a compact cross-time summary snippet safe to inject into LLM prompts."""
    summaries = get_latest_summaries(tiered_db_path, limit=2)
    if not summaries:
        return ""
    joined = "\n\n".join(s["content"] for s in summaries)
    if len(joined) > max_chars:
        joined = joined[: max_chars - 3].rstrip() + "..."
    return "[CROSS-TIME MEMORY SUMMARY]:\n" + joined
