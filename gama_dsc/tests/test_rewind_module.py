# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_rewind (offline, fake harness)."""
import hashlib
import os
import shutil
import sys
import threading
import time
import types

import pytest
from collections import deque

import gama_harness as g
import gama_rewind as rw


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def make_h(recs=None, sessions=None, ct_items=None, flush_raises=False, meta_raises=False,
           persist_raises=False):
    calls = {"flush": 0, "meta_touch": [], "meta_save": 0, "persist": 0, "logs": []}
    h = types.SimpleNamespace()
    h.HIST_MAX = 50
    h.SESSIONS = dict(sessions or {})
    h.SESSIONS_LOCK = threading.RLock()

    def flush():
        calls["flush"] += 1
        if flush_raises:
            raise RuntimeError("x")

    h._ct_index_flush = flush
    h._ct_index_load = lambda: list(ct_items or [])
    h._ct_max_bytes = lambda: 5 * 1024 * 1024
    h._ct_shutil = shutil
    h._rewind_load = lambda sid: list(recs or [])
    h._sess_deque = lambda sid: h.SESSIONS.get(sid) or deque()

    def meta_touch(sid, **kw):
        calls["meta_touch"].append((sid, kw))

    def meta_save():
        calls["meta_save"] += 1
        if meta_raises:
            raise RuntimeError("m")

    def persist():
        calls["persist"] += 1
        if persist_raises:
            raise RuntimeError("p")

    h._sess_meta_touch = meta_touch
    h._sess_meta_save = meta_save
    h._sess_persist = persist
    h._sha256_file = sha
    h.deque = deque
    h.log = lambda msg, lvl="info": calls["logs"].append((msg, lvl))
    h.os = os
    h.time = time
    h.calls = calls
    return h


def msgs(k):
    return [{"role": "user", "content": "m%d" % i} for i in range(k)]


RECS = [
    {"turn_index": 1, "messages_len": 2, "ts": 100.0, "model": "m1"},
    {"turn_index": 2, "messages_len": 4, "ts": 200.0, "model": "m2"},
    {"turn_index": 3, "messages_len": 6, "ts": 300.0, "model": "m3"},
]


