"""Batch 182: SQLite (WAL) session store + harness integration (offline, deterministic)."""
import collections
import json
import os
import sqlite3
import stat
import threading
import types
from unittest import mock

import pytest

import gama_session_store as ss


@pytest.fixture
def sq(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_HIST_MAX", "GAMA_DATA_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    return tmp_path


def U(i, role="user"):
    return {"role": role, "content": "m%d" % i}


# ---- mode detection / paths -------------------------------------------------
@pytest.mark.parametrize("val", ["sqlite", "SQLite3", "wal", "db"])
def test_mode_sqlite(monkeypatch, val):
    monkeypatch.setenv("GAMA_SESSION_STORE", val)
    assert ss.sqlite_enabled() and ss.store_enabled()
    assert not ss.dir_enabled()


def test_mode_dir_and_off(monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    assert ss.dir_enabled() and ss.store_enabled() and not ss.sqlite_enabled()
    monkeypatch.delenv("GAMA_SESSION_STORE")
    assert not ss.store_enabled() and not ss.sqlite_enabled()


def test_sqlite_path_precedence(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_SESSION_DB", raising=False)
    monkeypatch.delenv("GAMA_SESSION_STORE_DIR", raising=False)
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path / "data"))
    assert ss.sqlite_path() == str(tmp_path / "data" / "sessions.db")
    monkeypatch.setenv("GAMA_SESSION_STORE_DIR", str(tmp_path / "sd"))
    assert ss.sqlite_path() == str(tmp_path / "sd" / "sessions.db")
    assert ss.sqlite_path(str(tmp_path / "b")) == str(tmp_path / "b" / "sessions.db")
    assert ss.sqlite_path(str(tmp_path / "x.db")) == str(tmp_path / "x.db")
    monkeypatch.setenv("GAMA_SESSION_DB", str(tmp_path / "env.db"))
    assert ss.sqlite_path(str(tmp_path / "b")) == str(tmp_path / "env.db")


def test_sqlite_path_default_uses_repo_workdir(monkeypatch):
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_DATA_DIR"):
        monkeypatch.delenv(k, raising=False)
    assert ss.sqlite_path() == os.path.join(ss._repo_workdir(), "sessions.db")


# ---- basic CRUD -------------------------------------------------------------
def test_save_load_overwrite(sq):
    p = ss.save_session("a", [U(1), U(2)])
    assert p == str(sq / "sessions.db") and os.path.isfile(p)
    assert ss.load_session("a") == [U(1), U(2)]
    ss.save_session("a", [U(3)])
    assert ss.load_session("a") == [U(3)]
    assert ss.load_session("missing") is None


def test_unicode_roundtrip(sq):
    m = [{"role": "user", "content": "čšž ćđ 日本"}]
    ss.save_session("u", m)
    assert ss.load_session("u") == m


def test_invalid_inputs(sq):
    with pytest.raises(ValueError):
        ss.save_session("", [])
    with pytest.raises(ValueError):
        ss.save_session("a", "notalist")
    assert ss.load_session("") is None


def test_hist_cap(sq, monkeypatch):
    ss.save_session("a", [U(i) for i in range(10)], hist_max=3)
    assert ss.load_session("a") == [U(7), U(8), U(9)]
    monkeypatch.setenv("GAMA_SESSION_HIST_MAX", "4")
    ss.save_session("b", [U(i) for i in range(10)])
    assert ss.load_session("b") == [U(i) for i in range(6, 10)]


def test_delete(sq):
    ss.save_session("a", [U(1)])
    assert ss.delete_session("a") is True
    assert ss.load_session("a") is None
    assert ss.delete_session("a") is False
    assert ss.delete_session("") is False


def test_delete_without_db(sq):
    assert ss.delete_session("a") is False
    assert not (sq / "sessions.db").exists()


def test_load_all_list_sids_count(sq):
    assert ss.load_all() == {}
    assert ss.list_sids() == []
    ss.save_session("b", [U(1)])
    ss.save_session("a", [U(2)])
    assert ss.load_all() == {"a": [U(2)], "b": [U(1)]}
    assert ss.list_sids() == ["a", "b"]
    assert ss.session_count() == 2


def test_save_many(sq):
    ss.save_session("old", [U(0)])
    res = ss.save_many({"a": [U(1)], "b": [U(2)], "bad": "x"}, deleted=["old", "nope"])
    assert res["saved"] == 2 and res["deleted"] == 1 and res["failed"] == 1
    assert res["errors"][0]["sid"] == "bad"
    assert ss.list_sids() == ["a", "b"]


def test_save_many_empty(sq):
    res = ss.save_many({})
    assert res["saved"] == 0 and res["failed"] == 0


def test_migrate_legacy_kept(sq, tmp_path):
    leg = tmp_path / "legacy_sessions.json"
    leg.write_text(json.dumps({"x": [U(1)], "y": {"messages": [U(2)]}, "z": 5}))
    res = ss.migrate_from_monolith(str(leg))
    assert res["saved"] == 2 and res["skipped"] == 1
    assert ss.load_session("x") == [U(1)] and ss.load_session("y") == [U(2)]
    assert leg.exists()


def test_migrate_bad_legacy(sq, tmp_path):
    assert ss.migrate_from_monolith(str(tmp_path / "nope.json"))["errors"]
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert ss.migrate_from_monolith(str(bad))["failed"] == 1
    lst = tmp_path / "l.json"
    lst.write_text("[]")
    assert ss.migrate_from_monolith(str(lst))["failed"] == 1


# ---- append -----------------------------------------------------------------
def test_append_sequential_and_cap(sq, monkeypatch):
    assert ss.append_message("a", U(1)) == 1
    assert ss.append_message("a", U(2)) == 2
    assert ss.append_messages("a", [U(3), U(4)]) == 4
    assert ss.load_session("a") == [U(i) for i in range(1, 5)]
    monkeypatch.setenv("GAMA_SESSION_HIST_MAX", "3")
    assert ss.append_message("a", U(5)) == 3
    assert ss.load_session("a") == [U(3), U(4), U(5)]


def test_append_validation(sq):
    with pytest.raises(ValueError):
        ss.append_message("a", "str")
    with pytest.raises(ValueError):
        ss.append_messages("a", [1])
    with pytest.raises(ValueError):
        ss.append_messages("a", "x")
    with pytest.raises(ValueError):
        ss.append_message("", U(1))


def test_append_atomic_threads(sq):
    n_threads, per = 6, 8

    def work(t):
        for i in range(per):
            ss.append_message("s", {"role": "user", "content": "t%d-%d" % (t, i)})

    ths = [threading.Thread(target=work, args=(t,)) for t in range(n_threads)]
    [t.start() for t in ths]
    [t.join() for t in ths]
    msgs = ss.load_session("s")
    assert len(msgs) == n_threads * per
    for t in range(n_threads):  # per-thread order preserved
        mine = [m["content"] for m in msgs if m["content"].startswith("t%d-" % t)]
        assert mine == ["t%d-%d" % (t, i) for i in range(per)]


def test_append_parity_dir_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("GAMA_SESSION_STORE_DIR", raising=False)
    monkeypatch.delenv("GAMA_SESSION_DB", raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    assert ss.append_message("a", U(1)) == 1
    assert ss.append_messages("a", [U(2), U(3)]) == 3
    assert ss.load_session("a") == [U(1), U(2), U(3)]
    assert not (tmp_path / "sessions.db").exists()
    assert (tmp_path / "sessions").is_dir()


# ---- permissions / WAL / stats ----------------------------------------------
def test_permissions(sq, tmp_path):
    d = tmp_path / "priv"
    ss.save_session("a", [U(1)], base=str(d))
    assert stat.S_IMODE(os.stat(d).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(d / "sessions.db").st_mode) == 0o600
    for suf in ("-wal", "-shm"):
        p = str(d / "sessions.db") + suf
        if os.path.exists(p):
            assert stat.S_IMODE(os.stat(p).st_mode) == 0o600


def test_wal_mode_and_stats(sq):
    ss.save_session("a", [U(1)])
    ss.save_session("b", [U(2)])
    raw = sqlite3.connect(str(sq / "sessions.db"))
    try:
        assert raw.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    finally:
        raw.close()
    st = ss.db_stats()
    assert st["ok"] and st["mode"] == "sqlite" and st["sessions"] == 2
    assert st["journal_mode"] == "wal" and st["bytes"] > 0
    assert st["path"] == str(sq / "sessions.db")


def test_db_stats_non_sqlite(monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    st = ss.db_stats()
    assert st["ok"] is False and st["mode"] == "dir" and st["sessions"] == 0
    monkeypatch.delenv("GAMA_SESSION_STORE")
    assert ss.db_stats()["mode"] == "file"


# ---- symlink / corruption ---------------------------------------------------
def test_symlink_db_rejected(sq, tmp_path):
    real = tmp_path / "real.db"
    real.write_bytes(b"")
    (tmp_path / "sessions.db").symlink_to(real)
    with pytest.raises(ValueError):
        ss.sqlite_path()
    with pytest.raises(ValueError):
        ss.save_session("a", [U(1)])
    assert ss.load_session("a") is None
    assert ss.load_all() == {}
    assert ss.delete_session("a") is False
    assert real.read_bytes() == b""


def test_symlink_parent_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.delenv("GAMA_SESSION_DB", raising=False)
    real = tmp_path / "realdir"
    real.mkdir()
    link = tmp_path / "linkdir"
    link.symlink_to(real)
    with pytest.raises(ValueError):
        ss.sqlite_path(str(link / "x.db"))


def test_corrupt_db_quarantine_and_recovery(sq):
    db = sq / "sessions.db"
    db.write_bytes(b"this is definitely not a sqlite database" * 50)
    ss.save_session("a", [U(1)])
    assert ss.load_session("a") == [U(1)]
    assert [p for p in os.listdir(sq) if ".corrupt." in p]


def test_corrupt_db_load_never_raises_then_recovers(sq):
    (sq / "sessions.db").write_bytes(b"garbage" * 200)
    ss.load_session("a")  # must not raise
    ss.save_session("a", [U(9)])
    assert ss.load_session("a") == [U(9)]


def test_bad_row_json_skipped(sq):
    ss.save_session("good", [U(1)])
    conn = sqlite3.connect(str(sq / "sessions.db"))
    conn.execute("INSERT INTO sessions (sid, messages, ts, v) VALUES ('bad', 'not json', 0, 1)")
    conn.execute("INSERT INTO sessions (sid, messages, ts, v) VALUES ('obj', '{}', 0, 1)")
    conn.execute("INSERT INTO sessions (sid, messages, ts, v) VALUES ('v9', '[]', 0, 9)")
    conn.commit()
    conn.close()
    assert ss.load_all() == {"good": [U(1)]}
    assert ss.load_session("bad") is None and ss.load_session("v9") is None
    assert ss.session_count() == 1


# ---- persistence / isolation ------------------------------------------------
def test_persistence_across_connections(sq):
    ss.save_session("a", [U(1)])
    c1 = ss._sqlite_conn()
    c1.close()
    c2 = ss._sqlite_conn()
    try:
        row = c2.execute("SELECT messages FROM sessions WHERE sid='a'").fetchone()
    finally:
        c2.close()
    assert json.loads(row[0]) == [U(1)]


def test_sid_isolation(sq):
    ss.save_session("a", [U(1)])
    ss.save_session("a/../b", [U(2)])
    ss.save_session("A", [U(3)])
    assert ss.load_session("a") == [U(1)]
    assert ss.load_session("a/../b") == [U(2)]
    assert ss.load_session("A") == [U(3)]
    ss.delete_session("a")
    assert ss.load_session("A") == [U(3)]


def test_no_legacy_json_or_dir_in_sqlite_mode(sq):
    ss.save_session("a", [U(1)])
    ss.append_message("a", U(2))
    ss.save_many({"b": [U(3)]})
    names = os.listdir(sq)
    assert "_sessions.json" not in names
    assert "sessions" not in names
    assert "sessions.db" in names


# ---- harness integration ----------------------------------------------------
def _fake(tmp_path, **extra):
    import time as _t
    h = types.SimpleNamespace()
    h.HIST_MAX = 100
    h.SESSIONS = {}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESSION_FILE = str(tmp_path / "_sessions.json")
    h.SESS_META = {}
    h._SESS_DELETED = set()
    h._SESS_DIR_LAST_SIG = {}
    h._SESS_LAST_SIG = None
    h._SESS_IO_LOCK = threading.Lock()
    h._prune_state = lambda: None
    h._sess_prune = lambda: 0
    h._sess_store_mod = lambda: ss
    h._shares_load = lambda: None
    h._sess_meta_save = lambda: None
    h._sess_meta_touch = lambda k, ts=0, n=0: h.SESS_META.__setitem__(k, {"ts": ts, "n": n})
    h.deque = collections.deque
    h.json = json
    h.log = lambda *a, **k: None
    h.os = os
    h.time = _t
    h.threading = threading
    for k, v in extra.items():
        setattr(h, k, v)
    return h


def test_harness_persist_then_load_sqlite(sq):
    from gama_core.sessions.sess_load import sess_load
    from gama_core.sessions.sess_persist_locked import sess_persist_locked
    h = _fake(sq)
    h.SESSIONS["s1"] = collections.deque([U(1), U(2, "assistant")], maxlen=100)
    sess_persist_locked(h)
    assert ss.load_session("s1") == [U(1), U(2, "assistant")]
    assert not os.path.exists(h.SESSION_FILE)
    h2 = _fake(sq)
    sess_load(h2)
    assert list(h2.SESSIONS["s1"]) == [U(1), U(2, "assistant")]
    assert h2.SESSIONS["s1"].maxlen == 100


def test_harness_persist_deleted_sid(sq):
    from gama_core.sessions.sess_persist_locked import sess_persist_locked
    ss.save_session("gone", [U(1)])
    h = _fake(sq)
    h._SESS_DELETED.add("gone")
    sess_persist_locked(h)
    assert ss.load_session("gone") is None
    assert "gone" not in h._SESS_DELETED


def test_harness_load_migrates_legacy(sq):
    from gama_core.sessions.sess_load import sess_load
    h = _fake(sq)
    with open(h.SESSION_FILE, "w") as f:
        json.dump({"old": [U(1)]}, f)
    sess_load(h)
    assert list(h.SESSIONS["old"]) == [U(1)]
    assert ss.load_session("old") == [U(1)]
    assert os.path.exists(h.SESSION_FILE)


def test_harness_load_skips_deleted_and_non_role(sq):
    from gama_core.sessions.sess_load import sess_load
    ss.save_session("keep", [U(1), {"x": 1}])
    ss.save_session("del", [U(1)])
    h = _fake(sq)
    h._SESS_DELETED.add("del")
    sess_load(h)
    assert list(h.SESSIONS) == ["keep"]
    assert list(h.SESSIONS["keep"]) == [U(1)]


def test_harness_session_delete_sqlite(sq):
    from gama_core.sessions.session_delete import session_delete

    class H(object):
        def __getattr__(self, n):
            m = mock.MagicMock()
            object.__setattr__(self, n, m)
            return m
    h = H()
    h.DATA_DIR = str(sq)
    h.SESSIONS = {"d": collections.deque([U(1)])}
    h.SESSIONS_LOCK = threading.RLock()
    h._SESS_PERSIST_LOCK = threading.RLock()
    h._SESS_DELETED = set()
    h._SESS_DIR_LAST_SIG = {}
    h._sess_store_mod = lambda: ss
    h._stop_file = lambda s: str(sq / ("stop_" + s))
    h.SESS_META = {}
    h.SESS_OWNERS = {}
    h._SHARES = {}
    h._PENDING_EDITS = {}
    h._PUBMEM = {}
    h._AGENTS = {}
    h._SESS_LAST_WRITE = {}
    h._SESS_MODEL = {}
    h.time = __import__("time")
    ss.save_session("d", [U(1)])
    session_delete(h, "d")
    assert ss.load_session("d") is None
    assert "d" not in h.SESSIONS


# ---- GAMA_STATE_DIR ---------------------------------------------------------
def _init(monkeypatch, tmp_path, data=None, state=None):
    from gama_core.runtime.startup_wiring import init_data_dir
    for k, v in (("GAMA_DATA_DIR", data), ("GAMA_STATE_DIR", state)):
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, str(v))
    h = types.SimpleNamespace(WORKDIR=str(tmp_path / "work"))
    init_data_dir(h)
    return h


def test_state_dir_fallback(monkeypatch, tmp_path):
    h = _init(monkeypatch, tmp_path, state=tmp_path / "st")
    assert h.DATA_DIR == str(tmp_path / "st") and os.path.isdir(h.DATA_DIR)
    assert h._state_dir_env == str(tmp_path / "st") and h._gdd_env == ""


def test_data_dir_wins_over_state_dir(monkeypatch, tmp_path):
    h = _init(monkeypatch, tmp_path, data=tmp_path / "dd", state=tmp_path / "st")
    assert h.DATA_DIR == str(tmp_path / "dd")
    assert not (tmp_path / "st").exists()


def test_workdir_default(monkeypatch, tmp_path):
    h = _init(monkeypatch, tmp_path)
    assert h.DATA_DIR == str(tmp_path / "work")


def test_state_dir_used_for_sqlite_path_when_no_data_dir(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_DATA_DIR", raising=False)
    monkeypatch.delenv("GAMA_SESSION_DB", raising=False)
    monkeypatch.delenv("GAMA_SESSION_STORE_DIR", raising=False)
    state = tmp_path / "state"
    monkeypatch.setenv("GAMA_STATE_DIR", str(state))
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    assert ss.sqlite_path() == str(state / "sessions.db")


def test_persist_failed_result_does_not_advance_markers(tmp_path, monkeypatch):
    import gama_core.sessions.sess_persist_locked as spl

    class Store:
        def __init__(self):
            self.calls = []
            self.fail = True

        def dir_enabled(self):
            return True

        def store_enabled(self):
            return True

        def save_many(self, sessions, deleted=None, base=None):
            self.calls.append((dict(sessions), list(deleted or [])))
            if self.fail:
                return {"saved": 0, "deleted": 0, "failed": 2,
                        "errors": [{"sid": "s1", "error": "busy"},
                                   {"sid": "gone", "error": "busy"}]}
            return {"saved": len(sessions), "deleted": len(deleted or []), "failed": 0, "errors": []}

    class FakeTime:
        def time(self):
            return 1000.0

        def strftime(self, *a):
            return "ts"

    st = Store()
    h = types.SimpleNamespace(
        SESSIONS={"s1": [{"role": "user", "content": "x"}]},
        SESSION_FILE=str(tmp_path / "_sessions.json"),
        SESSIONS_LOCK=threading.RLock(),
        SESS_META={},
        _SESS_DELETED={"gone"},
        _SESS_DIR_LAST_SIG={},
        _SESS_LAST_SIG=None,
        _SESS_IO_LOCK=threading.RLock(),
        _sess_meta_save=lambda: None,
        _sess_meta_touch=lambda *a, **k: None,
        _sess_prune=lambda: None,
        _sess_store_mod=lambda: st,
        json=json, log=lambda *a, **k: None, os=os,
        threading=threading, time=FakeTime(),
    )
    spl.sess_persist_locked(h)
    assert h._SESS_LAST_SIG is None
    assert "s1" not in h._SESS_DIR_LAST_SIG
    assert "gone" in h._SESS_DELETED
    st.fail = False
    spl.sess_persist_locked(h)
    assert h._SESS_LAST_SIG is not None
    assert "s1" in h._SESS_DIR_LAST_SIG
    assert "gone" not in h._SESS_DELETED
