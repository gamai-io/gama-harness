"""Batch 194 offline tests: compact archive GC + prune integration."""
import hashlib
import json
import os
import sqlite3
import threading
import time
import types
from collections import OrderedDict
from pathlib import Path

import pytest

from gama_core.runtime import compact_archive_gc as gc
from gama_core.sessions import sess_prune as sp


@pytest.fixture
def sq(tmp_path, monkeypatch):
    import gama_session_store as ss
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_HIST_MAX",
              "GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS",
              "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ss, "_FTS_AVAIL", None)
    return tmp_path


def _touch(p, size=10, mtime=1000.0):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"x" * size)
    os.utime(p, (mtime, mtime))
    return p


def test_gc_missing_and_traversal_root():
    assert gc.gc_compact_archives("/tmp/definitely-missing-gc-root-xyz")["removed"] == 0
    assert gc.gc_compact_archives("")["ok"] is True
    assert gc.gc_compact_archives(None)["ok"] is True


def test_gc_ttl_min_age_and_protect(tmp_path):
    root = tmp_path / "_compact_archive"
    old = _touch(root / ("a" * 24 + ".jsonl"), 10, 100.0)
    fresh = _touch(root / ("b" * 24 + ".jsonl"), 10, 995.0)
    prot = _touch(root / ("c" * 24 + ".jsonl"), 10, 50.0)
    r = gc.gc_compact_archives(str(root), ttl_s=100, max_files=0, max_bytes=0, now=1000.0,
                               min_age_s=0, protect_hashes={"c" * 24})
    assert old.exists() is False and fresh.exists() and prot.exists()
    assert r["removed"] == 1 and r["freed_bytes"] == 10 and r["kept"] == 2
    # min_age protects very fresh files even when TTL would expire them
    r2 = gc.gc_compact_archives(str(root), ttl_s=1, max_files=0, max_bytes=0, now=996.0,
                                min_age_s=60, protect_hashes={"c" * 24})
    assert fresh.exists() and r2["removed"] == 0


def test_gc_count_and_bytes_keep_newest(tmp_path):
    root = tmp_path / "_compact_archive"
    paths = []
    for i in range(5):
        paths.append(_touch(root / ("%024d.jsonl" % i), 100, 1000.0 + i))
    r = gc.gc_compact_archives(str(root), ttl_s=0, max_files=2, max_bytes=0, now=2000.0, min_age_s=0)
    assert r["removed"] == 3 and paths[3].exists() and paths[4].exists()
    assert not paths[0].exists() and not paths[2].exists()
    # bytes cap keeps the newest even if it alone exceeds the cap
    root2 = tmp_path / "_compact_archive2"
    p0 = _touch(root2 / ("%024d.jsonl" % 1), 120, 10.0)
    p1 = _touch(root2 / ("%024d.jsonl" % 2), 120, 20.0)
    p2 = _touch(root2 / ("%024d.jsonl" % 3), 200, 30.0)
    r2 = gc.gc_compact_archives(str(root2), ttl_s=0, max_files=0, max_bytes=50, now=1000.0, min_age_s=0)
    assert p2.exists() and not p0.exists() and not p1.exists()
    assert r2["removed"] == 2


def test_gc_skips_symlink_subdir_and_non_jsonl(tmp_path):
    root = tmp_path / "_compact_archive"; root.mkdir()
    outside = _touch(tmp_path / "outside.jsonl", 10, 1.0)
    link = root / "link.jsonl"
    try:
        os.symlink(outside, link)
    except OSError:
        pytest.skip("symlink unsupported")
    (root / "sub").mkdir()
    subfile = _touch(root / "sub" / "x.jsonl", 10, 1.0)
    other = _touch(root / "note.txt", 10, 1.0)
    old = _touch(root / ("d" * 24 + ".jsonl"), 10, 1.0)
    r = gc.gc_compact_archives(str(root), ttl_s=1, max_files=0, max_bytes=0, now=1000.0, min_age_s=0)
    assert outside.exists() and link.is_symlink() and subfile.exists() and other.exists()
    assert not old.exists() and r["removed"] == 1


def test_gc_throttle(tmp_path, monkeypatch):
    root = tmp_path / "_compact_archive"
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_MIN_AGE_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_TTL_S", "1")
    p1 = _touch(root / ("a" * 24 + ".jsonl"), 10, 1.0)
    r1 = gc.gc_maybe_throttled(str(root), interval_s=1000)
    assert not p1.exists() and r1.get("removed") == 1
    p2 = _touch(root / ("b" * 24 + ".jsonl"), 10, 1.0)
    r2 = gc.gc_maybe_throttled(str(root), interval_s=1000)
    assert p2.exists() and r2.get("skipped") is True
    r3 = gc.gc_maybe_throttled(str(root), interval_s=0)
    assert not p2.exists() and r3.get("removed") == 1


