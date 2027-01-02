"""Batch 188 offline tests: durable bg queue (queue_spec), resume_queued_bg, restart recovery."""
import json
import os
import sys
import threading
import time as _time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from gama_core.agent import subagent_tools as st
from gama_core.runtime import bg_subs_ensure_loaded as bel
from gama_core.runtime import bg_subs_save as bsv
from gama_core.tools import tool_subagent_status as tss

TOKEN = "SECRET-TOKEN-188"


class _CV:
    def __init__(self, v=""):
        self.v = v

    def get(self, default=None):
        return self.v

    def set(self, v):
        self.v = v


class _Gate:
    """tool_subagent stub: blocks per task until released."""

    def __init__(self):
        self.events = {}
        self.started = []
        self.lock = threading.Lock()

    def ev(self, task):
        with self.lock:
            return self.events.setdefault(task, threading.Event())

    def __call__(self, task, **k):
        with self.lock:
            self.started.append(task)
        self.ev(task).wait(3.0)
        return {"ok": True, "say": "r:" + task, "steps": 1, "sub_sid": "sub-" + task}

    def release_all(self, *tasks):
        for t in tasks:
            self.ev(t).set()


def _wait(cond, timeout=3.0):
    end = _time.time() + timeout
    while _time.time() < end:
        if cond():
            return True
        _time.sleep(0.005)
    return bool(cond())


