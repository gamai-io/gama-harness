"""Offline characterization tests for gama_subagent_tools and harness wrappers."""
import os
import sys
import threading
import types

import pytest

import gama_subagent_tools as st
import gama_harness as g


class _CV:
    def __init__(self, v=""):
        self.v = v

    def get(self, default=None):
        return self.v

    def set(self, v):
        self.v = v


class _SyncThread:
    """Runs target synchronously on start()."""
    started = []

    def __init__(self, target=None, daemon=None, name=None, **kw):
        self.target, self.name = target, name

    def start(self):
        _SyncThread.started.append(self.name)
        self.target()


class _Thr:
    Thread = _SyncThread
    Lock = threading.Lock


def _ns(**kw):
    logs, events, notes, pushes, saves = [], [], [], [], []
    calls = []
    clock = {"t": 1000.0}
    tm = types.SimpleNamespace(time=lambda: clock["t"],
                               sleep=lambda s: clock.__setitem__("t", clock["t"] + s))

    def tool_subagent(task, **k):
        calls.append((task, k))
        return {"ok": True, "say": "done " + task, "steps": 3, "sub_sid": "sub-x"}

    d = dict(
        _BG_SUBS={}, _BG_SUBS_LOCK=threading.RLock(),
        _ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.RLock(),
        _BG_JOBS={}, _BG_LOCK=threading.RLock(),
        _PROCS={}, _PROCS_LOCK=threading.RLock(),
        _CUR_SID_V=_CV("parent"), _CUR_TOKEN_V=_CV("tok"), _CUR_USER_V=_CV("u"),
        _PLAN_MODE_V=_CV(""), _PROFILE_V=types.SimpleNamespace(val="prof"),
        _MISSING=object(), _SUBAGENT_BG_MAX=2, _SUBAGENT_MAX_DEPTH=1, _SUBAGENT_MAX_STEPS=20,
        _SUB_DEPTH=types.SimpleNamespace(d=0), _TOOLSPEC_TLS=types.SimpleNamespace(),
        _bg_subs_ensure_loaded=lambda: None, _bg_subs_notify=lambda *a, **k: notes.append(a),
        _bg_subs_save=lambda: saves.append(1),
        _external_profile=lambda: False, _model_override_get=lambda: None,
        _model_override_set=lambda m: None, _no_limit=lambda: False,
        _plan_mode_set=lambda m: None, _profile=lambda: "p", _push_notify_async=lambda *a, **k: pushes.append(a),
        _set_cur_sid=lambda s: None, _set_profile=lambda p: None,
        _superadmin=lambda sid: False, _threading=_Thr, _token_admin_ok=lambda: False,
        emit_event=lambda e: events.append(e), log=lambda m: logs.append(m),
        time=tm, tool_subagent=tool_subagent,
        _deadline_mark=lambda k: None, _stop_flag_set=lambda k: None,
        _nt_proc_state=lambda r: r.get("state", "running"),
        _stop_flagged=lambda s: False, job_list=lambda: {"jobs": []},
        stop_requested=lambda s: False, os=os,
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns._logs, ns._events, ns._notes, ns._pushes, ns._saves, ns._calls, ns._clock = (
        logs, events, notes, pushes, saves, calls, clock)
    return ns


@pytest.fixture(autouse=True)
def _reset():
    _SyncThread.started = []
    yield


# ---------------- tool_subagent_bg ----------------

def test_bg_requires_task():
    h = _ns()
    r = st.tool_subagent_bg(h, {})
    assert r == {"ok": False, "err": "task/prompt je obavezan"}
    assert st.tool_subagent_bg(h, "notadict")["ok"] is False


def test_bg_depth_guard():
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1))
    r = st.tool_subagent_bg(h, {"task": "x"})
    assert r["guard"] == "recursion" and r["ok"] is False
    # sub- sid implies depth>=1
    h = _ns(_CUR_SID_V=_CV("sub-1"))
    assert st.tool_subagent_bg(h, {"task": "x"})["guard"] == "recursion"


def test_bg_depth_superadmin_allows_two():
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1), _superadmin=lambda s: True)
    assert st.tool_subagent_bg(h, {"task": "x"})["ok"] is True
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1), _superadmin=lambda s: True, _external_profile=lambda: True)
    assert st.tool_subagent_bg(h, {"task": "x"})["guard"] == "recursion"


