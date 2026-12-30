"""
jarvis_core/research_wall.py
─────────────────────────────────────────────────────
Dynamic Multi-Card Research Wall HUD (ROSE-style floating library wall).
Pulls matching reports, saved memories, knowledge graph links, tiered summaries,
and local docs for a topic and formats them into sleek cards for the Live HUD.
"""

from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

_LOCK = threading.RLock()
_WALL_STATE: Dict[str, Any] = {
    "visible": False,
    "topic": "",
    "cards": [],
    "updated_at": 0.0,
    "revision": 0,
}
_ACTIVITY_LOG: Deque[Dict[str, Any]] = deque(maxlen=40)


def log_hud_activity(category: str, message: str) -> None:
    with _LOCK:
        _ACTIVITY_LOG.append({
            "timestamp": time.time(),
            "category": str(category or "INFO").upper()[:16],
            "message": str(message or "")[:240],
        })


_SPLIT_TOKENS_RE = re.compile(r"[^0-9a-zA-Z\u0E00-\u0E7F]+")


def _extract_headings(content: str, max_headings: int = 12) -> str:
    headings: List[str] = []
    for line in content.splitlines()[:160]:
        stripped = line.strip()
        if stripped.startswith("#"):
            headings.append(stripped.lstrip("#").strip())
            if len(headings) >= max_headings:
                break
    return " ".join(headings).lower()


def _score_doc_match(
    fn: str,
    rel_path: str,
    content_low: str,
    headings_low: str,
    terms: List[str],
) -> Tuple[float, List[str]]:
    stem_low = os.path.splitext(fn)[0].lower()
    stem_tokens = set(t for t in _SPLIT_TOKENS_RE.split(stem_low) if t)
    rel_low = rel_path.lower()
    phrase = " ".join(terms).strip()
    phrase_compact = re.sub(r"[^0-9a-zA-Z\u0E00-\u0E7F]+", "", phrase)
    stem_compact = re.sub(r"[^0-9a-zA-Z\u0E00-\u0E7F]+", "", stem_low)

    hay = f"{fn.lower()}\n{content_low}"
    hits = [t for t in terms if t in hay]
    if not hits:
        return 0.0, []

    score = 0.0
    # Distinct term coverage (multi-term queries strongly reward covering more terms)
    score += len(hits) * 14.0
    if len(terms) > 1 and phrase and phrase in content_low:
        score += 10.0

    # Filename stem signals (exact phrase > whole token > substring)
    if len(terms) > 1 and phrase_compact and phrase_compact in stem_compact:
        score += 35.0
    for t in hits:
        if t in stem_tokens:
            score += 30.0
        elif t in stem_low:
            score += 18.0

    # Markdown heading signals
    if headings_low:
        if len(terms) > 1 and phrase and phrase in headings_low:
            score += 15.0
        for t in hits:
            if t in headings_low:
                score += 10.0

    # Capped term frequency in document body
    for t in hits:
        tf = content_low.count(t)
        if tf > 0:
            score += min(tf, 8) * 1.5

    # Small tie-breaker boost for curated knowledge_pack reference docs
    if rel_low.startswith("docs/knowledge_pack/"):
        score += 3.0

    return round(score, 2), hits


def _pick_excerpt(content: str, content_low: str, hits: List[str], terms: List[str]) -> str:
    pos = -1
    if len(terms) > 1:
        pos = content_low.find(" ".join(terms))
    if pos < 0:
        # Prefer first hit that actually appears in body content (highest specificity first: longest)
        for t in sorted(hits, key=len, reverse=True):
            p = content_low.find(t)
            if p >= 0:
                pos = p
                break
    start = max(0, pos - 80) if pos >= 0 else 0
    return content[start : start + 420].strip()