def _bns(tool_subagent, **kw):
    d = dict(
        _BG_SUBS={}, _BG_SUBS_LOCK=threading.RLock(),
        _ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.RLock(),
        _CUR_SID_V=_CV("parent"), _CUR_TOKEN_V=_CV(TOKEN), _CUR_USER_V=_CV("u"),
        _PLAN_MODE_V=_CV(""), _PROFILE_V=types.SimpleNamespace(val="prof"),
        _MISSING=object(), _SUBAGENT_BG_MAX=1, _SUBAGENT_MAX_DEPTH=1, _SUBAGENT_MAX_STEPS=20,
        _SUB_DEPTH=types.SimpleNamespace(d=0), _TOOLSPEC_TLS=types.SimpleNamespace(),
        _bg_subs_ensure_loaded=lambda: None, _bg_subs_notify=lambda *a, **k: None,
        _bg_subs_save=lambda: None, _external_profile=lambda: False,
        _model_override_get=lambda: None, _model_override_set=lambda m: None,
        _no_limit=lambda: False, _plan_mode_set=lambda m: None, _profile=lambda: "p",
        _push_notify_async=lambda *a, **k: None, _set_cur_sid=lambda s: None,
        _set_profile=lambda p: None, _superadmin=lambda s: False, _threading=threading,
        _token_admin_ok=lambda: False, emit_event=lambda e: None, log=lambda m: None,
        time=_time, tool_subagent=tool_subagent,
        _deadline_mark=lambda k: None, _stop_flag_set=lambda k: None, os=os,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


@pytest.fixture(autouse=True)
def _clear_queue():
    st._BG_QUEUE.clear()
    yield
    st._BG_QUEUE.clear()


def _queue_one(h, running="a", queued="b", **extra):
    r1 = st.tool_subagent_bg(h, {"task": running})
    assert r1["status"] == "running"
    args = {"task": queued}
    args.update(extra)
    r2 = st.tool_subagent_bg(h, args)
    assert r2["status"] == "queued"
    return r1["id"], r2["id"]


def _secret_keys(obj, found=None):
    found = [] if found is None else found
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if "tok" in kl or "secret" in kl or "passw" in kl or "api_key" in kl:
                found.append(k)
            _secret_keys(v, found)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _secret_keys(v, found)
    return found


# ---------------- queued record / queue_spec ----------------
def test_queued_record_stores_sanitized_queue_spec():
    gate = _Gate()
    h = _bns(gate)
    try:
        _rid, qid = _queue_one(h, description="desc b", max_steps=3,
                               tools_allow=["read_file"], persistent=True)
        rec = h._BG_SUBS[qid]
        assert rec["status"] == "queued" and rec["resumable"] is True
        spec = rec["queue_spec"]
        assert spec["task"] == "b" and spec["description"] == "desc b"
        assert spec["parent_sid"] == "parent"
        assert spec["tools_allow"] == ["read_file"]
        assert spec["persistent"] is True
        assert _secret_keys(spec) == []
        blob = json.dumps(rec, default=str)
        assert TOKEN not in blob
        assert "parent_tok" not in blob
        # in-memory queue payload keeps the token (never persisted)
        assert st._BG_QUEUE[qid]["parent_tok"] == TOKEN
    finally:
        gate.release_all("a", "b")


def test_make_queue_spec_drops_secret_keys():
    payload = {"task": "t", "desc": "d", "max_steps": 2, "parent_sid": "p",
               "tools_allow": ["x", {"api_key": "k", "ok": 1}],
               "parent_spec": {"token": "zzz", "name": "n", "nested": {"password": "pw", "a": 1}},
               "parent_tok": TOKEN, "token": TOKEN}
    spec = st._make_queue_spec(payload, 123.0, missing=object())
    assert spec["task"] == "t" and spec["parent_sid"] == "p"
    assert _secret_keys(spec) == []
    blob = json.dumps(spec)
    assert "zzz" not in blob and TOKEN not in blob and "pw" not in blob


def test_queue_spec_removed_when_drained_to_running():
    gate = _Gate()
    h = _bns(gate)
    try:
        _rid, qid = _queue_one(h)
        gate.release_all("a")
        assert _wait(lambda: "b" in gate.started)
        assert _wait(lambda: "queue_spec" not in h._BG_SUBS[qid])
        assert h._BG_SUBS[qid]["status"] in ("running", "done")
        assert "resumable" not in h._BG_SUBS[qid]
    finally:
        gate.release_all("a", "b")


# ---------------- resume_queued_bg ----------------
def _restart_record(sid="parent", task="job", seq=1, **over):
    spec = {"task": task, "description": "d", "max_steps": 2, "sandbox": "auto",
            "isolation": "none", "kind": "", "agent": "", "auto_merge": False,
            "keep": False, "persistent": False, "parent_sid": sid, "queued_ts": 1.0,
            "tools_allow": None, "tools_deny": None, "model_arg": None, "repo": None}
    rec = {"id": "bg_old_" + task, "task": task, "description": "d", "status": "queued",
           "ts": float(seq), "queued_ts": float(seq), "queue_seq": seq,
           "parent_sid": sid, "queue_spec": spec, "resumable": True}
    rec.update(over)
    return rec


def test_resume_requires_token_and_sid():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    rec = _restart_record()
    h._BG_SUBS[rec["id"]] = rec
    h._CUR_TOKEN_V.set("")
    r = st.resume_queued_bg(h)
    assert r["resumed"] == []
    assert {"id": rec["id"], "reason": "no_token"} in r["skipped"]
    assert h._BG_SUBS[rec["id"]]["status"] == "queued"
    h._CUR_TOKEN_V.set(TOKEN)
    h._CUR_SID_V.set("")
    r = st.resume_queued_bg(h)
    assert r["resumed"] == [] and {"id": rec["id"], "reason": "no_sid"} in r["skipped"]
    assert gate.started == []


def test_resume_skips_parent_sid_mismatch():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    rec = _restart_record(sid="other")
    h._BG_SUBS[rec["id"]] = rec
    r = st.resume_queued_bg(h)
    assert r["resumed"] == []
    assert {"id": rec["id"], "reason": "parent_mismatch"} in r["skipped"]
    assert h._BG_SUBS[rec["id"]]["status"] == "queued"
    assert "queue_spec" in h._BG_SUBS[rec["id"]]
    assert gate.started == []


def test_resume_launches_same_id_and_completes():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    rec = _restart_record(task="job")
    h._BG_SUBS[rec["id"]] = rec
    try:
        r = st.resume_queued_bg(h)
        assert r["ok"] is True and r["resumed"] == [rec["id"]] and r["total_queued"] == 1
        cur = h._BG_SUBS[rec["id"]]
        assert cur["status"] in ("running", "done")
        assert "queue_spec" not in cur and "resumable" not in cur
        assert _wait(lambda: gate.started == ["job"])
        gate.release_all("job")
        assert _wait(lambda: h._BG_SUBS[rec["id"]]["status"] == "done")
        assert h._BG_SUBS[rec["id"]]["ok"] is True
    finally:
        gate.release_all("job")


def test_resume_respects_limit():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=5)
    recs = [_restart_record(task="j%d" % i, seq=i + 1) for i in range(3)]
    for r_ in recs:
        h._BG_SUBS[r_["id"]] = r_
    try:
        r = st.resume_queued_bg(h, limit=1)
        assert r["resumed"] == [recs[0]["id"]]
        assert sum(1 for s in r["skipped"] if s["reason"] == "limit") == 2
        assert h._BG_SUBS[recs[1]["id"]]["status"] == "queued"
        assert h._BG_SUBS[recs[2]["id"]]["status"] == "queued"
    finally:
        gate.release_all("j0", "j1", "j2")


def test_resume_respects_bg_max_running():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=1)
    h._BG_SUBS["run"] = {"id": "run", "status": "running", "ts": 1.0, "parent_sid": "parent"}
    q = _restart_record(task="late")
    h._BG_SUBS[q["id"]] = q
    r = st.resume_queued_bg(h)
    assert r["resumed"] == []
    assert {"id": q["id"], "reason": "max_running"} in r["skipped"]
    assert h._BG_SUBS[q["id"]]["status"] == "queued"
    assert q["id"] in st._BG_QUEUE
    assert gate.started == []


