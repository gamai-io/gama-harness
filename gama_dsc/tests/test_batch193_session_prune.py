"""Batch 193 offline tests: session prune policy, artifacts, tombstones, SQLite prune."""
import collections
import hashlib
import json
import math
import os
import sqlite3
import threading
import time
import types
from pathlib import Path

import pytest

import gama_session_store as ss
from gama_core.sessions import sess_prune as sp
from gama_core.sessions import sess_tombstones as st


class _H(types.SimpleNamespace):
    pass


def _fake(tmp_path, sessions=None, meta=None, **kw):
    d = dict(
        SESSIONS=collections.OrderedDict(sessions or []),
        SESSIONS_LOCK=threading.RLock(),
        SESS_META=dict(meta or {}),
        _SESS_DELETED=set(),
        os=os,
        DATA_DIR=str(tmp_path),
        SESS_DELETED_FILE=str(tmp_path / "_sessions_deleted.json"),
        time=types.SimpleNamespace(time=lambda: 1000.0),
    )
    d.update(kw)
    return _H(**d)


def test_prune_orders_by_ts_and_protects_ts0(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS",
              "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    s = collections.OrderedDict([("a", [1]), ("b", [2]), ("c", [3])])
    m = {"a": {"ts": 100}, "b": {"ts": 300}, "c": {"ts": 200}}
    h = _fake(tmp_path, s, m)
    assert sp._sess_prune(h, 2) == 1
    assert list(h.SESSIONS) == ["b", "c"] and h._SESS_DELETED == {"a"}
    # ts=0/missing meta is newest bucket and protected over old positive ts
    s2 = collections.OrderedDict([("old", [1]), ("fresh", [2])])
    m2 = {"old": {"ts": 5}, "fresh": {"ts": 0}}
    h2 = _fake(tmp_path, s2, m2)
    assert sp._sess_prune(h2, 1) == 1
    assert list(h2.SESSIONS) == ["fresh"]
    # non-dict meta tolerated (legacy int) -> insertion fallback
    s3 = collections.OrderedDict([("0", [1]), ("1", [2]), ("2", [3])])
    h3 = _fake(tmp_path, s3, {k: 1 for k in ("0", "1", "2")})
    assert sp._sess_prune(h3, 2) == 1 and list(h3.SESSIONS) == ["1", "2"]


def test_prune_ttl_env_and_active_protection(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_SESSION_TTL", raising=False)
    monkeypatch.delenv("GAMA_SESSION_TTL_DAYS", raising=False)
    monkeypatch.delenv("GAMA_MAX_SESSIONS", raising=False)
    monkeypatch.setenv("GAMA_SESSION_TTL_S", "100")
    s = collections.OrderedDict([("old", [1]), ("edge", [2]), ("new", [3]), ("fresh", [4]),
                                 ("active", [5])])
    m = {"old": {"ts": 800}, "edge": {"ts": 900}, "new": {"ts": 950},
         "fresh": {"ts": 0}, "active": {"ts": 100}}
    h = _fake(tmp_path, s, m, _RUNNING_SIDS={"active"}, _RUNNING_LOCK=threading.Lock())
    assert sp._sess_prune(h, 0) == 1
    assert list(h.SESSIONS) == ["edge", "new", "fresh", "active"]
    assert h._SESS_DELETED == {"old"}
    # cap protection: active never dropped even if old
    h2 = _fake(tmp_path, collections.OrderedDict([("a", [1]), ("b", [2]), ("c", [3])]),
               {"a": {"ts": 1}, "b": {"ts": 300}, "c": {"ts": 200}},
               _RUNNING_SIDS={"a"}, _RUNNING_LOCK=threading.Lock())
    monkeypatch.delenv("GAMA_SESSION_TTL_S")
    assert sp._sess_prune(h2, 2) == 1
    assert "a" in h2.SESSIONS and "b" in h2.SESSIONS and "c" not in h2.SESSIONS


def test_prune_side_effects_artifacts_store_tombstones(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL", "GAMA_SESSION_TTL_DAYS",
              "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    sid = "sid-prune-art"
    h = hashlib.sha256(sid.encode()).hexdigest()[:32]
    rewind = tmp_path / "_rewind" / (h + ".jsonl"); rewind.parent.mkdir()
    rewind.write_text("{}\n")
    upload = tmp_path / "uploads" / sid / "f.txt"; upload.parent.mkdir(parents=True)
    upload.write_text("x")
    calls = []

    class Store:
        def store_enabled(self): return True
        def save_many(self, items, deleted=None): calls.append(("save_many", dict(items), list(deleted or [])))
        def cleanup_session_artifacts(self, s, data_root=None): calls.append(("cleanup", s, data_root))

    # use ttl to drop reliably
    monkeypatch.setenv("GAMA_SESSION_TTL_S", "10")
    hh4 = _fake(tmp_path, collections.OrderedDict([(sid, [1])]), {sid: {"ts": 1}},
                _sess_store_mod=lambda: Store())
    assert sp._sess_prune(hh4, 0) == 1
    assert ("cleanup", sid, str(tmp_path)) in calls
    assert any(c[0] == "save_many" and c[2] == [sid] for c in calls)
    # real cleanup path removes artifacts and tombstone file contains sid
    monkeypatch.delenv("GAMA_SESSION_TTL_S")
    h5 = _fake(tmp_path, collections.OrderedDict([(sid, [1]), ("keep", [2])]),
               {sid: {"ts": 1}, "keep": {"ts": 100}}, SESS_META_FILE=None)
    assert sp._sess_prune(h5, 1) == 1
    assert not rewind.exists() and not upload.parent.exists()
    data = json.loads(Path(h5.SESS_DELETED_FILE).read_text())
    assert sid in (data.get("sids") or {}) and oct(os.stat(h5.SESS_DELETED_FILE).st_mode & 0o777) == "0o600"


@pytest.fixture
def sq(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_HIST_MAX",
              "GAMA_DATA_DIR", "GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL",
              "GAMA_SESSION_TTL_DAYS", "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ss, "_FTS_AVAIL", None)
    return tmp_path


def U(t, role="user"):
    return {"role": role, "content": t}


def _set_ts(path, sid, ts):
    c = sqlite3.connect(str(path))
    try:
        c.execute("UPDATE sessions SET ts=? WHERE sid=?", (ts, sid))
        c.commit()
    finally:
        c.close()


def test_sqlite_prune_by_ttl_cap_active_and_fts(sq):
    for sid, txt in (("old", "ancienttoken"), ("mid", "middletoken"), ("new", "newtoken"),
                     ("fresh", "freshtoken")):
        ss.save_session(sid, [U(txt)])
    db = sq / "sessions.db"
    _set_ts(db, "old", 1.0)
    _set_ts(db, "mid", 100.0)
    _set_ts(db, "new", time.time())
    _set_ts(db, "fresh", 0.0)
    r = ss.prune_sessions(max_sessions=3, ttl_s=0, active_sids={"old"})
    assert r["ok"] and r["deleted"] == 1 and r["sids"] == ["mid"]
    assert "old" in ss.load_all() and "fresh" in ss.load_all() and "new" in ss.load_all()
    assert ss.search_sessions("middletoken") == []
    assert ss.search_sessions("newtoken")
    # TTL expiry + active protection
    _set_ts(db, "old", 1.0)
    r2 = ss.prune_sessions(max_sessions=0, ttl_s=10, active_sids={"old"})
    assert r2["ok"] and r2["sids"] == []
    r3 = ss.prune_sessions(max_sessions=0, ttl_s=10)
    assert r3["ok"] and "old" in r3["sids"] and "fresh" not in r3["sids"]
    assert ss.search_sessions("ancienttoken") == []
    # missing DB is a no-op; non-sqlite mode returns safe error shape
    (sq / "sessions.db").unlink()
    assert ss.prune_sessions(max_sessions=1, ttl_s=1)["deleted"] == 0
    assert not (sq / "sessions.db").exists()


def test_sqlite_prune_marks_fts_dirty_on_delete_failure(sq, monkeypatch):
    ss.save_session("s1", [U("prunabletoken")])
    db = sq / "sessions.db"
    _set_ts(db, "s1", 1.0)
    monkeypatch.setattr(ss, "_fts_delete_conn", lambda conn, sid: False)
    r = ss.prune_sessions(max_sessions=0, ttl_s=1)
    assert r["ok"] and r["deleted"] == 1
    c = sqlite3.connect(str(db))
    try:
        row = c.execute("SELECT value FROM meta WHERE key='fts_version'").fetchone()
    finally:
        c.close()
    assert row is None
    monkeypatch.undo()
    monkeypatch.setattr(ss, "_fts_delete_conn", ss._fts_delete_conn)
    assert ss.search_sessions("prunabletoken") == []


def test_sqlite_prune_non_sqlite_mode(monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    monkeypatch.setenv("GAMA_DATA_DIR", "/tmp/nonexistent-dir-test")
    r = ss.prune_sessions(max_sessions=1)
    assert r["ok"] is False and r["mode"] == "dir" and r["deleted"] == 0


def test_tombstones_save_load_corrupt_symlink_and_paths(tmp_path, monkeypatch):
    h = types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED={"a", "b", ""})
    assert st.save_tombstones(h) is True
    p = Path(st.tombstone_path(h))
    assert oct(os.stat(p).st_mode & 0o777) == "0o600"
    h2 = types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED=set())
    assert st.load_tombstones(h2) == 2 and h2._SESS_DELETED == {"a", "b"}
    # corrupt file ignored
    p.write_text("{bad")
    h3 = types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED=set())
    assert st.load_tombstones(h3) == 0
    # symlink ignored for load and save
    p.write_text(json.dumps(["c"]))
    link = tmp_path / "link.json"
    os.symlink(p, link)
    hs = types.SimpleNamespace(SESS_DELETED_FILE=str(link), _SESS_DELETED={"d"})
    assert st.save_tombstones(hs) is False
    h4 = types.SimpleNamespace(SESS_DELETED_FILE=str(link), _SESS_DELETED=set())
    assert st.load_tombstones(h4) == 0
    # init_paths exposes SESS_DELETED_FILE under DATA_DIR
    from gama_core.runtime import harness_paths
    ns = types.SimpleNamespace(WORKDIR=str(tmp_path), DATA_DIR=str(tmp_path))
    harness_paths.init_paths(ns)
    assert ns.SESS_DELETED_FILE == str(tmp_path / "_sessions_deleted.json")


def test_recreated_session_clears_tombstone_and_load_filters(tmp_path):
    import gama_core.sessions.sess_load as sl
    # recreate clears stale tombstone in memory
    from gama_core.sessions.sess_deque import _sess_deque
    from collections import deque
    h = types.SimpleNamespace(HIST_MAX=4, SESSIONS=collections.OrderedDict(), SESSIONS_LOCK=threading.RLock(),
                               deque=deque, _SESS_DELETED={"keepme", "gone"})
    _sess_deque(h, "keepme")
    assert "keepme" not in h._SESS_DELETED and "gone" in h._SESS_DELETED
    # persisted tombstone is loaded and filters a session from the legacy file
    st.save_tombstones(types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED={"gone"}))
    sf = tmp_path / "_sessions.json"
    sf.write_text(json.dumps({"gone": [U("x")], "alive": [U("y")]}))
    logs = []
    h2 = types.SimpleNamespace(
        HIST_MAX=4, SESSIONS=collections.OrderedDict(), SESSION_FILE=str(sf),
        _SESS_DELETED=set(), DATA_DIR=str(tmp_path), SESS_DELETED_FILE=str(tmp_path / "_sessions_deleted.json"),
        _prune_state=lambda: None, _sess_prune=lambda: 0, _sess_store_mod=lambda: None,
        _shares_load=lambda: None, deque=deque, json=json, log=lambda m, lvl="info": logs.append((m, lvl)),
        os=os, time=types.SimpleNamespace(time=lambda: 1234.0),
    )
    sl.sess_load(h2)
    assert "gone" not in h2.SESSIONS and list(h2.SESSIONS) == ["alive"]


def test_sqlite_prune_ttl_and_cap_do_not_overdelete(sq):
    for i in range(10):
        ss.save_session("s%d" % i, [U("tok%d" % i)])
    db = sq / "sessions.db"
    now = time.time()
    for i in range(5):
        _set_ts(db, "s%d" % i, 1.0)
    for i in range(5, 10):
        _set_ts(db, "s%d" % i, now)
    r = ss.prune_sessions(max_sessions=8, ttl_s=10)
    assert r["ok"] and r["deleted"] == 5 and r["kept"] == 5
    assert sorted(ss.load_all().keys()) == ["s%d" % i for i in range(5, 10)]


def test_tombstones_ignore_live_sessions_and_ttl(tmp_path, monkeypatch):
    h = types.SimpleNamespace(DATA_DIR=str(tmp_path), SESSIONS={"live": []},
                              _SESS_DELETED={"live", "dead"})
    assert st.save_tombstones(h) is True
    h2 = types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED=set())
    assert st.load_tombstones(h2) == 1 and h2._SESS_DELETED == {"dead"}
    # old timestamps expire when TTL is configured
    p = Path(st.tombstone_path(h))
    p.write_text(json.dumps({"version": 1, "sids": {"old": 1.0, "new": time.time()}}))
    monkeypatch.setenv("GAMA_SESSION_TOMBSTONE_TTL_S", "60")
    h3 = types.SimpleNamespace(DATA_DIR=str(tmp_path), _SESS_DELETED=set())
    assert st.load_tombstones(h3) == 1 and h3._SESS_DELETED == {"new"}