def test_bg_limit_queues_instead_of_busy():
    h = _ns()
    h._BG_SUBS.update({"a": {"status": "running"}, "b": {"status": "running"}, "c": {"status": "done"}})
    r = st.tool_subagent_bg(h, {"task": "x"})
    assert r["ok"] is True and r["status"] == "queued"
    assert r["id"] in h._BG_SUBS and r["queue_position"] == 1
    assert h._BG_SUBS[r["id"]]["status"] == "queued"
    assert h._calls == []


def test_bg_start_registers_and_completes():
    h = _ns()
    r = st.tool_subagent_bg(h, {"task": "do it", "prompt": "more", "description": "d", "max_steps": 99,
                                "persistent": True, "kind": "k", "agent": "ag"})
    assert r["ok"] and r["status"] == "running" and r["id"].startswith("bg_")
    assert r["id"] in r["hint"]
    assert _SyncThread.started == ["subagent-bg"]
    rec = h._BG_SUBS[r["id"]]
    assert rec["status"] == "done" and rec["ok"] is True
    assert rec["say"] == "done do it\n\nmore" and rec["steps"] == 3 and rec["sub_sid"] == "sub-x"
    assert rec["persistent"] is True and rec["parent_sid"] == "parent" and rec["description"] == "d"
    task, kw = h._calls[0]
    assert task == "do it\n\nmore"
    assert kw["max_steps"] == 20 and kw["_bg_id"] == r["id"] and kw["kind"] == "k" and kw["agent"] == "ag"
    assert kw["sandbox"] == "auto" and kw["isolation"] == "none"
    assert h._saves and h._notes and h._events[0]["type"] == "subagent_done" and h._pushes
    assert any("SUBAGENT_BG: done" in m for m in h._logs)


def test_bg_prompt_only_and_dup_prompt():
    h = _ns()
    st.tool_subagent_bg(h, {"prompt": "only"})
    assert h._calls[0][0] == "only"
    st.tool_subagent_bg(h, {"task": "abc def", "prompt": "abc"})
    assert h._calls[1][0] == "abc def"


def test_bg_ctx_and_model_propagation():
    seen = {}
    h = _ns(_model_override_get=lambda: "m1", _model_override_set=lambda m: seen.setdefault("model", m),
            _plan_mode_set=lambda m: seen.setdefault("plan", m))
    h._PLAN_MODE_V.v = "plan"
    st.tool_subagent_bg(h, {"task": "x"})
    assert seen == {"model": "m1", "plan": "plan"}


def test_bg_subagent_exception_and_nondict():
    h = _ns()

    def boom(*a, **k):
        raise RuntimeError("bad")
    h.tool_subagent = boom
    r = st.tool_subagent_bg(h, {"task": "x"})
    rec = h._BG_SUBS[r["id"]]
    assert rec["status"] == "done" and rec["ok"] is False and rec["err"] == "bad"
    h2 = _ns(tool_subagent=lambda *a, **k: "str")
    r = st.tool_subagent_bg(h2, {"task": "x"})
    assert h2._BG_SUBS[r["id"]]["err"] == "str"


def test_bg_cancelled_result():
    h = _ns(tool_subagent=lambda *a, **k: {"ok": False, "cancelled": True, "say": "s"})
    r = st.tool_subagent_bg(h, {"task": "x"})
    rec = h._BG_SUBS[r["id"]]
    assert rec["status"] == "cancelled" and rec["cancelled"] is True and rec["err"] == "cancelled"


def test_bg_precancelled_skips_runner():
    h = _ns()

    class T(_SyncThread):
        def start(self):
            for v in h._BG_SUBS.values():
                v["status"] = "cancelled"
            self.target()
    h._threading = types.SimpleNamespace(Thread=T)
    r = st.tool_subagent_bg(h, {"task": "x"})
    assert h._calls == []
    assert h._BG_SUBS[r["id"]]["status"] == "cancelled"


def test_bg_outer_exception():
    h = _ns(_bg_subs_ensure_loaded=lambda: (_ for _ in ()).throw(ValueError("nope")))
    r = st.tool_subagent_bg(h, {"task": "x"})
    assert r["ok"] is False and r["err"] == "subagent_bg: nope"


