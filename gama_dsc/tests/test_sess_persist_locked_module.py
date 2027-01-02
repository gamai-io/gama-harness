# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_sess_persist_locked (offline, fake harness)."""
import json
import os
import threading
import time
import types

import gama_harness as g
import gama_sess_persist_locked as spl


class FakeStore:
    def __init__(self, enabled=True, result=None, raises=None):
        self.enabled = enabled
        self.result = {} if result is None else result
        self.raises = raises
        self.calls = []

    def dir_enabled(self):
        return self.enabled

    def save_many(self, changed, deleted=None):
        self.calls.append((changed, list(deleted or [])))
        if self.raises:
            raise self.raises
        return self.result


def make_h(tmp_path, store=None):
    h = types.SimpleNamespace()
    h.SESSIONS = {}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESSION_FILE = str(tmp_path / "sessions.json")
    h.SESS_META = {}
    h._SESS_DELETED = set()
    h._SESS_DIR_LAST_SIG = {}
    h._SESS_IO_LOCK = threading.RLock()
    h._SESS_LAST_SIG = None
    h.calls = []
    h.logs = []
    h._sess_meta_save = lambda: h.calls.append(("save",))
    h._sess_meta_touch = lambda k, ts=None, n=None: h.calls.append(("touch", k, ts, n))
    h._sess_prune = lambda: h.calls.append(("prune",))
    h._store = store
    h._sess_store_mod = lambda: h._store
    h.json = json
    h.log = lambda msg, lvl="info": h.logs.append((msg, lvl))
    h.os = os
    h.threading = threading
    h.time = time
    return h


def msgs(*texts):
    return [{"role": "user", "content": t} for t in texts]


# ---------------- file mode ----------------

