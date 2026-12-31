# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_session_ops (offline, fake harness)."""
import hashlib
import os
import re
import shutil
import sys
import threading
import time
import types
from collections import deque

import gama_harness as g
import gama_session_ops as so


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def msgs(n, prefix="m"):
    return [{"role": "user" if i % 2 == 0 else "assistant", "content": "%s%d" % (prefix, i)} for i in range(n)]


def make_compact_h(sessions=None, n_thr=40, tok_thr=10 ** 9, pressure=None, hist_tokens=0,
                   external=False, pubmem=None, meta=None, summary=("SUM", "fake"),
                   pressure_raises=False, persist_raises=False, summary_raises=False):
    calls = {"persist": 0, "events": [], "logs": [], "archive": []}
    h = types.SimpleNamespace()
    h.CONFIG = {"model": "m1"}
    h.HIST_MAX = 100
    h.SESSIONS = {k: deque(v, maxlen=100) for k, v in (sessions or {}).items()}
    h.SESSIONS_LOCK = threading.RLock()
    h.SESS_META = meta if meta is not None else {}
    h._PUBMEM = pubmem
    h._compact_active_work = lambda sid: {"subagents": [], "jobs": [], "processes": []}
    h._compact_after = lambda: n_thr
    h._compact_archive_add = lambda sid, old: calls["archive"].append((sid, list(old)))
    if summary_raises:
        def _st(old):
            raise RuntimeError("boom")
        h._compact_summary_text = _st
    else:
        h._compact_summary_text = lambda old: summary
    h._compact_tokens = lambda sid: tok_thr
    h._context_window = lambda model: 1000

    def pr(sid):
        if pressure_raises:
            raise RuntimeError("x")
        return dict(pressure or {})

    h._ctx_pressure = pr
    h._cwd_effective = lambda: "/proj"
    h._external_profile = lambda: external
    h._hard_facts = lambda sid: ""
    h._hist_tokens = lambda m: hist_tokens
    h._re = re
    h._sess_deque = lambda sid: h.SESSIONS.setdefault(str(sid or "default"), deque(maxlen=100))
    h._sess_model_get = lambda sid: "m1"
    h.deque = deque

    def persist():
        calls["persist"] += 1
        if persist_raises:
            raise RuntimeError("x")

    h._sess_persist = persist
    h._working_set = lambda sid: ""
    h.emit_event = lambda ev: calls["events"].append(ev)
    import json
    h.json = json
    h.log = lambda m: calls["logs"].append(m)
    h.os = os
    h.time = time
    return h, calls


# ---------------- sess_compact ----------------

def test_compact_below_thresholds_noop():
    h, c = make_compact_h({"s": msgs(30)})
    r = so.sess_compact(h, "s")
    assert r["ok"] and r["compacted"] is False and r["before"] == 30 == r["after"]
    assert r["window"] == 1000 and r["threshold"] == 10 ** 9
    assert c["persist"] == 0 and not c["events"]


def test_compact_over_count_compacts_and_keeps_last_20():
    h, c = make_compact_h({"s": msgs(45)})
    r = so.sess_compact(h, "s")
    assert r["compacted"] is True and r["before"] == 45 and r["after"] == 21 and r["removed"] == 25
    assert r["how"] == "fake"
    out = list(h.SESSIONS["s"])
    assert out[0]["role"] == "system" and out[0]["compact"] is True
    assert out[0]["content"].startswith("SAZETAK (auto-compact, 25 poruka):\nSUM")
    assert out[0]["compact_info"]["removed"] == 25
    assert [m["content"] for m in out[1:]] == ["m%d" % i for i in range(25, 45)]
    assert c["persist"] == 1
    assert c["events"][0]["type"] == "compaction" and c["events"][0]["removed"] == 25
    assert any("AUTO_COMPACT_V1" in m for m in c["logs"])
    assert c["archive"][0][0] == "s" and len(c["archive"][0][1]) == 25


def test_compact_token_threshold_triggers():
    h, _ = make_compact_h({"s": msgs(30)}, tok_thr=100, hist_tokens=500)
    r = so.sess_compact(h, "s")
    assert r["compacted"] is True and r["tokens_before"] == 500