def test_no_snapshots():
    h = make_h(recs=[], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s")
    assert r["ok"] is False and r["err"] == "no turn snapshots for this session"
    assert r["remaining"] == 3 and r["rewound"] == 0 and r["files_restored"] == 0
    assert h.calls["flush"] == 1


def test_flush_exception_ignored_and_default_sid():
    h = make_h(recs=[], flush_raises=True)
    r = rw.rewind_apply_unlocked(h, None)
    assert r["sid"] == "default" and r["ok"] is False


def test_turn_index_not_int():
    h = make_h(recs=RECS)
    r = rw.rewind_apply_unlocked(h, "s", turn_index="abc")
    assert r == {"ok": False, "err": "turn_index must be an integer", "files_restored": 0}


def test_turn_index_missing():
    h = make_h(recs=RECS, sessions={"s": deque(msgs(6))})
    r = rw.rewind_apply_unlocked(h, "s", turn_index=99)
    assert r["ok"] is False and r["err"] == "turn_index 99 does not exist"
    assert r["remaining"] == 6


def test_turn_index_exact_and_next_higher():
    h = make_h(recs=RECS, sessions={"s": deque(msgs(6))})
    r = rw.rewind_apply_unlocked(h, "s", turn_index=2, restore_files=False)
    assert r["ok"] and r["turn_index"] == 2 and r["rewound"] == 2
    assert r["messages_len"] == 4 and r["remaining"] == 4 and r["model"] == "m2"
    # gap: turn_index 0 -> first rec with index >= 0
    h = make_h(recs=RECS, sessions={"s": deque(msgs(6))})
    r = rw.rewind_apply_unlocked(h, "s", turn_index=0, restore_files=False)
    assert r["turn_index"] == 1 and r["remaining"] == 2


def test_n_steps_and_clamp():
    h = make_h(recs=RECS, sessions={"s": deque(msgs(8))})
    r = rw.rewind_apply_unlocked(h, "s", n=1, restore_files=False)
    assert r["turn_index"] == 3 and r["rewound"] == 1 and r["remaining"] == 6
    h = make_h(recs=RECS, sessions={"s": deque(msgs(8))})
    r = rw.rewind_apply_unlocked(h, "s", n=2, restore_files=False)
    assert r["turn_index"] == 2 and r["remaining"] == 4
    h = make_h(recs=RECS, sessions={"s": deque(msgs(8))})
    r = rw.rewind_apply_unlocked(h, "s", n=10, restore_files=False)
    assert r["turn_index"] == 1 and r["rewound"] == 10 and r["remaining"] == 2
    h = make_h(recs=RECS, sessions={"s": deque(msgs(8))})
    with pytest.raises(ValueError):
        rw.rewind_apply_unlocked(h, "s", n="bad", restore_files=False)
    return
    assert r["turn_index"] == 3  # falls back to 1 step


def test_history_truncate_and_meta_persist():
    m = msgs(6)
    h = make_h(recs=RECS, sessions={"s": deque(m)})
    r = rw.rewind_apply_unlocked(h, "s", n=2, restore_files=False)
    assert list(h.SESSIONS["s"]) == m[:4]
    assert h.SESSIONS["s"].maxlen == 50
    assert r["history_rewound"] is True
    assert len(h.calls["meta_touch"]) == 1
    sid, kw = h.calls["meta_touch"][0]
    assert sid == "s" and kw["n"] == 4 and isinstance(kw["ts"], int)
    assert h.calls["meta_save"] == 1 and h.calls["persist"] == 1


def test_no_truncate_keeps_history_no_persist():
    m = msgs(6)
    h = make_h(recs=RECS, sessions={"s": deque(m)})
    r = rw.rewind_apply_unlocked(h, "s", n=2, restore_files=False, truncate_history=False)
    assert list(h.SESSIONS["s"]) == m
    assert r["history_rewound"] is False and r["remaining"] == 6
    assert h.calls["meta_touch"] == [] and h.calls["meta_save"] == 0 and h.calls["persist"] == 0


def test_meta_and_persist_errors_swallowed():
    h = make_h(recs=RECS, sessions={"s": deque(msgs(6))}, meta_raises=True, persist_raises=True)
    r = rw.rewind_apply_unlocked(h, "s", restore_files=False)
    assert r["ok"] is True
    assert h.calls["persist"] == 1


def test_restore_false_skips_files():
    h = make_h(recs=[dict(RECS[0], fsundo_id="c1")], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s", restore_files=False)
    assert r["files_restored"] == 0 and r["files_ok"] is True and "warning" not in r


def test_restore_true_no_fsundo_id_warns():
    h = make_h(recs=[RECS[0]], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s")
    assert r["files_ok"] is False and r["files_restored"] == 0
    assert "nema fsundo checkpointa" in r["warning"]


def _fake_fsundo(monkeypatch, result=None, exc=None):
    seen = {}
    mod = types.ModuleType("gama_fsundo")

    def restore(sid, cid=None):
        seen["args"] = (sid, cid)
        if exc:
            raise exc
        return result

    mod.restore = restore
    monkeypatch.setitem(sys.modules, "gama_fsundo", mod)
    return seen


def test_fsundo_restore_ok(monkeypatch):
    seen = _fake_fsundo(monkeypatch, {"ok": True, "restored": ["a", "b"]})
    h = make_h(recs=[dict(RECS[0], fsundo_id="c1")], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s")
    assert seen["args"] == ("s", "c1")
    assert r["files_restored"] == 2 and r["files_ok"] is True and "warning" not in r


def test_fsundo_restore_failure_dict(monkeypatch):
    _fake_fsundo(monkeypatch, {"ok": False, "error": "boom"})
    h = make_h(recs=[dict(RECS[0], fsundo_id="c1")], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s")
    assert r["files_ok"] is False and r["files_restored"] == 0
    assert "restore fajlova nije uspio: boom" in r["warning"]


def test_fsundo_restore_exception(monkeypatch):
    _fake_fsundo(monkeypatch, exc=RuntimeError("kaput"))
    h = make_h(recs=[dict(RECS[0], fsundo_id="c1")], sessions={"s": deque(msgs(3))})
    r = rw.rewind_apply_unlocked(h, "s")
    assert r["files_ok"] is False and "kaput" in r["warning"]


def test_created_file_deleted_when_sha_matches(tmp_path):
    p = tmp_path / "new.txt"
    p.write_text("hello")
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(p), "existed": False, "after_sha": sha(str(p))}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert not p.exists()
    assert r["files_deleted"] == 1 and r["files_partial"] is True
    assert "obrisano 1 fajlova" in r["warning"]


def test_created_file_kept_on_sha_mismatch_or_missing_sha(tmp_path):
    p1 = tmp_path / "a.txt"
    p1.write_text("x")
    p2 = tmp_path / "b.txt"
    p2.write_text("y")
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(p1), "existed": False, "after_sha": "deadbeef"},
        {"path": str(p2), "existed": False}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert p1.exists() and p2.exists()
    assert r["files_deleted"] == 0
    assert "zadrzani" in r["warning"] and "a.txt" in r["warning"] and "b.txt" in r["warning"]


def test_other_sid_and_out_of_window_ignored(tmp_path):
    p1 = tmp_path / "o.txt"
    p1.write_text("x")
    p2 = tmp_path / "w.txt"
    p2.write_text("x")
    items = [
        {"sid": "other", "ts": 150.0, "files": [{"path": str(p1), "existed": False, "after_sha": sha(str(p1))}]},
        {"sid": "s", "ts": 250.0, "files": [{"path": str(p2), "existed": False, "after_sha": sha(str(p2))}]},
    ]
    # target = RECS[0] (ts 100), window [100, 200)
    h = make_h(recs=RECS, sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", turn_index=1)
    assert p1.exists() and p2.exists() and r["files_deleted"] == 0


def test_changed_file_restored_from_before(tmp_path):
    before = tmp_path / "before.bak"
    before.write_text("old")
    target = tmp_path / "sub" / "f.txt"
    target.parent.mkdir()
    target.write_text("new")
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(target), "existed": True, "before_path": str(before),
         "after_sha": sha(str(target))}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert target.read_text() == "old"
    assert r["files_restored_changes"] == 1 and r["files_ok"] is True
    assert "vraceno 1 fajlova iz CHANGES" in r["warning"]


def test_changed_file_sha_mismatch_not_restored(tmp_path):
    before = tmp_path / "before.bak"
    before.write_text("old")
    target = tmp_path / "f.txt"
    target.write_text("user edit")
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(target), "existed": True, "before_path": str(before),
         "after_sha": "0" * 64}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert target.read_text() == "user edit"
    assert r["files_restored_changes"] == 0
    # warning is the fsundo-missing warning; changes-section sha mismatch is silently kept
    assert "nema fsundo checkpointa" in r["warning"]


def test_changed_file_restore_error_logged(tmp_path):
    before = tmp_path / "before.bak"
    before.write_text("old")
    target = tmp_path / "f.txt"
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(target), "existed": True, "before_path": str(before)}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)

    class BadShutil:
        @staticmethod
        def copyfile(a, b):
            raise OSError("disk full")

    h._ct_shutil = BadShutil
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert r["files_restored_changes"] == 0
    assert any("REWIND_CHANGES_RESTORE_V1" in m and "disk full" in m for m, _ in h.calls["logs"])