def test_sess_prune_calls_gc_even_without_drops(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_GC_INTERVAL_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_MIN_AGE_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_TTL_S", "1")
    for k in ("GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS",
              "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    arch = tmp_path / "_compact_archive"
    old = _touch(arch / ("e" * 24 + ".jsonl"), 10, 1.0)
    h = types.SimpleNamespace(
        SESSIONS=OrderedDict(), SESSIONS_LOCK=threading.RLock(), SESS_META={},
        _SESS_DELETED=set(), os=os, DATA_DIR=str(tmp_path), _CK_ARCH=str(arch),
        SESS_DELETED_FILE=str(tmp_path / "_sessions_deleted.json"),
        time=types.SimpleNamespace(time=lambda: 2000.0),
    )
    assert sp._sess_prune(h, 10) == 0
    assert not old.exists()


def test_prune_sessions_cleans_artifacts(sq):
    import gama_session_store as ss
    ss.save_session("art-sid", [{"role": "user", "content": "x"}])
    db = sq / "sessions.db"
    c = sqlite3.connect(str(db))
    try:
        c.execute("UPDATE sessions SET ts=1 WHERE sid='art-sid'")
        c.commit()
    finally:
        c.close()
    h = hashlib.sha256(b"art-sid").hexdigest()[:32]
    rewind = sq / "_rewind" / (h + ".jsonl"); rewind.parent.mkdir()
    rewind.write_text("{}")
    r = ss.prune_sessions(max_sessions=0, ttl_s=1)
    assert r["ok"] and "art-sid" in r["sids"]
    assert not rewind.exists()


def test_gc_rejects_symlink_root(tmp_path):
    real = tmp_path / "_compact_archive"
    old = _touch(real / ("f" * 24 + ".jsonl"), 10, 1.0)
    link = tmp_path / "archive_link"
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("symlink unsupported")
    r = gc.gc_compact_archives(str(link), ttl_s=1, max_files=0, max_bytes=0, now=1000.0, min_age_s=0)
    assert r["removed"] == 0 and old.exists()


def test_sess_prune_gc_protects_live_and_meta_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_GC_INTERVAL_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_MIN_AGE_S", "0")
    monkeypatch.setenv("GAMA_COMPACT_ARCHIVE_TTL_S", "1")
    for k in ("GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS",
              "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    arch = tmp_path / "_compact_archive"
    live = "live-sid"
    h24 = hashlib.sha256(("cx|" + live).encode()).hexdigest()[:24]
    old = _touch(arch / (h24 + ".jsonl"), 10, 1.0)
    orphan = _touch(arch / ("9" * 24 + ".jsonl"), 10, 1.0)
    h = types.SimpleNamespace(
        SESSIONS=OrderedDict([(live, [1])]), SESSIONS_LOCK=threading.RLock(),
        SESS_META={}, _SESS_DELETED=set(), os=os, DATA_DIR=str(tmp_path),
        _CK_ARCH=str(arch), SESS_DELETED_FILE=str(tmp_path / "_sessions_deleted.json"),
        time=types.SimpleNamespace(time=lambda: 2000.0),
    )
    assert sp._sess_prune(h, 10) == 0
    assert old.exists() and not orphan.exists()


def test_prune_sessions_cleanup_uses_base_dir(tmp_path, monkeypatch):
    import gama_session_store as ss
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_TTL_S",
              "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS", "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    data = tmp_path / "data"; data.mkdir()
    monkeypatch.setenv("GAMA_DATA_DIR", str(data))
    base = tmp_path / "alt"; base.mkdir()
    ss.save_session("alt-sid", [{"role": "user", "content": "x"}], base=str(base))
    db = base / "sessions.db"
    c = sqlite3.connect(str(db))
    try:
        c.execute("UPDATE sessions SET ts=1")
        c.commit()
    finally:
        c.close()
    # this looks base for sessions.db (dir if base ends .db)
    sid = "alt-sid"
    h32 = hashlib.sha256(sid.encode()).hexdigest()[:32]
    alt_rewind = base / "_rewind" / (h32 + ".jsonl"); alt_rewind.parent.mkdir()
    alt_rewind.write_text("{}")
    # env data root gets same sid artifact; must not be touched when base is explicit
    env_rewind = data / "_rewind" / (h32 + ".jsonl"); env_rewind.parent.mkdir()
    env_rewind.write_text("{}")
    r = ss.prune_sessions(max_sessions=0, ttl_s=1, base=str(base))
    assert r["ok"] and r["deleted"] == 1 and not alt_rewind.exists()
    assert env_rewind.exists()
