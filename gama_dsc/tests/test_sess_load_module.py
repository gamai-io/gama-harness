"""Offline characterization tests for gama_sess_load.sess_load and harness wrapper g._sess_load."""
import collections
import json
import os
import types

import pytest

import gama_sess_load as m
import gama_harness as g


class _Store:
    def __init__(self, enabled=True, data=None, after_migrate=None, mig=None, load_exc=None):
        self.enabled = enabled
        self.data = data if data is not None else {}
        self.after_migrate = after_migrate
        self.mig = mig or {"saved": 2, "failed": 0}
        self.load_exc = load_exc
        self.calls = []

    def dir_enabled(self):
        return self.enabled

    def load_all(self):
        self.calls.append("load_all")
        if self.load_exc:
            raise self.load_exc
        return self.data

    def migrate_from_monolith(self, path):
        self.calls.append(("migrate", path))
        if self.after_migrate is not None:
            self.data = self.after_migrate
        return self.mig


def _ns(tmp_path, **kw):
    logs, calls = [], []
    store = kw.pop("store", None)
    prune_ret = kw.pop("prune_ret", 0)
    prune_exc = kw.pop("prune_exc", None)

    def _sess_prune():
        calls.append("sess_prune")
        if prune_exc:
            raise prune_exc
        return prune_ret

    ns = types.SimpleNamespace(
        HIST_MAX=kw.pop("hist_max", 3),
        SESSIONS=kw.pop("sessions", collections.OrderedDict()),
        SESSION_FILE=kw.pop("session_file", str(tmp_path / "sessions.json")),
        _SESS_DELETED=kw.pop("deleted", set()),
        _prune_state=lambda: calls.append("prune_state"),
        _sess_prune=_sess_prune,
        _sess_store_mod=kw.pop("store_mod", lambda: store),
        _shares_load=lambda: calls.append("shares_load"),
        deque=collections.deque,
        json=json,
        log=lambda msg, lvl="info": logs.append((msg, lvl)),
        os=os,
        time=types.SimpleNamespace(time=lambda: 1234.9),
    )
    ns.logs, ns.calls, ns.store = logs, calls, store
    assert not kw
    return ns


def _write(ns, obj, raw=None):
    with open(ns.SESSION_FILE, "w", encoding="utf-8") as f:
        f.write(raw if raw is not None else json.dumps(obj))


M = lambda i: {"role": "user", "content": str(i)}


def test_missing_file_no_store(tmp_path):
    ns = _ns(tmp_path)
    assert m.sess_load(ns) is None
    assert dict(ns.SESSIONS) == {}
    assert ns.logs == []
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_valid_file_loads_trims_and_filters(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, {"b": [M(i) for i in range(5)], "a": [M(1), {"x": 1}, "s", None], "e": [], "n": None})
    m.sess_load(ns)
    assert list(ns.SESSIONS) == ["b", "a", "e", "n"]
    assert [x["content"] for x in ns.SESSIONS["b"]] == ["2", "3", "4"]
    assert ns.SESSIONS["b"].maxlen == 3
    assert list(ns.SESSIONS["a"]) == []  # trim to last HIST_MAX first; remaining entries lack role
    assert len(ns.SESSIONS["e"]) == 0 and len(ns.SESSIONS["n"]) == 0  # empties kept in file mode
    assert ns.logs == [("SESSION_PERSIST_V1 ucitao 4 sesija", "info")]
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_file_mode_deleted_removed_and_existing_sessions_kept(tmp_path):
    pre = collections.OrderedDict(old=collections.deque([M(0)], maxlen=3))
    ns = _ns(tmp_path, sessions=pre, deleted={"gone", "nope"})
    _write(ns, {"gone": [M(1)], "keep": [M(2)]})
    m.sess_load(ns)
    assert ns.SESSIONS is pre
    assert list(pre) == ["old", "keep"]
    assert ns.logs[0][0] == "SESSION_PERSIST_V1 ucitao 2 sesija"


