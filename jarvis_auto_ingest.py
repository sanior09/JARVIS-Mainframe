"""
jarvis_auto_ingest.py
─────────────────────────────────────────────────────
Lightweight background auto-ingestion watcher for J.A.R.V.I.S.
Monitors drop folders (learned_data, docs, data/trending_news) and automatically
triggers Omni-Reader ingestion + ChromaDB bucket routing whenever files are
added or modified. Uses only os.stat() polling (near-zero CPU/RAM).
"""

import logging
import os
import threading
import time
from typing import Callable, Dict, List, Optional

logger = logging.getLogger("JARVIS.AutoIngest")

SUPPORTED_EXTENSIONS = {".py", ".txt", ".md", ".html", ".css", ".js", ".json", ".pdf", ".docx"}
IGNORED_PREFIXES = ("~$", ".")
IGNORED_SUFFIXES = (".tmp", ".part", ".crdownload")
MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024

_WATCHER_THREAD: Optional[threading.Thread] = None
_WATCHER_STOP = threading.Event()
_RUN_LOCK = threading.Lock()
_LAST_SNAPSHOT: Dict[str, int] = {}


def get_watch_dirs(base_dir: str) -> List[str]:
    """Return canonical knowledge drop folders inside base_dir."""
    candidates = [
        os.path.join(base_dir, "learned_data"),
        os.path.join(base_dir, "docs"),
        os.path.join(base_dir, "data", "trending_news"),
    ]
    for d in candidates:
        os.makedirs(d, exist_ok=True)
    return candidates


def _snapshot_dirs(dirs: List[str]) -> Dict[str, int]:
    """Collect {file_path: mtime_int} for supported files with minimal overhead."""
    snap: Dict[str, int] = {}
    for folder in dirs:
        if not os.path.isdir(folder):
            continue
        for root, subdirs, files in os.walk(folder):
            subdirs[:] = [d for d in subdirs if d not in (".git", "__pycache__", "node_modules", "jarvis_vector_db", ".vscode")]
            for name in files:
                low = name.lower()
                if name.startswith(IGNORED_PREFIXES) or low.endswith(IGNORED_SUFFIXES):
                    continue
                ext = os.path.splitext(low)[1]
                if ext not in SUPPORTED_EXTENSIONS:
                    continue
                fp = os.path.join(root, name)
                try:
                    st = os.stat(fp)
                    if st.st_size == 0 or st.st_size > MAX_FILE_SIZE_BYTES:
                        continue
                    snap[fp] = int(st.st_mtime)
                except OSError:
                    continue
    return snap


def find_changed_dirs(prev_snap: Dict[str, int], curr_snap: Dict[str, int]) -> List[str]:
    """Return unique parent directories containing newly added or modified files."""
    changed = set()
    for fp, mtime in curr_snap.items():
        if prev_snap.get(fp) != mtime:
            changed.add(os.path.dirname(fp))
    return sorted(changed)


def run_ingestion(
    personal_collection,
    base_dir: str,
    ingest_fn: Optional[Callable[[str], str]] = None,
    only_changed: bool = False,
) -> Dict[str, str]:
    """
    Scan watch directories and ingest files via ingest_fn (Omni-Reader + Auto-Router).
    If only_changed=True, only directories with new/modified files since last snapshot are ingested.
    """
    global _LAST_SNAPSHOT
    results: Dict[str, str] = {}
    if ingest_fn is None:
        logger.debug("[AUTO-INGEST] ingest_fn not ready yet; skipping cycle.")
        return results

    if not _RUN_LOCK.acquire(blocking=False):
        logger.debug("[AUTO-INGEST] Previous ingestion cycle still running; skipping.")
        return results

    try:
        watch_dirs = get_watch_dirs(base_dir)
        curr_snap = _snapshot_dirs(watch_dirs)
        if only_changed and _LAST_SNAPSHOT:
            target_dirs = find_changed_dirs(_LAST_SNAPSHOT, curr_snap)
        else:
            target_dirs = watch_dirs

        if not target_dirs:
            return results

        for folder in target_dirs:
            try:
                res = ingest_fn(folder)
                results[folder] = str(res)
                logger.info(f"[AUTO-INGEST] Synced {folder}: {res}")
            except Exception as e:
                logger.error(f"[AUTO-INGEST] Failed syncing {folder}: {e}")
                results[folder] = f"ERROR: {e}"

        _LAST_SNAPSHOT = curr_snap
    finally:
        _RUN_LOCK.release()
    return results


def start_watcher(
    personal_collection,
    base_dir: str,
    ingest_fn_getter: Callable[[], Optional[Callable[[str], str]]],
    poll_seconds: int = 30,
    initial_delay_seconds: int = 5,
) -> threading.Thread:
    """
    Start a single daemon watcher thread that polls drop folders for new/modified files
    and auto-ingests them into the matching ChromaDB bucket with no manual scan command.
    """
    global _WATCHER_THREAD
    if _WATCHER_THREAD is not None and _WATCHER_THREAD.is_alive():
        return _WATCHER_THREAD

    _WATCHER_STOP.clear()

    def _loop():
        # Let main app finish defining ingest_local_directory_operation and booting cleanly
        if _WATCHER_STOP.wait(timeout=initial_delay_seconds):
            return

        # Initial baseline sync on startup (skips unchanged files via ChromaDB mtime check)
        fn = ingest_fn_getter()
        if fn is not None:
            run_ingestion(personal_collection, base_dir, ingest_fn=fn, only_changed=False)
        else:
            # Record initial snapshot so we don't miss subsequent edits
            _LAST_SNAPSHOT.update(_snapshot_dirs(get_watch_dirs(base_dir)))

        while not _WATCHER_STOP.wait(timeout=max(5, poll_seconds)):
            fn = ingest_fn_getter()
            if fn is None:
                continue
            run_ingestion(personal_collection, base_dir, ingest_fn=fn, only_changed=True)

    _WATCHER_THREAD = threading.Thread(target=_loop, name="JARVIS-AutoIngestWatcher", daemon=True)
    _WATCHER_THREAD.start()
    logger.info(f"[AUTO-INGEST] Live folder watcher started (poll={poll_seconds}s).")
    return _WATCHER_THREAD


def stop_watcher():
    """Signal the background watcher thread to exit cleanly."""
    _WATCHER_STOP.set()
