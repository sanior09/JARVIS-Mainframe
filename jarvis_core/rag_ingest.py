"""
jarvis_core/rag_ingest.py
─────────────────────────────────────────────────────
Omni-Reader RAG Ingestion, ChromaDB Bucket Auto-Router, and Multi-Bucket
Semantic Retrieval. Heavy parsers (fitz, python-docx, langchain_text_splitters)
are lazily imported only when ingestion actually executes to conserve RAM.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
from typing import Any, Callable, Dict, List, Optional, Tuple

logger = logging.getLogger("JARVIS.RAGIngest")

DEFAULT_FILE_TYPES = [".py", ".txt", ".md", ".html", ".css", ".js", ".json", ".pdf", ".docx"]
SKIP_DIRS = {".git", "__pycache__", "node_modules", "jarvis_vector_db", ".vscode"}
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024

RESEARCH_KEYWORDS = (
    "research", "trend", "paper", "study", "arxiv", "news", "survey",
    "report", "benchmark", "วิจัย", "ข่าว", "สรุป",
)
PERSONAL_KEYWORDS = (
    "personal", "profile", "diary", "journal", "private", "owner",
    "chat_history", "memory", "ประวัติ", "ส่วนตัว", "โปรไฟล์", "ความจำ",
)


def resolve_ingest_target(
    file_path: str,
    ext: str,
    tag: str = "ingested_knowledge",
    collections: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, str]:
    """Route ingested files to the matching ChromaDB collection automatically."""
    cols = collections or {}
    norm = f"{file_path} {tag}".lower().replace("\\", "/")
    if any(k in norm for k in RESEARCH_KEYWORDS):
        return cols.get("research_notes"), "research_notes"
    if any(k in norm for k in PERSONAL_KEYWORDS):
        return cols.get("personal_memories"), "personal_memories"
    if ext in (".pdf", ".docx", ".md", ".txt", ".py", ".js", ".html", ".css", ".json"):
        return cols.get("jarvis_document_brain"), "jarvis_document_brain"
    return cols.get("personal_memories"), "personal_memories"


def ingest_local_directory(
    directory_path: str,
    collections: Dict[str, Any],
    file_types: Optional[List[str]] = None,
    tag: str = "ingested_knowledge",
    image_callback: Optional[Callable[[str, str], None]] = None,
) -> str:
    """Scan a directory and automatically route supported files into ChromaDB buckets."""
    if not os.path.exists(directory_path):
        return f"ไม่พบโฟลเดอร์ที่ระบุครับท่าน: {directory_path}"

    allowed_exts = file_types if file_types is not None else DEFAULT_FILE_TYPES
    count = 0
    ignored = 0
    bucket_counts: Dict[str, int] = {}

    try:
        import fitz  # type: ignore
    except ImportError:
        fitz = None
    try:
        from docx import Document as DocxDocument  # type: ignore
    except ImportError:
        DocxDocument = None
    try:
        from langchain_text_splitters import RecursiveCharacterTextSplitter  # type: ignore

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1500,
            chunk_overlap=150,
            separators=["\n\n", "\n", " ", ""],
        )
    except ImportError:
        text_splitter = None

    for root, dirs, files in os.walk(directory_path):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in allowed_exts:
                ignored += 1
                continue

            file_path = os.path.join(root, file)
            if ext in (".jpg", ".jpeg", ".png", ".webp"):
                if image_callback is not None:
                    threading.Thread(target=image_callback, args=(file_path, file), daemon=True).start()
                    count += 1
                continue

            if ext in (".pyc", ".exe", ".db", ".sqlite", ".bin"):
                ignored += 1
                continue

            try:
                stat_res = os.stat(file_path)
                if stat_res.st_size > MAX_FILE_SIZE_BYTES:
                    ignored += 1
                    continue
                file_mtime = int(stat_res.st_mtime)

                target_collection, bucket_name = resolve_ingest_target(file_path, ext, tag, collections)
                if target_collection is None:
                    ignored += 1
                    continue

                # Skip unchanged files so restarts never re-embed duplicates
                try:
                    existing = target_collection.get(
                        where={"path": file_path},
                        limit=1,
                        include=["metadatas"],
                    )
                    existing_ids = existing.get("ids") or []
                    if existing_ids:
                        metas = existing.get("metadatas") or [{}]
                        prev_mtime = (metas[0] or {}).get("mtime")
                        if prev_mtime is None or int(prev_mtime) == file_mtime:
                            continue
                except Exception:
                    pass

                extracted_text = ""
                if ext == ".pdf" and fitz:
                    with fitz.open(file_path) as doc:
                        extracted_text = "\n".join(page.get_text() for page in doc)
                elif ext == ".docx" and DocxDocument:
                    doc = DocxDocument(file_path)
                    extracted_text = "\n".join(para.text for para in doc.paragraphs)
                else:
                    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                        extracted_text = f.read()

                if not extracted_text.strip():
                    continue

                if text_splitter:
                    chunks = text_splitter.split_text(extracted_text)
                else:
                    chunks = [extracted_text[i : i + 2000] for i in range(0, len(extracted_text), 2000)]

                path_hash = hashlib.md5(file_path.encode("utf-8", errors="ignore")).hexdigest()[:12]
                batch_docs = [f"File: {file}\nPath: {file_path}\nContent: {chunk}" for chunk in chunks]
                batch_metas = [{"path": file_path, "type": tag, "bucket": bucket_name, "mtime": file_mtime} for _ in chunks]
                batch_ids = [f"ingest_{path_hash}_{idx}" for idx in range(len(chunks))]
                for b_start in range(0, len(batch_ids), 64):
                    target_collection.upsert(
                        documents=batch_docs[b_start : b_start + 64],
                        metadatas=batch_metas[b_start : b_start + 64],
                        ids=batch_ids[b_start : b_start + 64],
                    )
                bucket_counts[bucket_name] = bucket_counts.get(bucket_name, 0) + 1
                count += 1
            except (IOError, OSError, FileNotFoundError, PermissionError) as e:
                logger.error(f"Failed to ingest {file_path}: {e}")
                ignored += 1

    msg = f"การดูดซับข้อมูล Omni-Reader เสร็จสิ้น! ประมวลผลไป {count} ไฟล์ "
    if bucket_counts:
        breakdown = ", ".join(f"{k}={v}" for k, v in sorted(bucket_counts.items()))
        msg += f"({breakdown}) "
    if ignored > 0:
        msg += f"(ข้าม {ignored} ไฟล์ที่อ่านไม่ได้) "
    msg += "กระผมพร้อมตอบคำถามเกี่ยวกับเอกสารแล้วครับ"
    return msg


def query_semantic_memories(
    query: str,
    collections: Dict[str, Any],
    jarvis_db_path: str,
    db_connect_fn: Callable[..., Any],
    limit: int = 5,
    max_distance: float = 0.6,
) -> str:
    """Query SQLite knowledge_graph + all active ChromaDB buckets."""
    if not query:
        return ""

    graph_context = ""
    try:
        with db_connect_fn(jarvis_db_path, check_same_thread=False) as conn:
            c = conn.cursor()
            kw = query.split()
            if kw:
                c.execute(
                    "SELECT entity_a, relation, entity_b FROM knowledge_graph "
                    "WHERE entity_a LIKE ? OR entity_b LIKE ? LIMIT 5",
                    (f"%{kw[0].lower()}%", f"%{kw[0].lower()}%"),
                )
                rows = c.fetchall()
                if rows:
                    graph_context = "\n[Graph-RAG Node Network]:\n" + "\n".join(
                        f"- {r[0]} {r[1]} {r[2]}" for r in rows
                    )
    except Exception:
        pass

    combined_docs: List[str] = []
    for bucket_label in ("personal_memories", "jarvis_document_brain", "research_notes"):
        col = collections.get(bucket_label)
        if col is None:
            continue
        try:
            p_res = col.query(
                query_texts=[query],
                n_results=limit,
                include=["documents", "metadatas", "distances"],
            )
        except Exception:
            continue
        if not p_res or not isinstance(p_res, dict):
            continue
        docs = (p_res.get("documents") or [[]])[0]
        metas = (p_res.get("metadatas") or [[]])[0]
        distances = (p_res.get("distances") or [[]])[0]
        for i, doc in enumerate(docs):
            if i < len(distances) and distances[i] < max_distance:
                meta = metas[i] if (i < len(metas) and metas[i] is not None) else {}
                m_type = meta.get("type", "knowledge")
                timestamp = meta.get("timestamp", "N/A")
                combined_docs.append(f"◆ [{bucket_label}/{m_type} @ {timestamp}]: {doc}")

    if combined_docs:
        return graph_context + "\n[คลังความจำ Neural Matrix]:\n" + "\n".join(combined_docs)
    return graph_context