# ---------------- tool_subagent_batch ----------------

def test_batch_validation():
    h = _ns()
    assert "max 8" in st.tool_subagent_batch(h, {})["err"]
    assert st.tool_subagent_batch(h, {"tasks": []})["ok"] is False
    assert st.tool_subagent_batch(h, {"tasks": "x"})["ok"] is False


def test_batch_depth_guard():
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1))
    r = st.tool_subagent_batch(h, {"tasks": ["a"]})
    assert r["guard"] == "recursion" and "max depth 1" in r["err"]


def test_batch_parallel_results_and_shapes():
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": ["a", {"task": "b", "max_steps": 50, "sandbox": "x",
                                                    "isolation": "worktree", "tools_allow": ["r"],
                                                    "tools_deny": ["w"], "kind": "k", "agent": "ag",
                                                    "model": "m", "auto_merge": 1, "keep": 1, "repo": "/r"}, 7]})
    assert r["ok"] and r["count"] == 3 and r["requested"] == 3 and r["parallel"] is True
    assert [x["task"] for x in r["results"]] == ["a", "b", "7"]
    assert r["results"][0]["say"] == "done a" and r["results"][0]["sub_sid"] == "sub-x"
    assert "truncated" not in r
    kw = {t: k for t, k in h._calls}
    assert kw["a"]["max_steps"] == 12 and kw["a"]["tools_allow"] is None
    assert kw["b"]["max_steps"] == 12  # clamped to 12 by per-item rule
    assert kw["b"]["isolation"] == "worktree" and kw["b"]["sandbox"] == "x"
    assert kw["b"]["tools_allow"] == ["r"] and kw["b"]["tools_deny"] == ["w"]
    assert kw["b"]["auto_merge"] is True and kw["b"]["keep"] is True and kw["b"]["repo"] == "/r"
    assert kw["b"]["kind"] == "k" and kw["b"]["agent"] == "ag" and kw["b"]["model"] == "m"
    assert "_deadline_ts" in kw["a"]


def test_batch_queue_all_tasks_and_env(monkeypatch):
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": [str(i) for i in range(12)]})
    assert r["count"] == 12 and r["requested"] == 12
    assert r["queued"] == 4 and r["max_parallel"] == 8 and "truncated" not in r
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "3")
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": list("abcde")})
    assert r["count"] == 5 and r["max_parallel"] == 3 and r["queued"] == 2
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "999")
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": [str(i) for i in range(30)]})
    assert r["count"] == 30 and r["max_parallel"] == 16 and r["queued"] == 14
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_MAX", "junk")
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": [str(i) for i in range(30)]})
    assert r["count"] == 30 and r["max_parallel"] == 8
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_QUEUE_MAX", "10")
    h = _ns()
    r = st.tool_subagent_batch(h, {"tasks": [str(i) for i in range(12)]})
    assert r["count"] == 10 and r["truncated"] == 2 and r["max_tasks"] == 10


def test_batch_child_fanout_cap_and_depth():
    h = _ns(_CUR_SID_V=_CV("sub-9"), _SUBAGENT_MAX_DEPTH=3)
    r = st.tool_subagent_batch(h, {"tasks": ["a", "b", "c", "d"]})
    assert r["count"] == 4 and r["max_parallel"] == 2 and r["queued"] == 2
    assert "truncated" not in r


def test_batch_external_profile_blocks_deeper():
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1), _external_profile=lambda: True, _superadmin=lambda s: True)
    assert st.tool_subagent_batch(h, {"tasks": ["a"]})["guard"] == "recursion"
    h = _ns(_SUB_DEPTH=types.SimpleNamespace(d=1), _superadmin=lambda s: True)
    assert st.tool_subagent_batch(h, {"tasks": ["a"]})["ok"] is True


def test_batch_child_exception_and_all_fail():
    def boom(*a, **k):
        raise RuntimeError("kaput")
    h = _ns(tool_subagent=boom)
    r = st.tool_subagent_batch(h, {"tasks": ["a", "b"]})
    assert r["ok"] is False and all(x["err"] == "kaput" for x in r["results"])