def test_resume_skips_record_without_queue_spec_or_task():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=3)
    a = _restart_record(task="x")
    a.pop("queue_spec")
    b = _restart_record(task="y", seq=2)
    b["queue_spec"]["task"] = "   "
    h._BG_SUBS[a["id"]] = a
    h._BG_SUBS[b["id"]] = b
    r = st.resume_queued_bg(h)
    assert r["resumed"] == [] and r["total_queued"] == 1
    assert {"id": b["id"], "reason": "missing_task"} in r["skipped"]
    assert gate.started == []


def test_resume_explicit_sid_token_args():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    h._CUR_SID_V.set("")
    h._CUR_TOKEN_V.set("")
    rec = _restart_record(sid="explicit", task="ex")
    h._BG_SUBS[rec["id"]] = rec
    try:
        r = st.resume_queued_bg(h, sid="explicit", token="tk")
        assert r["resumed"] == [rec["id"]]
        assert _wait(lambda: gate.started == ["ex"])
    finally:
        gate.release_all("ex")


def test_tool_subagent_bg_resume_action():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    rec = _restart_record(task="viabg")
    h._BG_SUBS[rec["id"]] = rec
    try:
        r = st.tool_subagent_bg(h, {"action": "resume"})
        assert r["resumed"] == [rec["id"]]
        assert _wait(lambda: "viabg" in gate.started)
    finally:
        gate.release_all("viabg")
    h2 = _bns(_Gate(), _SUBAGENT_BG_MAX=2)
    r2 = st.tool_subagent_bg(h2, {"resume": True})
    assert r2["ok"] is True and r2["resumed"] == [] and r2["total_queued"] == 0


def test_resume_strict_parent_match_blocks_admin_and_empty_parent():
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2, _superadmin=lambda sid: True)
    recs = [_restart_record(sid="other", task="other"),
            _restart_record(sid="", task="empty", seq=2)]
    for rec in recs:
        h._BG_SUBS[rec["id"]] = rec
    r = st.resume_queued_bg(h)
    assert r["resumed"] == []
    reasons = {s["id"]: s["reason"] for s in r["skipped"]}
    for rec in recs:
        assert reasons[rec["id"]] == "parent_mismatch"
        assert h._BG_SUBS[rec["id"]]["status"] == "queued"
    assert gate.started == []


def test_resume_skips_record_cancelled_between_snapshot_and_lock(monkeypatch):
    gate = _Gate()
    h = _bns(gate, _SUBAGENT_BG_MAX=2)
    rec = _restart_record(task="race")
    h._BG_SUBS[rec["id"]] = rec
    orig = st._resume_payload

    def _flip(*a, **k):
        h._BG_SUBS[rec["id"]]["status"] = "cancelled"
        return orig(*a, **k)

    monkeypatch.setattr(st, "_resume_payload", _flip)
    r = st.resume_queued_bg(h)
    assert r["resumed"] == []
    assert {"id": rec["id"], "reason": "not_queued"} in r["skipped"]
    assert h._BG_SUBS[rec["id"]]["status"] == "cancelled"
    assert gate.started == []
    gate.release_all("race")


def test_make_queue_spec_preserves_long_tools_lists():
    names = ["tool_%03d" % i for i in range(120)]
    spec = st._make_queue_spec({"task": "t", "tools_deny": ",".join(names)},
                               1.0, missing=object())
    assert spec["tools_deny"] == names
    spec2 = st._make_queue_spec({"task": "t", "tools_allow": names},
                                1.0, missing=object())
    assert spec2["tools_allow"] == names


# ---------------- bg_subs_ensure_loaded ----------------
def _loaded_h(tmp_path, records, name="bg_subs.json"):
    f = tmp_path / name
    f.write_text(json.dumps({r["id"]: r for r in records}), encoding="utf-8")
    notes = []
    h = types.SimpleNamespace(
        _BG_SUBS={}, _BG_SUBS_FILE=str(f), _BG_SUBS_LOADED=[False],
        _BG_SUBS_LOCK=threading.RLock(), _BG_SUBS_SAVE_LOCK=threading.Lock(),
        _threading=threading, json=json, os=os)
    h._bg_subs_notify = lambda psid, bid, r: notes.append((psid, bid))
    h._bg_subs_save = lambda: bsv._bg_subs_save(h)
    h.notes = notes
    return h


