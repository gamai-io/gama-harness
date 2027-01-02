"""Batch 179: offline tests for the rewind redo stack (rewind_redo.py + wiring)."""
import collections
import os
import stat
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from gama_core.storage import rewind as rw
from gama_core.storage import rewind_redo as rr
from gama_core.storage import rewind_snapshot as rs

ROOT = Path(__file__).resolve().parents[2]


class FakeH:
    """Fake harness with a real temp rewind dir and in-memory sessions."""

    def __init__(self, tmp, recs=None, with_redo_attrs=True):
        self.rdir = Path(tmp) / "rewind"
        self.rdir.mkdir()
        self._REWIND_DIR = str(self.rdir)
        self.os = os
        self.time = time
        self.deque = collections.deque
        self.HIST_MAX = 100
        self.SESSIONS = {}
        self.SESSIONS_LOCK = threading.RLock()
        self.CONFIG = {"model": "m0"}
        self.recs = list(recs or [])
        self.persisted = 0
        self.touched = []
        self.fs_created = []
        self._fs_n = 0
        self.logs = []
        self._ct_shutil = types.SimpleNamespace(copyfile=lambda a, b: None)
        if with_redo_attrs:
            self._rewind_fs_create = self._fs_create

    def _rewind_path(self, sid):
        return str(self.rdir / (str(sid) + ".json"))

    def _fs_create(self, sid):
        self._fs_n += 1
        cid = "fs%d" % self._fs_n
        self.fs_created.append(cid)
        return {"id": cid, "files": []}

    def _rewind_load(self, sid):
        return [dict(r) for r in self.recs]

    def _rewind_save(self, sid, recs):
        self.recs = list(recs)

    def _rewind_sid_lock(self, sid):
        return threading.RLock()

    def _sess_deque(self, sid):
        return self.SESSIONS.get(sid) or []

    def _sess_model_get(self, sid):
        return ""

    def _ct_index_flush(self):
        pass

    def _ct_index_load(self):
        return []

    def _ct_max_bytes(self):
        return 1 << 20

    def _sess_meta_touch(self, sid, ts=0, n=0):
        self.touched.append((sid, n))

    def _sess_meta_save(self):
        pass

    def _sess_persist(self):
        self.persisted += 1

    def _sha256_file(self, p):
        return ""

    def log(self, *a, **k):
        self.logs.append(a)


def _msgs(n, tag="m"):
    return [{"role": "user", "content": "%s%d" % (tag, i)} for i in range(n)]


@pytest.fixture
def h(tmp_path):
    return FakeH(tmp_path)


# ---------------- redo stack ----------------

def test_push_load_pop_clear(h):
    assert rr.load_redo(h, "s") == []
    assert rr.pop_redo(h, "s") is None
    assert rr.push_redo(h, "s", {"a": 1})
    assert rr.push_redo(h, "s", {"a": 2})
    assert [e["a"] for e in rr.load_redo(h, "s")] == [1, 2]
    assert rr.pop_redo(h, "s") == {"a": 2}
    assert rr.pop_redo(h, "s") == {"a": 1}
    assert rr.pop_redo(h, "s") is None
    assert not os.path.exists(rr.redo_path(h, "s"))
    rr.push_redo(h, "s", {"a": 3})
    assert rr.clear_redo(h, "s") is True
    assert rr.load_redo(h, "s") == []
    assert rr.clear_redo(h, "s") is True  # idempotent


def test_push_rejects_non_dict(h):
    assert rr.push_redo(h, "s", "x") is False
    assert rr.load_redo(h, "s") == []


def test_sessions_isolated(h):
    rr.push_redo(h, "a", {"k": 1})
    assert rr.load_redo(h, "b") == []


def test_cap_env(h, monkeypatch):
    monkeypatch.setenv("GAMA_REWIND_REDO_MAX", "3")
    for i in range(6):
        rr.push_redo(h, "s", {"i": i})
    assert [e["i"] for e in rr.load_redo(h, "s")] == [3, 4, 5]


def test_cap_env_invalid_falls_back(h, monkeypatch):
    for bad in ("abc", "0", "-2", ""):
        monkeypatch.setenv("GAMA_REWIND_REDO_MAX", bad)
        assert rr._max_entries(h) == 20


def test_cap_override_arg(h):
    for i in range(5):
        rr.push_redo(h, "s", {"i": i}, max_entries=2)
    assert [e["i"] for e in rr.load_redo(h, "s")] == [3, 4]