def test_empty_file_is_corrupt_renamed(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, None, raw="")
    assert m.sess_load(ns) is None
    assert not os.path.exists(ns.SESSION_FILE)
    assert os.path.exists(ns.SESSION_FILE + ".corrupt.1234")
    assert ns.logs == [("SESSION_LOAD_CORRUPT_V1: renamed corrupt session file", "warn")]
    # early return: no prune/shares
    assert ns.calls == []
    assert dict(ns.SESSIONS) == {}


def test_corrupt_json_renamed_returns_early(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, None, raw="{not json")
    m.sess_load(ns)
    assert os.path.exists(ns.SESSION_FILE + ".corrupt.1234")
    assert ns.calls == []


def test_corrupt_rename_failure_swallowed(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, None, raw="{bad")

    class _OS:
        path = os.path

        @staticmethod
        def replace(a, b):
            raise OSError("nope")

    ns.os = _OS
    assert m.sess_load(ns) is None
    assert os.path.exists(ns.SESSION_FILE)
    assert ns.logs == [] and ns.calls == []


def test_json_empty_object_and_null(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, {})
    m.sess_load(ns)
    assert ns.logs == [("SESSION_PERSIST_V1 ucitao 0 sesija", "info")]
    ns2 = _ns(tmp_path)
    _write(ns2, None, raw="null")
    m.sess_load(ns2)  # `(data or {})` handles None
    assert ns2.logs == [("SESSION_PERSIST_V1 ucitao 0 sesija", "info")]
    assert ns2.calls == ["prune_state", "sess_prune", "shares_load"]


def test_json_list_triggers_outer_error_log(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, [1, 2])
    m.sess_load(ns)  # list has no .items -> AttributeError caught
    assert ns.logs[0][1] == "error"
    assert ns.logs[0][0].startswith("sess_load greska: ")
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_json_list_with_deleted_skips_pop(tmp_path):
    ns = _ns(tmp_path, deleted={"x"})
    _write(ns, [1])
    m.sess_load(ns)
    assert ns.logs[0][1] == "error"


def test_non_dict_message_list_error_logged_truncated(tmp_path):
    ns = _ns(tmp_path)
    _write(ns, {"a": 5})  # 5[-3:] TypeError
    m.sess_load(ns)
    assert ns.logs[-1][1] == "error"
    assert len(ns.logs[-1][0]) <= len("sess_load greska: ") + 120
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_store_mod_none_falls_back_to_file(tmp_path):
    ns = _ns(tmp_path, store=None)
    _write(ns, {"s": [M(1)]})
    m.sess_load(ns)
    assert list(ns.SESSIONS) == ["s"]


def test_store_disabled_falls_back_to_file(tmp_path):
    st = _Store(enabled=False)
    ns = _ns(tmp_path, store=st)
    _write(ns, {"s": [M(1)]})
    m.sess_load(ns)
    assert list(ns.SESSIONS) == ["s"]
    assert st.calls == []


def test_dir_store_loads_skips_empty_and_deleted(tmp_path):
    st = _Store(data={"a": [M(i) for i in range(5)], "d": [M(1)], "e": [], "bad": [{"x": 1}], "z": [M(9)]})
    ns = _ns(tmp_path, store=st, deleted={"d"})
    m.sess_load(ns)
    assert list(ns.SESSIONS) == ["a", "z"]
    assert [x["content"] for x in ns.SESSIONS["a"]] == ["2", "3", "4"]
    assert ns.logs == [("SESSION_DIR_STORE_V1 ucitao 2 sesija", "info")]
    assert st.calls == ["load_all"]
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_dir_store_migrates_from_monolith_when_empty(tmp_path):
    st = _Store(data={}, after_migrate={"m": [M(1)]}, mig={"saved": 1, "failed": 0})
    ns = _ns(tmp_path, store=st)
    _write(ns, {"m": [M(1)]})
    m.sess_load(ns)
    assert st.calls == ["load_all", ("migrate", ns.SESSION_FILE), "load_all"]
    assert ns.logs[0] == ("SESSION_DIR_STORE_V1 migrated=1 failed=0", "info")
    assert ns.logs[1][0] == "SESSION_DIR_STORE_V1 ucitao 1 sesija"
    assert list(ns.SESSIONS) == ["m"]


