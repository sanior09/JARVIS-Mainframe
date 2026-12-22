"""
Tests for the separated J.A.R.V.I.S. memory storage architecture:
1. Canonical path registry shared between database.py and config.py
2. server_monitor multi-store breakdown pointing at jarvis.db (not legacy jarvis_memory.db)
3. Safe strip_checkpoints_from_main & prune_checkpoints_db on synthetic temp DBs
4. Flask GET /api/v2/memory/stats exposing multi-store footprint
5. jarvis.py SqliteSaver uses CHECKPOINTS_DB_PATH (never JARVIS_DB_PATH)
"""

from pathlib import Path
import sqlite3
from flask import Flask

from jarvis_core import config, database
from jarvis_core.server_monitor import DEFAULT_DB_PATH, check_database_and_cache
from jarvis_core.web_v2_blueprint import register_subsystems_v2_routes
from scripts.compact_memory_db import prune_checkpoints_db, strip_checkpoints_from_main


def test_canonical_db_paths_are_unified():
    layout = database.get_storage_layout()
    assert layout["main_db"] == database.JARVIS_DB_PATH == config.JARVIS_DB_PATH
    assert layout["checkpoints_db"] == database.CHECKPOINTS_DB_PATH == config.CHECKPOINTS_DB_PATH
    assert layout["tiered_memory_db"] == database.TIERED_MEMORY_DB_PATH == config.TIERED_MEMORY_DB_PATH
    assert layout["knowledge_graph_db"] == database.KNOWLEDGE_GRAPH_DB_PATH == config.KNOWLEDGE_GRAPH_DB_PATH
    assert layout["anomaly_db"] == database.ANOMALY_DB_PATH == config.ANOMALY_DB_PATH
    assert DEFAULT_DB_PATH == database.JARVIS_DB_PATH
    assert Path(DEFAULT_DB_PATH).name == "jarvis.db"


def test_server_monitor_reports_multi_store_layout():
    res = check_database_and_cache(deep_check=False)
    assert res["status"] == "success"
    stores = res.get("stores", {})
    for key in ("main_db", "checkpoints_db", "tiered_memory_db", "knowledge_graph_db", "anomaly_db", "chroma_db_dir"):
        assert key in stores, f"missing store {key}"


def test_strip_checkpoints_preserves_durable_memory(tmp_path: Path):
    db_path = tmp_path / "jarvis_test.db"
    bkp_dir = tmp_path / "backups"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE episodic_memory (id INTEGER PRIMARY KEY, user_text TEXT, jarvis_resp TEXT)")
    conn.execute("INSERT INTO episodic_memory (user_text, jarvis_resp) VALUES ('hi', 'hello sir')")
    conn.execute("CREATE TABLE checkpoints (thread_id TEXT, checkpoint_ns TEXT, checkpoint_id TEXT, blob BLOB)")
    conn.execute("CREATE TABLE writes (thread_id TEXT, checkpoint_ns TEXT, checkpoint_id TEXT, blob BLOB)")
    conn.execute("INSERT INTO checkpoints VALUES ('t1', '', 'c1', ?)", (b'x' * 200000,))
    conn.execute("INSERT INTO writes VALUES ('t1', '', 'c1', ?)", (b'y' * 200000,))
    conn.commit()
    conn.close()

    report = strip_checkpoints_from_main(db_path, bkp_dir, create_backup=True)
    assert Path(report["backup_path"]).exists()
    assert report["removed_rows"]["checkpoints"] == 1
    assert report["removed_rows"]["writes"] == 1
    assert report["after_size_mb"] < report["before_size_mb"]

    conn = sqlite3.connect(str(db_path))
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "episodic_memory" in tables
    assert "checkpoints" not in tables
    assert "writes" not in tables
    assert conn.execute("SELECT COUNT(*) FROM episodic_memory").fetchone()[0] == 1
    conn.close()


def test_prune_checkpoints_keeps_latest_n_per_thread(tmp_path: Path):
    cp_path = tmp_path / "cp.sqlite"
    bkp_dir = tmp_path / "backups"
    conn = sqlite3.connect(str(cp_path))
    conn.execute("CREATE TABLE checkpoints (thread_id TEXT, checkpoint_ns TEXT, checkpoint_id TEXT)")
    conn.execute("CREATE TABLE writes (thread_id TEXT, checkpoint_ns TEXT, checkpoint_id TEXT)")
    for i in range(1, 6):
        conn.execute("INSERT INTO checkpoints VALUES ('t1', '', ?)", (f"c{i}",))
        conn.execute("INSERT INTO writes VALUES ('t1', '', ?)", (f"c{i}",))
    conn.commit()
    conn.close()

    res = prune_checkpoints_db(cp_path, keep_per_thread=2, backup_dir=bkp_dir, create_backup=True)
    assert Path(res["backup_path"]).exists()
    assert res["deleted_checkpoints"] == 3
    assert res["deleted_writes"] == 3

    conn = sqlite3.connect(str(cp_path))
    kept = [r[0] for r in conn.execute("SELECT checkpoint_id FROM checkpoints ORDER BY rowid").fetchall()]
    assert kept == ["c4", "c5"]
    conn.close()


def test_api_v2_memory_stats_includes_stores():
    app = Flask(__name__)
    register_subsystems_v2_routes(app)
    client = app.test_client()
    r = client.get("/api/v2/memory/stats")
    assert r.status_code == 200
    payload = r.get_json()
    assert payload["ok"] is True
    assert "stores" in payload
    assert "main_db" in payload["stores"]
    assert "checkpoints_db" in payload["stores"]


def test_jarvis_py_uses_checkpoints_db_for_sqlitesaver():
    src = Path(r"C:\JARVIS\jarvis.py").read_text(encoding="utf-8", errors="ignore")
    assert "conn = ThreadSafeDB.connect(CHECKPOINTS_DB_PATH, check_same_thread=False)" in src
    assert "memory_saver = SqliteSaver(conn)" in src