def test_ensure_loaded_classifies_records(tmp_path):
    keep = _restart_record(task="keep")
    run = {"id": "r1", "status": "running", "ts": 2.0, "parent_sid": "parent"}
    start = {"id": "r2", "status": "starting", "ts": 3.0, "parent_sid": "parent"}
    legacy = {"id": "l1", "status": "queued", "ts": 4.0, "parent_sid": "parent", "task": "old"}
    badspec = _restart_record(task="bad", seq=5)
    badspec["queue_spec"] = {}
    done = {"id": "d1", "status": "done", "ok": True, "ts": 6.0}
    h = _loaded_h(tmp_path, [keep, run, start, legacy, badspec, done])
    bel._bg_subs_ensure_loaded(h)
    S = h._BG_SUBS
    assert S[keep["id"]]["status"] == "queued" and S[keep["id"]]["resumable"] is True
    assert S[keep["id"]]["interrupted"] is False
    assert S[keep["id"]]["queue_spec"]["task"] == "keep"
    for i in ("r1", "r2", "l1", badspec["id"]):
        assert S[i]["status"] == "interrupted" and S[i]["interrupted"] is True
        assert S[i]["ok"] is False
    assert S["d1"]["status"] == "done"
    assert h._BG_SUBS_LOADED[0] is True
    notified = {b for _p, b in h.notes}
    assert {"r1", "r2", "l1", badspec["id"]} <= notified
    assert keep["id"] not in notified


def test_ensure_loaded_strips_secret_keys_from_persisted_spec(tmp_path):
    rec = _restart_record(task="dirty")
    rec["queue_spec"]["parent_tok"] = TOKEN
    rec["queue_spec"]["api_key"] = "abc"
    rec["queue_spec"]["parent_spec"] = {"token": "t", "keep": 1}
    h = _loaded_h(tmp_path, [rec])
    bel._bg_subs_ensure_loaded(h)
    spec = h._BG_SUBS[rec["id"]]["queue_spec"]
    assert _secret_keys(spec) == []
    assert spec["parent_spec"] == {"keep": 1}
    assert spec["task"] == "dirty"


def test_ensure_loaded_is_idempotent(tmp_path):
    rec = _restart_record()
    h = _loaded_h(tmp_path, [rec])
    bel._bg_subs_ensure_loaded(h)
    h._BG_SUBS[rec["id"]]["status"] = "done"
    bel._bg_subs_ensure_loaded(h)
    assert h._BG_SUBS[rec["id"]]["status"] == "done"


def test_persisted_file_has_no_token_keys_and_roundtrips(tmp_path):
    gate = _Gate()
    f = tmp_path / "saved.json"
    h = _bns(gate)
    h._BG_SUBS_FILE = str(f)
    h._BG_SUBS_SAVE_LOCK = threading.Lock()
    h.json = json
    h._bg_subs_save = lambda: bsv._bg_subs_save(h)
    try:
        rid, qid = _queue_one(h)
        assert f.is_file()
        raw = f.read_text(encoding="utf-8")
        assert TOKEN not in raw
        data = json.loads(raw)
        assert "parent_tok" not in raw
        assert _secret_keys(data) == []
        assert data[qid]["status"] == "queued" and data[qid]["queue_spec"]["task"] == "b"
        # simulate restart
        h2 = _loaded_h(tmp_path, list(data.values()), name="copy.json")
        bel._bg_subs_ensure_loaded(h2)
        assert h2._BG_SUBS[qid]["status"] == "queued" and h2._BG_SUBS[qid]["resumable"] is True
        assert h2._BG_SUBS[rid]["status"] == "interrupted"
    finally:
        gate.release_all("a", "b")


# ---------------- tool_subagent_status ----------------
def _status_h(tool_subagent=None):
    h = _bns(tool_subagent or _Gate(), _SUBAGENT_BG_MAX=2)
    h._subagent_hist_list = lambda *a, **k: []
    return h


def test_status_resume_flag_invokes_resume():
    h = _status_h()
    calls = []

    def fake(hh, limit=None):
        calls.append((hh, limit))
        return {"ok": True, "resumed": ["x"], "skipped": [], "total_queued": 1}

    h.resume_queued_bg = fake
    r = tss.tool_subagent_status(h, {"resume": True, "limit": 3})
    assert r["resumed"] == ["x"] and calls == [(h, 3)]
    calls.clear()
    r = tss.tool_subagent_status(h, {"action": "resume"})
    assert r["resumed"] == ["x"] and calls == [(h, None)]


def test_status_resume_falls_back_to_real_function():
    gate = _Gate()
    h = _status_h(gate)
    rec = _restart_record(task="viastatus")
    h._BG_SUBS[rec["id"]] = rec
    try:
        r = tss.tool_subagent_status(h, {"resume": True})
        assert r["resumed"] == [rec["id"]]
        assert _wait(lambda: "viastatus" in gate.started)
    finally:
        gate.release_all("viastatus")
