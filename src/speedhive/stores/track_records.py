"""Shared filesystem helpers for per-org track-record workflow state."""
from __future__ import annotations

import contextlib
import json
import threading
from pathlib import Path
from typing import Dict, Iterator

try:  # POSIX only; elsewhere the thread lock alone still serializes one process
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

from speedhive.ndjson import atomic_write_text, load_ndjson, save_ndjson


def org_track_records_dir(track_records_root: Path, org_id: int) -> Path:
    return Path(track_records_root) / str(org_id) / "track_records"


def paths_for_org(track_records_root: Path, org_id: int) -> Dict[str, Path]:
    d = org_track_records_dir(track_records_root, org_id)
    return {
        "dir": d,
        "curated": d / "curated.ndjson",
        "candidates": d / "candidates_pending.ndjson",
        "rejected": d / "rejected.ndjson",
        "alias_map": d / "class_alias_map.json",
        "parse_cache": d / "announcement_parse_cache.json",
        "history": d / "history",
        "tasks": d / "tasks",
    }


def load_json(path, default):
    if not Path(path).exists():
        return default
    with open(path) as f:
        return json.load(f)


def save_json(path, data):
    atomic_write_text(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def load_curated(p):
    return load_ndjson(p["curated"], {"date": None, "records": []}, "records")


def save_curated(p, doc):
    save_ndjson(p["curated"], doc, "records")


def load_candidates(p):
    return load_ndjson(p["candidates"], {"generated_at": None, "org_id": None, "candidates": []}, "candidates")


def save_candidates(p, doc):
    save_ndjson(p["candidates"], doc, "candidates")


def load_rejected(p):
    return load_ndjson(p["rejected"], {"rejected": []}, "rejected")


def save_rejected(p, doc):
    save_ndjson(p["rejected"], doc, "rejected")


def load_parse_cache(p):
    return load_json(p["parse_cache"], {"engine": None, "cache": {}})


def save_parse_cache(p, doc):
    save_json(p["parse_cache"], doc)


# -- per-org write lock ------------------------------------------------------
#
# A scan (run_sync_and_diff) reads curated/candidates/rejected, works for a
# while, then writes them back; a UI edit doing the same at the same time
# lost one side's changes. Every function that writes these files takes the
# org's lock: a thread lock (one process, several request threads) plus an
# flock on <dir>/.lock (several processes, e.g. the UI and a CLI scan). It
# is re-entrant per thread, so a locked function may call another.

_locks_guard = threading.Lock()
_thread_locks: Dict[str, threading.RLock] = {}
_held = threading.local()


@contextlib.contextmanager
def org_lock(paths: Dict[str, Path]) -> Iterator[None]:
    directory = Path(paths["dir"])
    key = str(directory.resolve())
    with _locks_guard:
        rlock = _thread_locks.setdefault(key, threading.RLock())
    with rlock:
        depth = getattr(_held, "depth", {})
        _held.depth = depth
        if depth.get(key, 0):
            depth[key] += 1
            try:
                yield
            finally:
                depth[key] -= 1
            return
        directory.mkdir(parents=True, exist_ok=True)
        with open(directory / ".lock", "a+") as handle:
            if fcntl is not None:
                fcntl.flock(handle, fcntl.LOCK_EX)
            depth[key] = 1
            try:
                yield
            finally:
                depth[key] = 0
                if fcntl is not None:
                    fcntl.flock(handle, fcntl.LOCK_UN)