def test_batch_timeout(monkeypatch):
    ev = threading.Event()

    def slow(task, **k):
        ev.wait(5)
        return {"ok": True}
    stopped = []
    h = _ns(tool_subagent=slow, _stop_flag_set=lambda k: stopped.append(k),
            _deadline_mark=lambda k: stopped.append(("d", k)))
    h._ACTIVE_SUBS["kid"] = {"status": "running", "parent_sid": "parent"}
    h._ACTIVE_SUBS["other"] = {"status": "running", "parent_sid": "zzz"}
    monkeypatch.setenv("GAMA_SUBAGENT_BATCH_TIMEOUT", "0.1")
    # real time needed for futures wait
    h.time = __import__("time")
    r = st.tool_subagent_batch(h, {"tasks": ["a", "b"]})
    ev.set()
    assert r["ok"] is False
    assert all(x["err"] == "timeout 0s" for x in r["results"])
    assert "kid" in stopped and ("d", "kid") in stopped and "other" not in stopped


# ---------------- subagent_wait_background ----------------

def test_wait_nothing_pending():
    h = _ns()
    r = st.subagent_wait_background(h, "sub-1", start_ts=1000.0)
    assert r["waited"] is False and r["pending"] == 0 and r["timed_out"] is False and r["items"] == []
    assert not any("WAIT_BG" in m for m in h._logs)


def test_wait_timeout_with_running_items_and_filtering(tmp_path):
    h = _ns()
    lg = tmp_path / "p.log"
    lg.write_text("x" * 300 + "TAIL")
    h._PROCS.update({
        1: {"sid": "sub-1", "t0": 1000.0, "state": "running", "cmd": "sleep", "log": str(lg)},
        2: {"sid": "sub-1", "t0": 1000.0, "state": "running", "persistent": True, "cmd": "srv"},
        3: {"sid": "other", "t0": 1000.0, "state": "running"},
        4: {"sid": "sub-1", "t0": 1.0, "state": "running"},
        5: {"sid": "sub-1", "t0": 1000.0, "state": "exited", "rc": 0, "cmd": "ls"},
    })
    h._BG_SUBS.update({
        "s1": {"parent_sid": "sub-1", "ts": 1000.0, "status": "queued", "say": "hi"},
        "s2": {"parent_sid": "sub-1", "ts": 1000.0, "status": "running", "persistent": True},
        "s3": {"parent_sid": "sub-1", "ts": 1000.0, "status": "done", "ok": True},
    })
    h._BG_JOBS["j1"] = {"sid": "sub-1", "ts": 1000.0, "state": "running"}
    h._BG_JOBS["j2"] = {"sid": "sub-1", "ts": 1000.0, "state": "done", "result": {"say": "r"}}
    h.job_list = lambda: {"jobs": [{"id": "j3", "sid": "sub-1", "status": "running"},
                                   {"id": "j1", "sid": "sub-1", "status": "running"}]}
    r = st.subagent_wait_background(h, "sub-1", start_ts=1000.0, timeout_s=1, poll_s=0.25)
    assert r["waited"] is True and r["timed_out"] is True
    assert r["pending"] == 1 + 1 + 2  # proc 1, sub s1, jobs j1 + j3
    assert r["waited_s"] >= 1
    kinds = [(i["kind"], i.get("id") or i.get("pid")) for i in r["items"]]
    assert ("process", 1) in kinds and ("process", 2) in kinds and ("process", 5) in kinds
    assert ("process", 3) not in kinds and ("process", 4) not in kinds
    persist = [i for i in r["items"] if i.get("pid") == 2][0]
    assert persist["status"] == "persistent_skipped" and persist["persistent"] is True
    p1 = [i for i in r["items"] if i.get("pid") == 1][0]
    assert p1["tail"].endswith("TAIL") and len(p1["tail"]) == 240
    assert {i["id"] for i in r["items"] if i["kind"] == "subagent"} == {"s1", "s2", "s3"}
    chats = {i["id"]: i for i in r["items"] if i["kind"] == "chat"}
    assert chats["j2"]["say"] == "r" and chats["j1"]["status"] == "running"
    assert any("SUBAGENT_WAIT_BG_V1" in m for m in h._logs)