def test_file_mode_0600_no_temp_leftovers(h):
    for i in range(3):
        rr.push_redo(h, "s", {"i": i})
    p = rr.redo_path(h, "s")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    leftovers = [f for f in os.listdir(h.rdir) if f.endswith(".tmp") or f.startswith(".redo.")]
    assert leftovers == []


def test_malformed_and_missing_failsafe(h):
    p = rr.redo_path(h, "s")
    assert rr.load_redo(h, "s") == []
    Path(p).write_text("{not json", encoding="utf-8")
    assert rr.load_redo(h, "s") == []
    assert rr.pop_redo(h, "s") is None
    Path(p).write_text('{"a": 1}', encoding="utf-8")
    assert rr.load_redo(h, "s") == []
    Path(p).write_text('[1, "x", {"ok": 1}]', encoding="utf-8")
    assert rr.load_redo(h, "s") == [{"ok": 1}]
    Path(p).write_text("garbage", encoding="utf-8")
    assert rr.push_redo(h, "s", {"n": 1})
    assert rr.load_redo(h, "s") == [{"n": 1}]


def test_redo_path_failsafe():
    assert rr.redo_path(types.SimpleNamespace(), "s") == ""

    def _boom(s):
        raise RuntimeError("x")
    bad = types.SimpleNamespace(_rewind_path=_boom)
    assert rr.redo_path(bad, "s") == ""
    assert rr.push_redo(types.SimpleNamespace(), "s", {"a": 1}) is False
    assert rr.load_redo(types.SimpleNamespace(), "s") == []
    assert rr.pop_redo(types.SimpleNamespace(), "s") is None


def test_redo_path_traversal_blocked(tmp_path):
    hh = types.SimpleNamespace(_REWIND_DIR=str(tmp_path / "r"),
                               _rewind_path=lambda s: str(tmp_path / "r" / ".." / "evil"))
    assert rr.redo_path(hh, "s") == ""
    hh2 = types.SimpleNamespace(_REWIND_DIR=str(tmp_path / "r"),
                                _rewind_path=lambda s: str(tmp_path / "other" / "x"))
    assert rr.redo_path(hh2, "s") == ""


def test_redo_path_fallback_rewind_dir(tmp_path):
    hh = types.SimpleNamespace(_REWIND_DIR=str(tmp_path))
    p = rr.redo_path(hh, "../../etc/passwd")
    assert p.startswith(str(tmp_path)) and p.endswith(".redo.json")
    assert ".." not in p


# ---------------- rewind_apply pushes redo ----------------

def _setup_two_turns(h):
    h.recs = [{"ts": 1.0, "turn_index": 0, "messages_len": 0, "model": "a"},
              {"ts": 2.0, "turn_index": 1, "messages_len": 2, "model": "b", "fsundo_id": ""}]
    h.SESSIONS["s"] = collections.deque(_msgs(5), maxlen=100)


def test_rewind_apply_pushes_redo_entry(h):
    _setup_two_turns(h)
    out = rw.rewind_apply_unlocked(h, "s", n=1, restore_files=False)
    assert out["ok"] and out["remaining"] == 2
    ents = rr.load_redo(h, "s")
    assert len(ents) == 1
    e = ents[0]
    assert e["removed_messages"] == _msgs(5)[2:]
    assert e["turn_index"] == 1 and e["model"] == "b"
    assert e["restore_files"] is False
    assert e["redo_fsundo_id"] == ""  # restore_files False -> no fs checkpoint
    assert list(h.SESSIONS["s"]) == _msgs(5)[:2]


def test_rewind_apply_with_files_records_fs_checkpoint(h):
    _setup_two_turns(h)
    out = rw.rewind_apply_unlocked(h, "s", n=1, restore_files=True)
    assert out["ok"]
    e = rr.load_redo(h, "s")[0]
    assert e["redo_fsundo_id"] == "fs1"
    for k in ("ok", "sid", "rewound", "turn_index", "messages_len", "remaining",
              "history_rewound", "model", "files_restored", "files_deleted",
              "files_restored_changes", "files_skipped_big", "files_ok"):
        assert k in out
    assert "redone" not in out


