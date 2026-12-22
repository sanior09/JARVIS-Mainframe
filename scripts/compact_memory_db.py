#!/usr/bin/env python3
"""
scripts/compact_memory_db.py
─────────────────────────────────────────────────────────────────────────────
Safe Inspection, Multi-DB Audit, Backup & Compaction Utility for J.A.R.V.I.S.

Default mode is READ-ONLY (`--dry-run`): reports exact file size, page stats,
freelist pages (reclaimable without deleting ANY rows via VACUUM), and per-table
row counts.

Modes:
  python scripts/compact_memory_db.py
      Read-only inspection of canonical jarvis.db

  python scripts/compact_memory_db.py --audit-all
      Read-only audit of ALL SQLite stores in data/ plus legacy jarvis_memory.db
      vs jarvis.db overlap check (checks for any non-overlapping rows before archiving).

  python scripts/compact_memory_db.py --strip-checkpoints --backup
      Backs up jarvis.db into data/backups/, removes legacy LangGraph
      `checkpoints` & `writes` tables from jarvis.db (now stored in
      data/jarvis_checkpoints.sqlite), and runs VACUUM.

  python scripts/compact_memory_db.py --prune-checkpoints-keep 20 --backup
      Backs up jarvis_checkpoints.sqlite, keeps only the latest N checkpoints
      per thread_id, removes orphaned writes, and runs VACUUM.

  python scripts/compact_memory_db.py --vacuum --backup
      Creates a timestamped SQLite online backup first, then runs VACUUM.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

try:
    from jarvis_core.database import (
        CHECKPOINTS_DB_PATH as _CHECKPOINTS_DB,
        DB_BACKUP_DIR as _BACKUP_DIR,
        JARVIS_DB_PATH as _RESOLVED_DB,
        LEGACY_MEMORY_DB_PATH as _LEGACY_DB,
        get_storage_layout,
    )
    DEFAULT_DB = Path(_RESOLVED_DB)
    DEFAULT_CHECKPOINTS_DB = Path(_CHECKPOINTS_DB)
    DEFAULT_LEGACY_DB = Path(_LEGACY_DB)
    DEFAULT_BACKUP_DIR = Path(_BACKUP_DIR)
except Exception:
    DEFAULT_DB = _REPO_ROOT / "data" / "jarvis.db"
    DEFAULT_CHECKPOINTS_DB = _REPO_ROOT / "data" / "jarvis_checkpoints.sqlite"
    DEFAULT_LEGACY_DB = _REPO_ROOT / "data" / "jarvis_memory.db"
    DEFAULT_BACKUP_DIR = _REPO_ROOT / "data" / "backups"

    def get_storage_layout() -> dict[str, str]:
        return {
            "main_db": str(DEFAULT_DB),
            "checkpoints_db": str(DEFAULT_CHECKPOINTS_DB),
        }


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
        raw_tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
            ).fetchall()
        ]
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


def compare_legacy_memory(legacy_path: Path, main_path: Path) -> Dict[str, Any]:
    """Read-only comparison of user-memory tables between legacy jarvis_memory.db and jarvis.db."""
    if not legacy_path.exists() or not main_path.exists():
        return {"comparable": False}

    key_tables = [
        ("episodic_memory", ("user_text", "jarvis_resp")),
        ("knowledge_graph", None),
        ("memories", None),
        ("user_profile", None),
        ("tasks", None),
        ("calendar_events", None),
        ("jarvis_task_queue", ("user_text", "timestamp")),
    ]

    leg = sqlite3.connect(f"file:{legacy_path}?mode=ro", uri=True, timeout=10.0)
    cur = sqlite3.connect(f"file:{main_path}?mode=ro", uri=True, timeout=10.0)
    try:
        leg_tables = {r[0] for r in leg.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        cur_tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        diff: Dict[str, Any] = {}
        for tbl, cols in key_tables:
            l_cnt = leg.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0] if tbl in leg_tables else None
            c_cnt = cur.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0] if tbl in cur_tables else None
            entry: Dict[str, Any] = {"legacy_rows": l_cnt, "main_rows": c_cnt}
            if cols and tbl in leg_tables and tbl in cur_tables and l_cnt and l_cnt > 0:
                l_cols = {r[1] for r in leg.execute(f'PRAGMA table_info("{tbl}")').fetchall()}
                c_cols = {r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()}
                if all(col in l_cols and col in c_cols for col in cols):
                    col_expr = ", ".join(f'COALESCE("{col}", \'\')' for col in cols)
                    l_set = set(leg.execute(f'SELECT {col_expr} FROM "{tbl}"').fetchall())
                    c_set = set(cur.execute(f'SELECT {col_expr} FROM "{tbl}"').fetchall())
                    entry["unique_only_in_legacy"] = len(l_set - c_set)
            diff[tbl] = entry
        return {"comparable": True, "tables": diff}
    finally:
        leg.close()
        cur.close()


def audit_all_databases(data_dir: Path) -> Dict[str, Any]:
    dbs = sorted(
        list(data_dir.glob("*.db")) + list(data_dir.glob("*.sqlite"))
    )
    reports = [inspect_database(p) for p in dbs]
    total_mb = round(sum(r.get("size_mb", 0.0) for r in reports), 2)
    return {
        "data_dir": str(data_dir),
        "total_sqlite_files": len(reports),
        "total_size_mb": total_mb,
        "databases": reports,
        "legacy_vs_main": compare_legacy_memory(DEFAULT_LEGACY_DB, DEFAULT_DB),
    }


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


def strip_checkpoints_from_main(
    db_path: Path,
    backup_dir: Path,
    create_backup: bool = True,
) -> Dict[str, Any]:
    """Removes legacy LangGraph `checkpoints` & `writes` tables from jarvis.db and VACUUMs."""
    if not create_backup:
        raise SystemExit("Refusing to strip checkpoints without --backup flag for data safety.")
    before = inspect_database(db_path)
    bkp = backup_database(db_path, backup_dir)

    conn = sqlite3.connect(str(db_path), timeout=30.0)
    removed: Dict[str, int] = {}
    try:
        existing = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        for tbl in ("writes", "checkpoints"):
            if tbl in existing:
                removed[tbl] = conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
                conn.execute(f'DELETE FROM "{tbl}"')
                conn.execute(f'DROP TABLE "{tbl}"')
        conn.commit()
        conn.execute("VACUUM;")
        conn.commit()
    finally:
        conn.close()

    after = inspect_database(db_path)
    return {
        "mode": "strip_checkpoints_and_vacuum",
        "backup_path": str(bkp),
        "removed_rows": removed,
        "before_size_mb": before.get("size_mb"),
        "after_size_mb": after.get("size_mb"),
        "reclaimed_mb": round((before.get("size_mb") or 0) - (after.get("size_mb") or 0), 2),
        "after_report": after,
    }


def prune_checkpoints_db(
    cp_path: Path,
    keep_per_thread: int,
    backup_dir: Path,
    create_backup: bool = True,
) -> Dict[str, Any]:
    """Keeps only the latest N checkpoints per thread_id in jarvis_checkpoints.sqlite and VACUUMs."""
    if not create_backup:
        raise SystemExit("Refusing to prune checkpoints without --backup flag for data safety.")
    keep = max(1, int(keep_per_thread))
    before = inspect_database(cp_path)
    bkp = backup_database(cp_path, backup_dir)

    conn = sqlite3.connect(str(cp_path), timeout=30.0)
    deleted_cp = 0
    deleted_writes = 0
    try:
        existing = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        if "checkpoints" in existing:
            cur = conn.execute(
                """
                DELETE FROM checkpoints
                WHERE rowid NOT IN (
                    SELECT rowid FROM (
                        SELECT rowid,
                               ROW_NUMBER() OVER (PARTITION BY thread_id ORDER BY rowid DESC) AS rn
                        FROM checkpoints
                    )
                    WHERE rn <= ?
                )
                """,
                (keep,),
            )
            deleted_cp = cur.rowcount if cur.rowcount >= 0 else 0
            if "writes" in existing:
                cur_w = conn.execute(
                    """
                    DELETE FROM writes
                    WHERE NOT EXISTS (
                        SELECT 1 FROM checkpoints c
                        WHERE c.thread_id = writes.thread_id
                          AND c.checkpoint_ns = writes.checkpoint_ns
                          AND c.checkpoint_id = writes.checkpoint_id
                    )
                    """
                )
                deleted_writes = cur_w.rowcount if cur_w.rowcount >= 0 else 0
        conn.commit()
        conn.execute("VACUUM;")
        conn.commit()
    finally:
        conn.close()

    after = inspect_database(cp_path)
    return {
        "mode": "prune_checkpoints",
        "backup_path": str(bkp),
        "keep_per_thread": keep,
        "deleted_checkpoints": deleted_cp,
        "deleted_writes": deleted_writes,
        "before_size_mb": before.get("size_mb"),
        "after_size_mb": after.get("size_mb"),
        "reclaimed_mb": round((before.get("size_mb") or 0) - (after.get("size_mb") or 0), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit, back up, and safely compact J.A.R.V.I.S. SQLite stores")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--checkpoints-db", type=Path, default=DEFAULT_CHECKPOINTS_DB)
    parser.add_argument("--audit-all", action="store_true", help="Read-only audit of every SQLite DB in data/")
    parser.add_argument("--vacuum", action="store_true", help="Run VACUUM to reclaim free pages (requires --backup)")
    parser.add_argument("--strip-checkpoints", action="store_true", help="Remove legacy checkpoints/writes from jarvis.db and VACUUM (requires --backup)")
    parser.add_argument("--prune-checkpoints-keep", type=int, default=0, help="Keep only latest N checkpoints per thread in jarvis_checkpoints.sqlite (requires --backup)")
    parser.add_argument("--backup", action="store_true", help="Create safe SQLite online backup before modifying")
    parser.add_argument("--backup-dir", type=Path, default=DEFAULT_BACKUP_DIR, help="Destination folder for DB backups")
    args = parser.parse_args()

    if args.audit_all:
        print(json.dumps({"mode": "audit_all_readonly", "report": audit_all_databases(args.db.parent)}, ensure_ascii=False, indent=2))
        return

    if args.strip_checkpoints:
        result = strip_checkpoints_from_main(args.db, args.backup_dir, create_backup=args.backup)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if args.prune_checkpoints_keep > 0:
        result = prune_checkpoints_db(args.checkpoints_db, args.prune_checkpoints_keep, args.backup_dir, create_backup=args.backup)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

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
                "reclaimed_mb": round((before.get("size_mb") or 0) - (after.get("size_mb") or 0), 2),
                "tables": after.get("tables", []),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