def test_compact_pressure_pct_triggers_and_tokens_max():
    h, _ = make_compact_h({"s": msgs(30)}, pressure={"tokens": 900, "window": 1000, "pct": 90.0})
    r = so.sess_compact(h, "s")
    assert r["compacted"] is True and r["tokens_before"] == 900 and r["pct"] == 90.0


def test_compact_pressure_error_falls_back_to_window_calc():
    h, _ = make_compact_h({"s": msgs(30)}, hist_tokens=850, pressure_raises=True)
    r = so.sess_compact(h, "s")
    assert r["compacted"] is True and r["window"] == 1000 and r["pct"] == 85.0


def test_compact_too_few_messages_even_with_force():
    h, _ = make_compact_h({"s": msgs(21)})
    r = so.sess_compact(h, "s", force=True)
    assert r["compacted"] is False and r["reason"] == "too few messages to summarize"


def test_compact_force_bypasses_thresholds():
    h, _ = make_compact_h({"s": msgs(30)})
    assert so.sess_compact(h, "s")["compacted"] is False
    r = so.sess_compact(h, "s", force=True)
    assert r["compacted"] is True and r["after"] == 21


def test_compact_adds_facts_files_plan(tmp_path):
    f = tmp_path / "work.py"
    f.write_text("x")
    old = msgs(30)
    old[0]["content"] = "Marko Petrovic platio 100 EUR u %s" % f
    h, _ = make_compact_h({"s": old}, meta={"s": {"plan": "do plan"}})
    r = so.sess_compact(h, "s", force=True)
    assert r["compacted"]
    body = h.SESSIONS["s"][0]["content"]
    assert "CINJENICE (auto):" in body and "100 EUR" in body and "Marko Petrovic" in body
    assert "FAJLOVI NA KOJIMA SE RADILO" in body and "- " + str(f) in body
    assert "PLAN:\ndo plan" in body


def test_compact_workingset_hardfacts_included():
    h, _ = make_compact_h({"s": msgs(30)})
    h._working_set = lambda sid: "WS"
    h._hard_facts = lambda sid: "HF"
    so.sess_compact(h, "s", force=True)
    body = h.SESSIONS["s"][0]["content"]
    assert "RADNI SET:\nWS" in body and "TVRDI PODACI:\nHF" in body


def test_compact_helper_failures_tolerated():
    h, c = make_compact_h({"s": msgs(30)}, persist_raises=True)
    def boom(*a):
        raise RuntimeError("x")
    h._working_set = boom
    h._hard_facts = boom
    h._compact_active_work = boom
    h._compact_archive_add = boom
    h.emit_event = boom
    h.log = boom
    r = so.sess_compact(h, "s", force=True)
    assert r["compacted"] is True
    assert h.SESSIONS["s"][0]["compact_info"]["active"] == {"subagents": [], "jobs": [], "processes": []}


def test_compact_external_profile_writes_pubmem():
    calls = []
    pm = types.SimpleNamespace(write=lambda *a, **k: calls.append((a, k)))
    h, _ = make_compact_h({"s": msgs(30)}, external=True, pubmem=pm)
    so.sess_compact(h, "s", force=True)
    assert len(calls) == 1
    a, k = calls[0]
    assert a[0] == "lesson" and a[1].startswith("Compact summary [s]: SUM")
    assert k["scope"] == "project" and k["scope_id"] == "/proj" and k["key"] == "compact:s"


def test_compact_internal_profile_remembers(monkeypatch):
    got = []
    fake = types.ModuleType("gama_memory")
    fake.remember = lambda text, **k: got.append((text, k))
    monkeypatch.setitem(sys.modules, "gama_memory", fake)
    h, _ = make_compact_h({"s": msgs(30)})
    so.sess_compact(h, "s", force=True)
    assert got and got[0][0].startswith("Compact summary [s]") and got[0][1]["topic"] == "compact-summary"