def test_rewind_apply_failure_pushes_nothing(h):
    h.SESSIONS["s"] = collections.deque(_msgs(3), maxlen=100)
    out = rw.rewind_apply_unlocked(h, "s", n=1)
    assert out["ok"] is False
    assert rr.load_redo(h, "s") == []


def test_old_harness_without_redo_attrs_noop(tmp_path):
    hh = FakeH(tmp_path, with_redo_attrs=False)
    del hh._REWIND_DIR
    hh._rewind_path = None  # not callable -> redo_path returns ""
    _setup_two_turns(hh)
    out = rw.rewind_apply_unlocked(hh, "s", n=1, restore_files=False)
    assert out["ok"] is True and out["remaining"] == 2
    assert out["rewound"] == 1 and out["history_rewound"] is True
    assert list(hh.SESSIONS["s"]) == _msgs(5)[:2]
    assert list(hh.rdir.iterdir()) == []


# ---------------- rewind_redo ----------------

def test_redo_single_restores_and_persists(h):
    _setup_two_turns(h)
    rw.rewind_apply_unlocked(h, "s", n=1, restore_files=False)
    h.persisted = 0
    out = rr.rewind_redo(h, "s", restore_files=False)
    assert out["ok"] and out["redone"] == 1
    assert out["restored_messages"] == 3 and out["remaining"] == 5
    assert list(h.SESSIONS["s"]) == _msgs(5)
    assert h.persisted == 1 and h.touched[-1] == ("s", 5)
    assert rr.load_redo(h, "s") == []
    again = rr.rewind_redo(h, "s", restore_files=False)
    assert again["ok"] is False and again["redone"] == 0


def test_redo_multiple_order(h):
    allm = _msgs(6)
    rr.push_redo(h, "s", {"removed_messages": allm[4:], "redo_fsundo_id": ""})
    rr.push_redo(h, "s", {"removed_messages": allm[1:4], "redo_fsundo_id": ""})
    h.SESSIONS["s"] = collections.deque(allm[:1], maxlen=100)
    o1 = rr.rewind_redo(h, "s", 1, restore_files=False)
    assert o1["redone"] == 1 and list(h.SESSIONS["s"]) == allm[:4]
    o2 = rr.rewind_redo(h, "s", 1, restore_files=False)
    assert o2["redone"] == 1 and list(h.SESSIONS["s"]) == allm


def test_redo_n_steps_and_clamp(h):
    allm = _msgs(6)
    rr.push_redo(h, "s", {"removed_messages": allm[4:], "redo_fsundo_id": ""})
    rr.push_redo(h, "s", {"removed_messages": allm[1:4], "redo_fsundo_id": ""})
    h.SESSIONS["s"] = collections.deque(allm[:1], maxlen=100)
    out = rr.rewind_redo(h, "s", n=99, restore_files=False)
    assert out["redone"] == 2 and out["restored_messages"] == 5
    assert list(h.SESSIONS["s"]) == allm
    assert rr.load_redo(h, "s") == []


def test_redo_n_invalid_treated_as_1(h):
    rr.push_redo(h, "s", {"removed_messages": _msgs(1), "redo_fsundo_id": ""})
    rr.push_redo(h, "s", {"removed_messages": _msgs(2, "z"), "redo_fsundo_id": ""})
    out = rr.rewind_redo(h, "s", n="abc", restore_files=False)
    assert out["redone"] == 1
    assert len(rr.load_redo(h, "s")) == 1


def test_redo_empty_stack(h):
    h.SESSIONS["s"] = collections.deque(_msgs(2), maxlen=100)
    out = rr.rewind_redo(h, "s")
    assert out["ok"] is False and out["redone"] == 0 and out["remaining"] == 2
    assert "no redo" in out["err"]


def test_redo_without_checkpoint_warns(h):
    rr.push_redo(h, "s", {"removed_messages": _msgs(1), "redo_fsundo_id": ""})
    out = rr.rewind_redo(h, "s", restore_files=True)
    assert out["ok"] and out["files_restored"] == 0
    assert "files not restored" in out["warning"]


def test_redo_no_restore_files_no_warning(h):
    rr.push_redo(h, "s", {"removed_messages": _msgs(1), "redo_fsundo_id": "x"})
    out = rr.rewind_redo(h, "s", restore_files="off")
    assert out["ok"] and "warning" not in out