def test_dir_store_no_migrate_without_file(tmp_path):
    st = _Store(data={})
    ns = _ns(tmp_path, store=st)
    m.sess_load(ns)
    assert st.calls == ["load_all"]
    assert ns.logs == [("SESSION_DIR_STORE_V1 ucitao 0 sesija", "info")]


def test_dir_store_load_error_warns_and_continues(tmp_path):
    st = _Store(load_exc=RuntimeError("boom" * 100))
    ns = _ns(tmp_path, store=st)
    m.sess_load(ns)
    assert ns.logs[0][1] == "warn"
    assert ns.logs[0][0].startswith("SESSION_DIR_STORE_V1 load greska: boom")
    assert len(ns.logs[0][0]) == len("SESSION_DIR_STORE_V1 load greska: ") + 120
    assert ns.logs[1][0] == "SESSION_DIR_STORE_V1 ucitao 0 sesija"
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_dir_store_data_none_handled(tmp_path):
    st = _Store(data=None)
    st.data = None
    ns = _ns(tmp_path, store=st)
    m.sess_load(ns)  # None -> .pop on None for deleted only if deleted; else `or {}`
    assert ns.logs[-1][0] == "SESSION_DIR_STORE_V1 ucitao 0 sesija"


def test_store_mod_raises_outer_error_logged(tmp_path):
    def boom():
        raise ValueError("x")

    ns = _ns(tmp_path, store_mod=boom)
    m.sess_load(ns)
    assert ns.logs == [("sess_load greska: x", "error")]
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_prune_logs_when_nonzero(tmp_path):
    ns = _ns(tmp_path, prune_ret=4)
    m.sess_load(ns)
    assert ns.logs == [("SESS_PRUNE_V1: odbaceno 4 starih sesija", "info")]


def test_prune_exception_swallowed_and_shares_still_loaded(tmp_path):
    ns = _ns(tmp_path, prune_exc=RuntimeError("p"))
    m.sess_load(ns)
    assert ns.logs == []
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_call_order(tmp_path):
    ns = _ns(tmp_path)
    m.sess_load(ns)
    assert ns.calls == ["prune_state", "sess_prune", "shares_load"]


def test_wrapper_forwards_harness_module(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_sess_load_core", lambda h: seen.append(h) or "ret")
    assert g._sess_load() == "ret"
    assert seen == [g]


def test_wrapper_runs_against_live_harness_with_tmp_state(tmp_path, monkeypatch):
    sf = tmp_path / "s.json"
    sf.write_text(json.dumps({"w": [M(1)]}), encoding="utf-8")
    sess = collections.OrderedDict()
    monkeypatch.setattr(g, "SESSIONS", sess)
    monkeypatch.setattr(g, "SESSION_FILE", str(sf))
    monkeypatch.setattr(g, "_SESS_DELETED", set())
    monkeypatch.setattr(g, "_sess_store_mod", lambda: None)
    monkeypatch.setattr(g, "_prune_state", lambda: None)
    monkeypatch.setattr(g, "_sess_prune", lambda: 0)
    monkeypatch.setattr(g, "_shares_load", lambda: None)
    logs = []
    monkeypatch.setattr(g, "log", lambda msg, lvl="info": logs.append((msg, lvl)))
    assert g._sess_load() is None
    assert list(sess) == ["w"]
    assert logs == [("SESSION_PERSIST_V1 ucitao 1 sesija", "info")]
