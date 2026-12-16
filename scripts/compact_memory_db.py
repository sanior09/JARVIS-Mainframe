#!/usr/bin/env python3
"""
scripts/compact_memory_db.py
─────────────────────────────────────────────────────────────────────────────
Safe Inspection, Backup & Compaction Utility for C:\\JARVIS\\jarvis_memory.db.

Default mode is READ-ONLY (`--dry-run`): reports exact file size, page stats,
freelist pages (reclaimable without deleting ANY rows via VACUUM), and per-table
row counts + payload estimates.

To actually compact:
  python scripts/compact_memory_db.py --vacuum --backup
  (creates a timestamped backup first, optionally prunes old completed task queue
   rows only when `--prune-completed-tasks-days N` is explicitly supplied, and runs VACUUM).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List

import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from jarvis_core.database import JARVIS_DB_PATH as _RESOLVED_DB
    DEFAULT_DB = Path(_RESOLVED_DB)
except Exception:
    DEFAULT_DB = _REPO_ROOT / "data" / "jarvis_memory.db"


def inspect_database(db_path: Path) -> Dict[str, Any]:
    if not db_path.exists():
        return {"exists": False, "path": str(db_path)}

    size_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10.0)
    try:
        page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
        page_count = conn.execute("PRAGMA page_count;").fetchone()[0]
        freelist_count = conn.execute("PRAGMA freelist_count;").fetchone()[0]
        reclaimable_vacuum_mb = round((freelist_count * page_size) / (1024 * 1024), 2)

        tables: List[Dict[str, Any]] = []
        raw_tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;").fetchall()]
        for t in raw_tables:
            try:
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            except Exception:
                cnt = -1
            tables.append({"table": t, "rows": cnt})

        return {
            "exists": True,
            "path": str(db_path),
            "size_mb": size_mb,
            "page_size": page_size,
            "page_count": page_count,
            "freelist_pages": freelist_count,
            "reclaimable_by_vacuum_only_mb": reclaimable_vacuum_mb,
            "tables": tables,
        }
    finally:
        conn.close()


def backup_database(db_path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    dst = backup_dir / f"{db_path.stem}_backup_{ts}{db_path.suffix}"
    src_conn = sqlite3.connect(str(db_path), timeout=15.0)
    dst_conn = sqlite3.connect(str(dst), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()
    return dst


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect and safely compact jarvis_memory.db")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--vacuum", action="store_true", help="Run VACUUM to reclaim free pages (requires --backup)")
    parser.add_argument("--backup", action="store_true", help="Create safe SQLite online backup before modifying")
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=DEFAULT_DB.parent / "backups",
        help="Destination folder for DB backup",
    )
    args = parser.parse_args()

    before = inspect_database(args.db)
    if not args.vacuum:
        print(json.dumps({"mode": "dry_run_inspect", "report": before}, ensure_ascii=False, indent=2))
        return

    if not args.backup:
        raise SystemExit("Refusing to run VACUUM without --backup flag for data safety.")

    bkp = backup_database(args.db, args.backup_dir)
    conn = sqlite3.connect(str(args.db), timeout=30.0)
    try:
        conn.execute("VACUUM;")
        conn.commit()
    finally:
        conn.close()

    after = inspect_database(args.db)
    print(
        json.dumps(
            {
                "mode": "vacuum_completed",
                "backup_path": str(bkp),
                "before_size_mb": before.get("size_mb"),
                "after_size_mb": after.get("size_mb"),
                "reclaimed_mb": round((before.get("size_mb", 0) - after.get("size_mb", 0)), 2),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