def test_redo_fsundo_restore_called_with_id(h, monkeypatch):
    calls = []
    fake = types.ModuleType("gama_fsundo")

    def _restore(sid, cid=None):
        calls.append((sid, cid))
        return {"ok": True, "restored": ["a", "b"]}
    fake.restore = _restore
    monkeypatch.setitem(sys.modules, "gama_fsundo", fake)
    rr.push_redo(h, "s", {"removed_messages": _msgs(1), "redo_fsundo_id": "c1"})
    rr.push_redo(h, "s", {"removed_messages": _msgs(1, "q"), "redo_fsundo_id": "c2"})
    out = rr.rewind_redo(h, "s", n=2)
    assert calls == [("s", "c2"), ("s", "c1")]
    assert out["files_restored"] == 4 and "warning" not in out


def test_redo_fsundo_failure_warns_but_restores_messages(h, monkeypatch):
    fake = types.ModuleType("gama_fsundo")
    fake.restore = lambda sid, cid=None: {"ok": False, "error": "boom", "restored": []}
    monkeypatch.setitem(sys.modules, "gama_fsundo", fake)
    rr.push_redo(h, "s", {"removed_messages": _msgs(2), "redo_fsundo_id": "c1"})
    out = rr.rewind_redo(h, "s")
    assert out["ok"] and out["restored_messages"] == 2
    assert "boom" in out["warning"]
    assert len(h.SESSIONS["s"]) == 2


def test_redo_fsundo_exception_warns(h, monkeypatch):
    fake = types.ModuleType("gama_fsundo")

    def _r(sid, cid=None):
        raise RuntimeError("explode")
    fake.restore = _r
    monkeypatch.setitem(sys.modules, "gama_fsundo", fake)
    rr.push_redo(h, "s", {"removed_messages": _msgs(1), "redo_fsundo_id": "c1"})
    out = rr.rewind_redo(h, "s")
    assert out["ok"] and "explode" in out["warning"]


def test_redo_roundtrip_through_real_apply_with_fs(h, monkeypatch):
    fake = types.ModuleType("gama_fsundo")
    fake.restore = lambda sid, cid=None: {"ok": True, "restored": ["f"]}
    monkeypatch.setitem(sys.modules, "gama_fsundo", fake)
    _setup_two_turns(h)
    rw.rewind_apply_unlocked(h, "s", n=1, restore_files=True)
    out = rr.rewind_redo(h, "s")
    assert out["ok"] and out["files_restored"] == 1
    assert list(h.SESSIONS["s"]) == _msgs(5)


# ---------------- snapshot clears redo ----------------

def test_new_snapshot_clears_redo(h):
    h.SESSIONS["s"] = collections.deque(_msgs(2), maxlen=100)
    rr.push_redo(h, "s", {"removed_messages": _msgs(1)})
    rr.push_redo(h, "other", {"removed_messages": _msgs(1)})
    rec = rs._rewind_snapshot(h, "s", model="mm")
    assert rec["turn_index"] == 0 and rec["messages_len"] == 2
    assert rr.load_redo(h, "s") == []
    assert len(rr.load_redo(h, "other")) == 1


def test_snapshot_without_redo_dir_still_works(tmp_path):
    hh = FakeH(tmp_path)
    hh._rewind_path = None
    del hh._REWIND_DIR
    rec = rs._rewind_snapshot(hh, "s")
    assert rec["turn_index"] == 0


# ---------------- wiring (source-level) ----------------

def test_post_impl_wiring_source():
    src = (ROOT / "gama_core/web/post_impl.py").read_text(encoding="utf-8")
    assert "from gama_core.storage.rewind import rewind_redo" in src
    assert '_rwb.get("redo")' in src
    assert "Redo nije moguc" in src
    assert '"redo", "redo=1", "redo=true", "redo=yes"' in src


def test_rewind_module_reexports_redo():
    assert rw.rewind_redo is rr.rewind_redo


def test_redo_aborts_when_stack_write_fails(h, monkeypatch):
    h.SESSIONS["s"] = collections.deque(_msgs(1, "base"), maxlen=100)
    rr.push_redo(h, "s", {"removed_messages": _msgs(2)})
    monkeypatch.setattr(rr, "_write_path", lambda path, entries: False)
    out = rr.rewind_redo(h, "s", restore_files=False)
    assert out["ok"] is False and out["redone"] == 0
    assert [m["content"] for m in h.SESSIONS["s"]] == ["base0"]
    assert len(rr.load_redo(h, "s")) == 1