def test_too_big_skipped(tmp_path):
    items = [{"sid": "s", "ts": 150.0, "files": [
        {"path": str(tmp_path / "huge.bin"), "existed": True, "too_big": True}]}]
    h = make_h(recs=RECS[:2], sessions={"s": deque(msgs(6))}, ct_items=items)
    r = rw.rewind_apply_unlocked(h, "s", n=2)
    assert r["files_skipped_big"] == ["huge.bin"]
    assert "preskoceni preveliki (>5 MB): huge.bin" in r["warning"]


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(harness, sid, **kw):
        seen["args"] = (harness, sid, kw)
        return {"ok": True}

    monkeypatch.setattr(g, "_rewind_apply_unlocked_core", fake)
    r = g._rewind_apply_unlocked("sx", n=3, turn_index=7, restore_files=False, truncate_history=False)
    assert r == {"ok": True}
    harness, sid, kw = seen["args"]
    assert harness is sys.modules[g.__name__] and sid == "sx"
    assert kw == {"n": 3, "turn_index": 7, "restore_files": False, "truncate_history": False}


def test_wrapper_defaults(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_rewind_apply_unlocked_core",
                        lambda harness, sid, **kw: seen.update(kw=kw, sid=sid) or {})
    g._rewind_apply_unlocked("s")
    assert seen["kw"] == {"n": 1, "turn_index": None, "restore_files": True, "truncate_history": True}