def test_wait_completes_when_state_changes():
    h = _ns()
    h._PROCS[1] = {"sid": "s", "t0": 1000.0, "state": "running"}
    n = {"c": 0}
    orig_sleep = h.time.sleep

    def sleep(x):
        n["c"] += 1
        if n["c"] == 2:
            h._PROCS[1]["state"] = "exited"
        orig_sleep(x)
    h.time = types.SimpleNamespace(time=h.time.time, sleep=sleep)
    r = st.subagent_wait_background(h, "s", start_ts=1000.0, timeout_s=100, poll_s=0.5)
    assert r["waited"] is True and r["timed_out"] is False and r["pending"] == 0
    assert r["items"][0]["status"] == "exited"


def test_wait_stop_requested_breaks():
    h = _ns(stop_requested=lambda s: True)
    h._BG_SUBS["a"] = {"parent_sid": "s", "ts": 1000.0, "status": "starting"}
    r = st.subagent_wait_background(h, "s", start_ts=1000.0, timeout_s=100)
    assert r["waited"] is True and r["timed_out"] is True and r["waited_s"] == 0
    h = _ns(stop_requested=lambda s: False, _stop_flagged=lambda s: True)
    h._BG_SUBS["a"] = {"parent_sid": "s", "ts": 1000.0, "status": "running"}
    assert st.subagent_wait_background(h, "s", start_ts=1000.0, timeout_s=100)["timed_out"] is True


def test_wait_env_timeout_default(monkeypatch):
    monkeypatch.setenv("GAMA_SUBAGENT_WAIT_BG_S", "2")
    h = _ns()
    h._BG_SUBS["a"] = {"parent_sid": "s", "ts": 1000.0, "status": "running"}
    r = st.subagent_wait_background(h, "s", start_ts=1000.0, poll_s=1)
    assert r["timed_out"] is True and 2 <= r["waited_s"] < 4
    monkeypatch.setenv("GAMA_SUBAGENT_WAIT_BG_S", "bad")
    h = _ns()
    assert st.subagent_wait_background(h, "s")["waited"] is False
    # invalid explicit timeout falls back to 300 (no pending -> immediate)
    assert st.subagent_wait_background(h, "s", timeout_s="zz")["pending"] == 0


def test_wait_since_filter_uses_start_ts_minus_margin():
    h = _ns()
    h._BG_SUBS["old"] = {"parent_sid": "s", "ts": 900.0, "status": "running"}
    h._BG_SUBS["edge"] = {"parent_sid": "s", "ts": 999.96, "status": "running"}
    r = st.subagent_wait_background(h, "s", start_ts=1000.0, timeout_s=0)
    assert r["pending"] == 1 and [i["id"] for i in r["items"]] == ["edge"]


# ---------------- harness wrappers ----------------

def test_wrapper_bg_and_batch_forward(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "tool_subagent_bg_core", lambda mod, a: seen.append(("bg", mod, a)) or {"ok": 1})
    monkeypatch.setattr(g, "tool_subagent_batch_core", lambda mod, a: seen.append(("batch", mod, a)) or {"ok": 2})
    assert g.tool_subagent_bg({"task": "t"}) == {"ok": 1}
    assert g.tool_subagent_batch({"tasks": ["x"]}) == {"ok": 2}
    assert seen[0][1] is sys.modules[g.__name__] and seen[0][2] == {"task": "t"}
    assert seen[1][0] == "batch" and seen[1][1] is sys.modules[g.__name__]


def test_wrapper_wait_forwards_kwargs(monkeypatch):
    seen = []

    def fake(mod, sid, start_ts=None, timeout_s=None, poll_s=0.25):
        seen.append((mod, sid, start_ts, timeout_s, poll_s))
        return {"waited": False}
    monkeypatch.setattr(g, "_subagent_wait_background_core", fake)
    assert g._subagent_wait_background("sub-1", start_ts=5.0, timeout_s=7, poll_s=0.1) == {"waited": False}
    assert seen[-1] == (sys.modules[g.__name__], "sub-1", 5.0, 7, 0.1)
    g._subagent_wait_background("sub-2")
    assert seen[-1][1:] == ("sub-2", None, None, 0.25)


def test_wrappers_are_module_exports():
    assert g.tool_subagent_bg_core is st.tool_subagent_bg
    assert g.tool_subagent_batch_core is st.tool_subagent_batch
    assert g._subagent_wait_background_core is st.subagent_wait_background