def _search_docs(base_dir: str, terms: List[str], max_cards: int = 4) -> List[Dict[str, Any]]:
    candidates: List[Tuple[float, str, Dict[str, Any]]] = []
    scan_roots = [
        os.path.join(base_dir, "docs"),
        os.path.join(base_dir, "learned_data"),
        os.path.join(base_dir, "data", "trending_news"),
    ]
    for folder in scan_roots:
        if not os.path.isdir(folder):
            continue
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "images")]
            for fn in sorted(files):
                if not fn.lower().endswith((".md", ".txt", ".json")):
                    continue
                fp = os.path.join(root, fn)
                try:
                    if os.path.getsize(fp) > 512 * 1024:
                        continue
                    content = open(fp, "r", encoding="utf-8", errors="ignore").read()
                except OSError:
                    continue
                rel_path = os.path.relpath(fp, base_dir).replace("\\", "/")
                content_low = content.lower()
                headings_low = _extract_headings(content)
                score, hits = _score_doc_match(fn, rel_path, content_low, headings_low, terms)
                if score <= 0.0 or not hits:
                    continue
                excerpt = _pick_excerpt(content, content_low, hits, terms)
                candidates.append((
                    score,
                    rel_path,
                    {
                        "kind": "doc",
                        "title": fn,
                        "subtitle": rel_path,
                        "body": excerpt,
                        "tags": hits[:4],
                        "source": "local_library",
                        "score": score,
                    },
                ))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    cards: List[Dict[str, Any]] = []
    for idx, (_score, _rel, card) in enumerate(candidates[:max_cards], start=1):
        card["id"] = f"doc_{idx}"
        cards.append(card)
    return cards


def _search_sqlite(base_dir: str, terms: List[str]) -> List[Dict[str, Any]]:
    cards: List[Dict[str, Any]] = []
    jarvis_db = os.path.join(base_dir, "data", "jarvis.db")
    if os.path.exists(jarvis_db):
        conn = sqlite3.connect(f"file:{jarvis_db}?mode=ro", uri=True)
        try:
            # 1. Explicit memories
            mem_hits: List[str] = []
            try:
                for ts, content in conn.execute("SELECT timestamp, content FROM memories ORDER BY id DESC LIMIT 120"):
                    low = str(content or "").lower()
                    if any(t in low for t in terms):
                        mem_hits.append(f"[{str(ts)[:10]}] {str(content)[:180]}")
                        if len(mem_hits) >= 5:
                            break
            except sqlite3.OperationalError:
                pass
            if mem_hits:
                cards.append({
                    "id": "mem_notes",
                    "kind": "report",
                    "title": "Saved Memory Notes",
                    "subtitle": f"{len(mem_hits)} matching entries",
                    "body": "\n".join(f"• {m}" for m in mem_hits),
                    "tags": ["memory", *terms[:2]],
                    "source": "jarvis.db/memories",
                })

            # 2. Knowledge graph relations
            rel_hits: List[str] = []
            try:
                for a, rel, b in conn.execute(
                    "SELECT entity_a, relation, entity_b FROM knowledge_graph ORDER BY id DESC LIMIT 200"
                ):
                    row_txt = f"{a} {rel} {b}".lower()
                    if any(t in row_txt for t in terms):
                        rel_hits.append(f"{a} -[{rel}]-> {b}")
                        if len(rel_hits) >= 6:
                            break
            except sqlite3.OperationalError:
                pass
            if rel_hits:
                cards.append({
                    "id": "kg_links",
                    "kind": "relation",
                    "title": "Knowledge Graph Links",
                    "subtitle": f"{len(rel_hits)} connections",
                    "body": "\n".join(f"• {r}" for r in rel_hits),
                    "tags": ["graph", *terms[:2]],
                    "source": "jarvis.db/knowledge_graph",
                })
        finally:
            conn.close()

    # 3. Tiered summaries
    tiered_db = os.path.join(base_dir, "data", "jarvis_tiered_memory.db")
    if os.path.exists(tiered_db):
        conn = sqlite3.connect(f"file:{tiered_db}?mode=ro", uri=True)
        try:
            for rid, tier, content in conn.execute(
                "SELECT record_id, tier, content FROM tiered_memories ORDER BY timestamp DESC LIMIT 6"
            ):
                if any(t in str(content or "").lower() for t in terms):
                    cards.append({
                        "id": f"sum_{rid}",
                        "kind": "metric",
                        "title": f"Cross-Time Summary ({rid})",
                        "subtitle": tier,
                        "body": str(content)[:420],
                        "tags": [tier, *terms[:2]],
                        "source": "jarvis_tiered_memory.db",
                    })
                    break
        except sqlite3.OperationalError:
            pass
        finally:
            conn.close()

    return cards