def test_compact_preserves_messages_appended_concurrently():
    h, _ = make_compact_h({"s": msgs(30)})
    orig = h._compact_summary_text

    def summ(old):
        h.SESSIONS["s"].append({"role": "user", "content": "late"})
        return orig(old)

    h._compact_summary_text = summ
    r = so.sess_compact(h, "s", force=True)
    out = [m["content"] for m in h.SESSIONS["s"]]
    assert r["compacted"] and out[-1] == "late" and len(out) == 22


def test_compact_error_returns_not_ok():
    h, _ = make_compact_h({"s": msgs(30)}, summary_raises=True)
    r = so.sess_compact(h, "s", force=True)
    assert r["ok"] is False and r["err"].startswith("compact: boom")


def test_compact_empty_sid_default_key():
    h, _ = make_compact_h({"default": msgs(30)})
    r = so.sess_compact(h, "", force=True)
    assert r["compacted"] is True and h.SESSIONS["default"][0]["compact"] is True


# ---------------- undo_turn ----------------

def make_undo_h(ct_items=None, t0=100.0, owners=None, journal_items=None, max_bytes=8 * 1024 * 1024,
                fs_ok=lambda p, create=False: True, flush_raises=False, load_raises=False):
    calls = {"flush": 0, "logs": []}
    h = types.SimpleNamespace()
    h.SESS_OWNERS = dict(owners or {})
    h.SESS_OWNERS_LOCK = threading.Lock()
    h._EDIT_JOURNAL = types.SimpleNamespace(lock=threading.Lock(), items=list(journal_items or []))

    def flush():
        calls["flush"] += 1
        if flush_raises:
            raise RuntimeError("x")

    def load():
        if load_raises:
            raise RuntimeError("x")
        return list(ct_items or [])

    h._ct_index_flush = flush
    h._ct_index_load = load
    h._ct_max_bytes = lambda: max_bytes
    h._ct_shutil = shutil
    h._fs_ok = fs_ok
    h._rewind_cur_ts = lambda sid: t0
    h._sha256_file = sha
    h.hashlib = hashlib
    h.log = lambda m: calls["logs"].append(m)
    h.os = os
    h.time = time
    return h, calls


def test_undo_requires_sid():
    h, _ = make_undo_h()
    r = so.undo_turn(h, "")
    assert r["ok"] is False and "sid is required" in r["err"]


def test_undo_no_journal_no_owner():
    h, c = make_undo_h()
    r = so.undo_turn(h, "s")
    assert r["ok"] is False and "no changes" in r["err"] and c["flush"] == 1