def test_file_mode_writes_json_and_updates_sig(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["a"] = msgs("hi", "yo")
    spl.sess_persist_locked(h)
    assert h.calls[0] == ("prune",)
    data = json.load(open(h.SESSION_FILE, encoding="utf-8"))
    assert data == {"a": h.SESSIONS["a"]}
    assert h._SESS_LAST_SIG is not None
    assert ("save",) in h.calls
    # no leftover tmp files
    assert [p.name for p in tmp_path.iterdir()] == ["sessions.json"]
    assert oct(os.stat(h.SESSION_FILE).st_mode & 0o777) == "0o600"


def test_file_mode_unchanged_signature_skips_write(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["a"] = msgs("hi")
    spl.sess_persist_locked(h)
    os.remove(h.SESSION_FILE)
    h.calls.clear()
    spl.sess_persist_locked(h)
    assert not os.path.exists(h.SESSION_FILE)
    assert h.calls == [("prune",)]


def test_file_mode_signature_change_rewrites(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["a"] = msgs("hi")
    spl.sess_persist_locked(h)
    sig1 = h._SESS_LAST_SIG
    h.SESSIONS["a"].append({"role": "assistant", "content": "more"})
    spl.sess_persist_locked(h)
    assert h._SESS_LAST_SIG != sig1
    assert len(json.load(open(h.SESSION_FILE))["a"]) == 2


def test_signature_shape(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["a"] = [{"content": "abc", "model": "xy", "ts": 12}, {"content": "zz" * 40}]
    spl.sess_persist_locked(h)
    (t,) = h._SESS_LAST_SIG
    assert t == ("a", 2, 3 + 80, "zz" * 32, 2 + 2)


def test_signature_sorted_and_empty_session(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["b"] = []
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert [t[0] for t in h._SESS_LAST_SIG] == ["a", "b"]
    assert h._SESS_LAST_SIG[1] == ("b", 0, 0, "", 0)


def test_meta_new_and_touch(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["new"] = msgs("x")
    h.SESSIONS["same"] = msgs("x")
    h.SESSIONS["chg"] = msgs("x", "y")
    h.SESS_META["same"] = {"ts": 5, "n": 1}
    h.SESS_META["chg"] = {"ts": 5, "n": 1}
    spl.sess_persist_locked(h)
    assert h.SESS_META["new"] == {"ts": 0, "n": 1}
    touches = [c for c in h.calls if c[0] == "touch"]
    assert len(touches) == 1
    assert touches[0][1] == "chg" and touches[0][3] == 2
    assert isinstance(touches[0][2], int)


def test_merge_preserves_foreign_disk_sessions(tmp_path):
    h = make_h(tmp_path)
    json.dump({"disk": msgs("d"), "a": msgs("old"), "gone": msgs("g"), "empty": [], "bad": "x"},
              open(h.SESSION_FILE, "w"))
    h.SESSIONS["a"] = msgs("new")
    h._SESS_DELETED.add("gone")
    spl.sess_persist_locked(h)
    data = json.load(open(h.SESSION_FILE))
    assert data["a"] == msgs("new")
    assert data["disk"] == msgs("d")
    assert "gone" not in data and "empty" not in data and "bad" not in data
    # file mode does not clear deleted set
    assert h._SESS_DELETED == {"gone"}


def test_corrupt_disk_file_ignored(tmp_path):
    h = make_h(tmp_path)
    open(h.SESSION_FILE, "w").write("{not json")
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert json.load(open(h.SESSION_FILE)) == {"a": msgs("x")}


def test_disk_non_dict_ignored(tmp_path):
    h = make_h(tmp_path)
    open(h.SESSION_FILE, "w").write("[1,2]")
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert json.load(open(h.SESSION_FILE)) == {"a": msgs("x")}


def test_store_mod_none_is_file_mode(tmp_path):
    h = make_h(tmp_path, store=None)
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert os.path.exists(h.SESSION_FILE)


def test_store_dir_disabled_is_file_mode(tmp_path):
    h = make_h(tmp_path, store=FakeStore(enabled=False))
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert os.path.exists(h.SESSION_FILE)
    assert h._store.calls == []


def test_write_error_swallowed_and_sig_not_updated(tmp_path):
    h = make_h(tmp_path)
    h.SESSION_FILE = str(tmp_path / "nodir" / "s.json")
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)  # must not raise
    assert h._SESS_LAST_SIG is None
    assert ("save",) not in h.calls


def test_prune_error_swallowed(tmp_path):
    h = make_h(tmp_path)

    def boom():
        raise RuntimeError("x")
    h._sess_prune = boom
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert not os.path.exists(h.SESSION_FILE)


def test_bad_message_entries_do_not_crash(tmp_path):
    h = make_h(tmp_path)
    h.SESSIONS["a"] = ["notadict"]
    spl.sess_persist_locked(h)  # inner try swallows; sig still computed
    assert h._SESS_LAST_SIG[0][:2] == ("a", 1)


# ---------------- dir mode ----------------

def test_dir_mode_saves_changed_and_updates_state(tmp_path):
    st = FakeStore(enabled=True)
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    h.SESSIONS["b"] = msgs("y")
    h._SESS_DELETED.update({"d1", ""})
    h._SESS_DIR_LAST_SIG["stale"] = ("stale", 0, 0, "", 0)
    spl.sess_persist_locked(h)
    (changed, deleted), = st.calls
    assert set(changed) == {"a", "b"}
    assert changed["a"] == msgs("x") and changed["a"] is not h.SESSIONS["a"]
    assert deleted == ["d1"]
    assert "d1" not in h._SESS_DELETED and "" in h._SESS_DELETED
    assert set(h._SESS_DIR_LAST_SIG) == {"a", "b"}
    assert h._SESS_LAST_SIG == tuple(sorted(h._SESS_DIR_LAST_SIG.values()))
    assert ("save",) in h.calls
    assert not os.path.exists(h.SESSION_FILE)


def test_dir_mode_no_change_skips(tmp_path):
    st = FakeStore()
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    spl.sess_persist_locked(h)
    assert len(st.calls) == 1


def test_dir_mode_only_changed_session_saved(tmp_path):
    st = FakeStore()
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    h.SESSIONS["b"] = msgs("y")
    spl.sess_persist_locked(h)
    h.SESSIONS["b"].append({"content": "z"})
    spl.sess_persist_locked(h)
    assert set(st.calls[1][0]) == {"b"}


def test_dir_mode_deleted_triggers_save_even_if_unchanged(tmp_path):
    st = FakeStore()
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    h._SESS_DELETED.add("a2")
    spl.sess_persist_locked(h)
    assert st.calls[1] == ({}, ["a2"])
    assert "a2" not in h._SESS_DELETED


def test_dir_mode_failed_result_logs_warn_and_keeps_retry_markers(tmp_path):
    st = FakeStore(result={"failed": ["a"]})
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert any("save failed" in m and lvl == "warn" for m, lvl in h.logs)
    assert h._SESS_LAST_SIG is None
    assert "a" not in h._SESS_DIR_LAST_SIG
    spl.sess_persist_locked(h)
    assert len(st.calls) == 2


def test_dir_mode_save_exception_logged_and_keeps_tombstone(tmp_path):
    st = FakeStore(raises=OSError("disk full"))
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    h._SESS_DELETED.add("d")
    spl.sess_persist_locked(h)
    assert any("greska" in m and "disk full" in m for m, _ in h.logs)
    assert "d" in h._SESS_DELETED
    assert h._SESS_LAST_SIG is None


def test_dir_mode_meta_save_error_leaves_sig(tmp_path):
    st = FakeStore()
    h = make_h(tmp_path, store=st)

    def boom():
        raise RuntimeError("x")
    h._sess_meta_save = boom
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    assert h._SESS_LAST_SIG is None


def test_dir_mode_session_removed_not_in_last_sig(tmp_path):
    st = FakeStore()
    h = make_h(tmp_path, store=st)
    h.SESSIONS["a"] = msgs("x")
    spl.sess_persist_locked(h)
    del h.SESSIONS["a"]
    h._SESS_DELETED.add("a")
    spl.sess_persist_locked(h)
    assert h._SESS_DIR_LAST_SIG == {}
    assert st.calls[1] == ({}, ["a"])


# ---------------- wrapper ----------------

def test_harness_wrapper_forwards_live_module(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_sess_persist_locked_core",
                        lambda harness: seen.append(harness) or "r")
    assert g._sess_persist_locked() == "r"
    assert seen == [g]


def test_harness_wrapper_uses_core_function():
    assert g._sess_persist_locked_core is spl.sess_persist_locked
