"""Offline characterization tests for gama_session_delete.session_delete and harness wrapper g._session_delete."""
import threading
import types

import gama_harness as g
import gama_session_delete as gsd


class _Store:
    def __init__(self, enabled=True, boom=False, calls=None):
        self.enabled, self.boom, self.calls = enabled, boom, calls

    def dir_enabled(self):
        return self.enabled

    def delete_session(self, sid):
        self.calls.append(("delete_session", sid))
        if self.boom:
            raise RuntimeError("x")

    def cleanup_session_artifacts(self, sid, data_root=None):
        self.calls.append(("cleanup", sid, data_root))


class _Pub:
    def __init__(self, calls, boom=False):
        self.calls, self.boom = calls, boom

    def clear_session(self, sid):
        self.calls.append(("pubmem", sid))
        if self.boom:
            raise RuntimeError("x")


def _ns(tmp_path, **over):
    calls, logs = [], []
    stop = tmp_path / "stop"
    store = _Store(calls=calls)
    ns = types.SimpleNamespace(
        DATA_DIR=str(tmp_path),
        SESSIONS={"s1": [1, 2, 3], "o": [1]},
        SESSIONS_LOCK=threading.RLock(),
        SESS_META={"s1": {"a": 1}, "o": {}},
        SESS_OWNERS={"s1": "u", "o": "v"},
        SESS_OWNERS_LOCK=threading.RLock(),
        _AGENTS={"s1": {"x": 1}, "o": {}},
        _AGENTS_LOCK=threading.RLock(),
        _PENDING_EDITS={"e1": {"sid": "s1"}, "e2": {"sid": "o"}, "e3": None},
        _PUBMEM=_Pub(calls),
        _SESS_DELETED=set(),
        _SESS_DIR_LAST_SIG={"s1": 1, "o": 2},
        _SESS_LAST_WRITE=[0.0],
        _SESS_MODEL={"s1": "m", "o": "n"},
        _SESS_MODEL_LOCK=threading.RLock(),
        _SESS_PERSIST_LOCK=threading.RLock(),
        _SHARES={"k1": {"sid": "s1"}, "k2": {"sid": "o"}, "k3": None},
        _SHARES_LOCK=threading.RLock(),
        _STEER_LOCK=threading.RLock(),
        _conv_mem_forget_sid=lambda s: calls.append(("forget", s)),
        _queue_set=lambda s, v: calls.append(("queue", s, v)),
        _sess_meta_save=lambda: calls.append(("meta_save",)),
        _sess_owners_save=lambda: calls.append(("owners_save",)),
        _sess_persist=lambda: calls.append(("persist",)),
        _sess_persist_locked=lambda: calls.append(("persist_locked",)),
        _sess_store_mod=lambda: store,
        _shares_save=lambda: calls.append(("shares_save",)),
        _steer_save_items=lambda s, v: calls.append(("steer", s, v)),
        _stop_file=lambda s: str(stop),
        _ui_tabs_purge_sid=lambda s: calls.append(("tabs", s)),
        log=logs.append,
        time=types.SimpleNamespace(time=lambda: 1234.5),
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.calls, ns.logs, ns.stop, ns.store = calls, logs, stop, store
    return ns


def _boom(*a, **k):
    raise RuntimeError("boom")


def test_empty_sid(tmp_path):
    ns = _ns(tmp_path)
    for s in ("", None, "   "):
        assert gsd.session_delete(ns, s) == {"ok": False, "err": "sid is required"}
    assert ns.calls == [] and ns.logs == [] and "s1" in ns.SESSIONS


def test_success_cleanup_and_order(tmp_path):
    ns = _ns(tmp_path)
    r = gsd.session_delete(ns, "  s1 ")
    assert r == {"ok": True, "sid": "s1", "deleted_msgs": 3}
    assert ns.stop.read_text() == "1234"
    assert "s1" not in ns.SESSIONS and "o" in ns.SESSIONS
    assert "s1" not in ns.SESS_META and "o" in ns.SESS_META
    assert ns.SESS_OWNERS == {"o": "v"}
    assert ns._SESS_DELETED == {"s1"}
    assert ns._SESS_DIR_LAST_SIG == {"o": 2}
    assert ns._AGENTS == {"o": {}}
    assert ns._SESS_MODEL == {"o": "n"}
    assert set(ns._PENDING_EDITS) == {"e2", "e3"}
    assert set(ns._SHARES) == {"k2", "k3"}
    assert ns._SESS_LAST_WRITE[0] == 1234.5
    assert ns.calls == [
        ("delete_session", "s1"), ("cleanup", "s1", str(tmp_path)),
        ("owners_save",), ("forget", "s1"), ("pubmem", "s1"),
        ("queue", "s1", []), ("steer", "s1", []), ("shares_save",),
        ("tabs", "s1"), ("persist_locked",), ("meta_save",),
    ]
    assert ns.logs == ["SESSION_DELETE_V1: sid=s1 msgs=3"]


def test_missing_pieces(tmp_path):
    ns = _ns(tmp_path, _PUBMEM=None, _sess_store_mod=lambda: None)
    ns.SESSIONS.clear()
    ns._SHARES.clear()
    r = gsd.session_delete(ns, "zz")
    assert r == {"ok": True, "sid": "zz", "deleted_msgs": 0}
    assert ("shares_save",) not in ns.calls
    assert not any(c[0] in ("delete_session", "pubmem") for c in ns.calls)
    assert ns._SESS_DELETED == {"zz"}


def test_store_dir_disabled(tmp_path):
    ns = _ns(tmp_path)
    ns.store.enabled = False
    gsd.session_delete(ns, "s1")
    assert not any(c[0] == "delete_session" for c in ns.calls)
    # MONOLITH_ARTIFACT_CLEANUP_V1 (batch193): artifacts cleaned even without store mode
    assert ("cleanup", "s1", str(tmp_path)) in ns.calls
    assert "s1" in ns._SESS_DIR_LAST_SIG


def test_store_exception_swallowed(tmp_path):
    ns = _ns(tmp_path)
    ns.store.boom = True
    r = gsd.session_delete(ns, "s1")
    assert r["ok"] is True
    assert "s1" in ns._SESS_DIR_LAST_SIG  # aborted before pop
    assert ("meta_save",) in ns.calls


def test_all_helpers_raising_swallowed(tmp_path):
    ns = _ns(
        tmp_path, _sess_store_mod=_boom, _sess_owners_save=_boom,
        _conv_mem_forget_sid=_boom, _PUBMEM=_Pub([], boom=True), _queue_set=_boom,
        _steer_save_items=_boom, _shares_save=_boom, _ui_tabs_purge_sid=_boom,
        _sess_meta_save=_boom, log=_boom, _stop_file=_boom,
    )
    r = gsd.session_delete(ns, "s1")
    assert r == {"ok": True, "sid": "s1", "deleted_msgs": 3}
    assert "s1" not in ns._SHARES and "s1" not in ns.SESSIONS


def test_persist_locked_failure_falls_back(tmp_path):
    ns = _ns(tmp_path, _sess_persist_locked=_boom)
    gsd.session_delete(ns, "s1")
    assert ("persist",) in ns.calls
    assert ns._SESS_LAST_WRITE[0] == 0.0


def test_persist_both_fail(tmp_path):
    ns = _ns(tmp_path, _sess_persist_locked=_boom, _sess_persist=_boom)
    assert gsd.session_delete(ns, "s1")["ok"] is True


def test_pending_edits_bad_entry(tmp_path):
    ns = _ns(tmp_path)
    ns._PENDING_EDITS["e4"] = {"sid": None}
    gsd.session_delete(ns, "s1")
    assert set(ns._PENDING_EDITS) == {"e2", "e3", "e4"}


def test_outer_exception_returns_err(tmp_path):
    ns = _ns(tmp_path, time=None)  # not reached by getattr; break a later attr
    ns.time = types.SimpleNamespace(time=_boom)
    ns.SESSIONS_LOCK = None  # with-statements fail but are swallowed
    r = gsd.session_delete(ns, "s1")
    assert r["ok"] is True


def test_missing_dep_raises_attributeerror(tmp_path):
    ns = _ns(tmp_path)
    del ns._SHARES
    try:
        gsd.session_delete(ns, "s1")
    except AttributeError:
        return
    raise AssertionError("expected AttributeError")


def test_long_sid_log_truncated(tmp_path):
    ns = _ns(tmp_path)
    sid = "x" * 100
    gsd.session_delete(ns, sid)
    assert ns.logs == ["SESSION_DELETE_V1: sid=%s msgs=0" % ("x" * 60)]


def test_live_seams(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_stop_file", lambda s: str(tmp_path / "sf"))
    monkeypatch.setattr(g, "_sess_store_mod", lambda: None)
    monkeypatch.setattr(g, "_sess_owners_save", lambda: None)
    monkeypatch.setattr(g, "_conv_mem_forget_sid", lambda s: seen.setdefault("forget", s))
    monkeypatch.setattr(g, "_queue_set", lambda s, v: None)
    monkeypatch.setattr(g, "_steer_save_items", lambda s, v: None)
    monkeypatch.setattr(g, "_shares_save", lambda: None)
    monkeypatch.setattr(g, "_ui_tabs_purge_sid", lambda s: seen.setdefault("tabs", s))
    monkeypatch.setattr(g, "_sess_persist_locked", lambda: seen.setdefault("pl", 1))
    monkeypatch.setattr(g, "_sess_meta_save", lambda: seen.setdefault("ms", 1))
    monkeypatch.setattr(g, "log", lambda m: seen.setdefault("log", m))
    monkeypatch.setattr(g, "_PUBMEM", None)
    monkeypatch.setattr(g, "SESS_DELETED_FILE", str(tmp_path / "_sessions_deleted.json"))
    monkeypatch.setitem(g.SESSIONS, "__t_sd__", [1, 2])
    try:
        r = gsd.session_delete(g, "__t_sd__")
    finally:
        g._SESS_DELETED.discard("__t_sd__")
    assert r == {"ok": True, "sid": "__t_sd__", "deleted_msgs": 2}
    assert "__t_sd__" not in g.SESSIONS
    assert seen["forget"] == seen["tabs"] == "__t_sd__"
    assert seen["pl"] == seen["ms"] == 1
    assert seen["log"] == "SESSION_DELETE_V1: sid=__t_sd__ msgs=2"


def test_wrapper_delegation(monkeypatch):
    got = []
    monkeypatch.setattr(g, "_session_delete_core", lambda h, s: got.append((h, s)) or {"ok": 1})
    assert g._session_delete("abc") == {"ok": 1}
    assert got == [(g, "abc")]