def pull_research_wall(
    topic: str,
    base_dir: str,
    vector_collections: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Search all local libraries for `topic` and project results onto the live HUD wall."""
    clean_topic = (topic or "").strip()
    if not clean_topic:
        raise ValueError("กรุณาระบุหัวข้อที่ต้องการดึงขึ้นหน้าจอครับท่าน")

    terms = [t.lower() for t in clean_topic.replace(",", " ").split() if len(t.strip()) >= 2]
    if not terms:
        terms = [clean_topic.lower()]

    cards: List[Dict[str, Any]] = []
    cards.extend(_search_docs(base_dir, terms, max_cards=4))
    cards.extend(_search_sqlite(base_dir, terms))

    # Optional semantic search if live Chroma collections are passed
    if vector_collections:
        for bucket in ("jarvis_document_brain", "research_notes", "personal_memories"):
            col = vector_collections.get(bucket)
            if col is None:
                continue
            try:
                res = col.query(query_texts=[clean_topic], n_results=2, include=["documents", "distances"])
                docs = (res.get("documents") or [[]])[0]
                dists = (res.get("distances") or [[]])[0]
                snippets = [d[:220] for d, dist in zip(docs, dists) if dist < 0.7]
                if snippets:
                    cards.append({
                        "id": f"vec_{bucket}",
                        "kind": "report",
                        "title": f"Vector Match ({bucket})",
                        "subtitle": f"{len(snippets)} semantic hits",
                        "body": "\n---\n".join(snippets),
                        "tags": [bucket, *terms[:2]],
                        "source": f"chroma/{bucket}",
                    })
            except Exception:
                continue

    if not cards:
        cards.append({
            "id": "empty_notice",
            "kind": "log",
            "title": f"No local reports for '{clean_topic}'",
            "subtitle": "Library search complete",
            "body": "ยังไม่พบเอกสารหรือความจำที่ตรงกับหัวข้อนี้ในคลังครับ — โยนไฟล์เข้า docs/ หรือ learned_data/ เพื่อเพิ่มเข้าห้องสมุดได้ทันทีครับท่าน",
            "tags": ["empty"],
            "source": "library",
        })

    now = time.time()
    with _LOCK:
        _WALL_STATE["visible"] = True
        _WALL_STATE["topic"] = clean_topic
        _WALL_STATE["cards"] = cards
        _WALL_STATE["updated_at"] = now
        _WALL_STATE["revision"] += 1
    log_hud_activity("WALL", f"Pulled {len(cards)} card(s) for '{clean_topic}'")
    return get_wall_state()


def clear_research_wall() -> Dict[str, Any]:
    now = time.time()
    with _LOCK:
        _WALL_STATE["visible"] = False
        _WALL_STATE["topic"] = ""
        _WALL_STATE["cards"] = []
        _WALL_STATE["updated_at"] = now
        _WALL_STATE["revision"] += 1
    log_hud_activity("WALL", "Cleared research wall")
    return get_wall_state()


def get_wall_state() -> Dict[str, Any]:
    with _LOCK:
        return {
            "visible": _WALL_STATE["visible"],
            "topic": _WALL_STATE["topic"],
            "cards": [dict(c) for c in _WALL_STATE["cards"]],
            "count": len(_WALL_STATE["cards"]),
            "updated_at": _WALL_STATE["updated_at"],
            "revision": _WALL_STATE["revision"],
            "activity_log": list(_ACTIVITY_LOG)[::-1][:15],
        }


def reset_for_tests() -> None:
    with _LOCK:
        _WALL_STATE["visible"] = False
        _WALL_STATE["topic"] = ""
        _WALL_STATE["cards"] = []
        _WALL_STATE["updated_at"] = 0.0
        _WALL_STATE["revision"] = 0
        _ACTIVITY_LOG.clear()