def test_undo_owner_fallback_uses_unsided_items(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    bp = tmp_path / "before"
    bp.write_text("old")
    items = [{"sid": "", "owner": "O", "ts": 200.0, "files": [{"path": str(p), "before_path": str(bp)}]},
             {"sid": "", "owner": "other", "ts": 200.0, "files": [{"path": str(tmp_path / "z"), "before_path": str(bp)}]}]
    h, _ = make_undo_h(ct_items=items, owners={"s": {"h": "O"}})
    r = so.undo_turn(h, "s")
    assert r["ok"] and r["reverted"] == [str(p)] and p.read_text() == "old"


def test_undo_restores_from_before_path_and_makes_backup(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    bp = tmp_path / "before"
    bp.write_text("old")
    items = [{"sid": "s", "ts": 150.0, "files": [{"path": str(p), "before_path": str(bp), "after_sha": sha(str(p))}]}]
    h, c = make_undo_h(ct_items=items, flush_raises=True)
    r = so.undo_turn(h, "s")
    assert r["ok"] is True and r["reverted"] == [str(p)] and r["skipped"] == []
    assert p.read_text() == "old"
    assert r["undo_token"].startswith("ut_") and r["turn_ts"] == 100.0
    baks = [x for x in os.listdir(tmp_path) if ".bak_undoturn_" in x]
    assert len(baks) == 1 and (tmp_path / baks[0]).read_text() == "new"
    assert any("UNDO_TURN_V1" in m and "reverted=1" in m for m in c["logs"])


def test_undo_old_items_before_t0_ignored(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    items = [{"sid": "s", "ts": 50.0, "files": [{"path": str(p), "before_text": "old"}]}]
    h, _ = make_undo_h(ct_items=items)
    r = so.undo_turn(h, "s")
    assert r["ok"] is False and r["reverted"] == [] and p.read_text() == "new"


def test_undo_sha_mismatch_skipped_unless_force(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("edited later")
    q = tmp_path / "b.txt"
    q.write_text("edited later")
    files = [{"path": str(p), "before_text": "old", "after_sha": "deadbeef"},
             {"path": str(q), "before_text": "oldq", "after_sha": "deadbeef", "force": True}]
    h, _ = make_undo_h(ct_items=[{"sid": "s", "ts": 150.0, "files": files}])
    r = so.undo_turn(h, "s")
    assert r["reverted"] == [str(q)] and q.read_text() == "oldq" and p.read_text() == "edited later"
    assert r["skipped"][0]["path"] == str(p) and "sha" in r["skipped"][0]["reason"]


def test_undo_deletes_nothing_but_recreates_missing_file_with_dirs(tmp_path):
    p = tmp_path / "sub" / "dir" / "gone.txt"
    bp = tmp_path / "before"
    bp.write_text("restored")
    items = [{"sid": "s", "ts": 150.0, "files": [{"path": str(p), "before_path": str(bp)}]}]
    h, _ = make_undo_h(ct_items=items)
    r = so.undo_turn(h, "s")
    assert r["ok"] and p.read_text() == "restored"


def test_undo_skip_reasons(tmp_path):
    bp = tmp_path / "before"
    bp.write_text("x" * 10)
    files = [
        {"path": str(tmp_path / "toobig"), "too_big": True},
        {"path": str(tmp_path / "nobefore")},
        {"path": str(tmp_path / "missingbp"), "before_path": str(tmp_path / "nope")},
        {"path": str(tmp_path / "sizebig"), "before_path": str(bp), "size_before": 999},
        {"path": str(tmp_path / "bpbig"), "before_path": str(bp)},
        {"path": "", "before_text": "x"},
        "notadict",
    ]
    h, _ = make_undo_h(ct_items=[{"sid": "s", "ts": 150.0, "files": files}], max_bytes=5)
    r = so.undo_turn(h, "s")
    reasons = {os.path.basename(x["path"]): x["reason"] for x in r["skipped"]}
    assert "prevelik" in reasons["toobig"] and "nema snimka" in reasons["nobefore"]
    assert "ne postoji" in reasons["missingbp"] and "prevelik" in reasons["sizebig"]
    assert "prevelik" in reasons["bpbig"]
    assert r["ok"] is False and r["reverted"] == [] and len(r["skipped"]) == 5


def test_undo_max_bytes_param_and_invalid_fallback(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    f = {"path": str(p), "before_text": "old", "size_before": 2 * 1024 * 1024}
    items = [{"sid": "s", "ts": 150.0, "files": [f]}]
    h, _ = make_undo_h(ct_items=items)
    r = so.undo_turn(h, "s", max_bytes=1024 * 1024)
    assert r["reverted"] == [] and "(>1 MB)" in r["skipped"][0]["reason"]
    r = so.undo_turn(h, "s", max_bytes="junk")  # falls back to 8 MB
    assert r["reverted"] == [str(p)]


def test_undo_max_bytes_default_from_ct_max_bytes(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    items = [{"sid": "s", "ts": 150.0, "files": [{"path": str(p), "before_text": "old", "size_before": 100}]}]
    h, _ = make_undo_h(ct_items=items, max_bytes=50)
    r = so.undo_turn(h, "s")
    assert r["reverted"] == [] and "prevelik" in r["skipped"][0]["reason"]


def test_undo_fs_check_denied(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    items = [{"sid": "s", "ts": 150.0, "files": [{"path": str(p), "before_text": "old"}]}]
    h, _ = make_undo_h(ct_items=items, fs_ok=lambda p, create=False: False)
    r = so.undo_turn(h, "s")
    assert r["skipped"] == [{"path": str(p), "reason": "putanja nije dozvoljena"}] and p.read_text() == "new"


def test_undo_per_file_exception_recorded(tmp_path):
    def bad(p, create=False):
        raise OSError("disk exploded")
    items = [{"sid": "s", "ts": 150.0, "files": [{"path": str(tmp_path / "a"), "before_text": "o"}]}]
    h, _ = make_undo_h(ct_items=items, fs_ok=bad)
    r = so.undo_turn(h, "s")
    assert r["ok"] is False and "greska: disk exploded" in r["skipped"][0]["reason"]


def test_undo_most_recent_change_wins_per_path(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("v2")
    items = [{"sid": "s", "ts": 110.0, "files": [{"path": str(p), "before_text": "v0"}]},
             {"sid": "s", "ts": 120.0, "files": [{"path": str(p), "before_text": "v1"}]}]
    h, _ = make_undo_h(ct_items=items)
    r = so.undo_turn(h, "s")
    assert r["reverted"] == [str(p)] and p.read_text() == "v1"


def test_undo_edit_journal_restored_and_cleared(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("after")
    other = {"sid": "other", "ts": 150.0, "path": str(tmp_path / "o"), "before": "b", "after": "a"}
    mine = {"sid": "s", "ts": 150.0, "path": str(p), "before": "before", "after": "after"}
    h, _ = make_undo_h(journal_items=[mine, other], owners={"s": {"h": "O"}})
    r = so.undo_turn(h, "s")
    assert r["ok"] and p.read_text() == "before"
    assert h._EDIT_JOURNAL.items == [other]


def test_undo_journal_sha_mismatch_skipped(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("changed")
    mine = {"sid": "s", "ts": 150.0, "path": str(p), "before": "before", "after": "after"}
    h, _ = make_undo_h(journal_items=[mine], owners={"s": {"h": "O"}})
    r = so.undo_turn(h, "s")
    assert r["ok"] is False and "sha" in r["skipped"][0]["reason"] and p.read_text() == "changed"


def test_undo_index_load_error_treated_as_empty():
    h, _ = make_undo_h(load_raises=True)
    r = so.undo_turn(h, "s")
    assert r["ok"] is False and "no changes" in r["err"]


def test_undo_log_failure_tolerated(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("new")
    h, _ = make_undo_h(ct_items=[{"sid": "s", "ts": 150.0, "files": [{"path": str(p), "before_text": "old"}]}])
    def boom(m):
        raise RuntimeError("x")
    h.log = boom
    assert so.undo_turn(h, "s")["ok"] is True


# ---------------- live seams + wrappers ----------------

def test_live_seam_uses_harness_attrs_at_call_time(monkeypatch):
    h, _ = make_compact_h({"s": msgs(30)})
    h._compact_after = lambda: 5
    assert so.sess_compact(h, "s")["compacted"] is True
    h2, _ = make_compact_h({"s": msgs(30)})
    h2._compact_after = lambda: 500
    assert so.sess_compact(h2, "s")["compacted"] is False


def test_wrapper_sess_compact_forwards_force_and_module(monkeypatch):
    seen = {}

    def fake(harness, sid, force=False):
        seen.update(harness=harness, sid=sid, force=force)
        return {"ok": True}

    monkeypatch.setattr(g, "_sess_compact_core", fake)
    assert g._sess_compact("sid1", force=True) == {"ok": True}
    assert seen == {"harness": sys.modules[g.__name__], "sid": "sid1", "force": True}
    g._sess_compact("sid2")
    assert seen["force"] is False and seen["sid"] == "sid2"


def test_wrapper_undo_turn_forwards_max_bytes(monkeypatch):
    seen = {}

    def fake(harness, sid, max_bytes=None):
        seen.update(harness=harness, sid=sid, max_bytes=max_bytes)
        return {"ok": False}

    monkeypatch.setattr(g, "_undo_turn_core", fake)
    g._undo_turn("s9", max_bytes=123)
    assert seen == {"harness": sys.modules[g.__name__], "sid": "s9", "max_bytes": 123}
    g._undo_turn("s9")
    assert seen["max_bytes"] is None


def test_wrappers_bind_extracted_functions():
    assert g._sess_compact_core is so.sess_compact
    assert g._undo_turn_core is so.undo_turn
