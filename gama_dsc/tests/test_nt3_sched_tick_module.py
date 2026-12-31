"""Offline characterization tests for gama_nt3_sched_tick.nt3_sched_tick and the harness wrapper."""
import copy
import fcntl
import os as _real_os
import sys
import threading
import types

import pytest

sys.path.insert(0, _real_os.path.dirname(_real_os.path.dirname(_real_os.path.dirname(_real_os.path.abspath(__file__)))))

import gama_nt3_sched_tick  # noqa: E402
from gama_nt3_sched_tick import nt3_sched_tick  # noqa: E402

NOW = 10000.0
SCHED = "SCHED_KEY"


class FakeTime:
    def __init__(self, now=NOW):
        self.now = now

    def time(self):
        return self.now


class FakeMgr:
    def __init__(self, events=None, raises=False):
        self.events = events
        self.raises = raises
        self.drained = 0

    def drain_notifications(self):
        self.drained += 1
        if self.raises:
            raise RuntimeError("boom")
        return self.events


def make(tmp_path, jobs, mcpm=None, sentinel=None, exec_result=(True, "out", 5), match=None):
    store = {SCHED: {"jobs": copy.deepcopy(jobs)}}
    saves = []
    logs = []
    execs = []
    sentinel = sentinel if sentinel is not None else object()
    t = FakeTime()

    def load(path, default):
        assert path == SCHED
        return copy.deepcopy(store[SCHED]) if store.get(SCHED) is not None else default

    def save(path, d):
        saves.append(copy.deepcopy(d))
        store[SCHED] = copy.deepcopy(d)

    def exec_job(j):
        execs.append(copy.deepcopy(j))
        r = exec_result(j) if callable(exec_result) else exec_result
        t.now += 1
        return r

    h = types.SimpleNamespace(
        WORKDIR=str(tmp_path),
        _MCPM=mcpm if mcpm is not None else [],
        _MCPM_SENTINEL=sentinel,
        _NT3_SCHED=SCHED,
        _NT3_SCHED_ACTIVE=set(),
        _NT3_SCHED_ACTIVE_LOCK=threading.Lock(),
        _NT3_SCHED_LOCK=threading.RLock(),
        _cron_next=lambda expr, now: 7777.0,
        _nt3_load=load,
        _nt3_save=save,
        _nt3_sched_event_match=match or (lambda spec, ev: spec == ev),
        _nt3_sched_exec_job=exec_job,
        _nt3_sched_log=lambda m: logs.append(m),
        os=_real_os,
        time=t,
    )
    h.store, h.saves, h.logs, h.execs = store, saves, logs, execs
    return h


def jobs_of(h):
    return h.store[SCHED]["jobs"]


# ---- lock ----

def test_busy_lock_returns_error(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}})
    holder = open(_real_os.path.join(str(tmp_path), "_sched.lock"), "w")
    fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        r = nt3_sched_tick(h)
    finally:
        holder.close()
    assert r == {"ok": False, "err": "scheduler busy (another instance is running)"}
    assert h.execs == [] and h.saves == []


def test_bad_workdir_returns_busy(tmp_path):
    h = make(tmp_path, {})
    h.WORKDIR = str(tmp_path / "missing_dir")
    r = nt3_sched_tick(h)
    assert r["ok"] is False and "busy" in r["err"]


def test_lock_file_created(tmp_path):
    h = make(tmp_path, {})
    assert nt3_sched_tick(h) is None
    assert (tmp_path / "_sched.lock").exists()


# ---- due / not due ----

def test_no_jobs_returns_none_no_save(tmp_path):
    h = make(tmp_path, {})
    assert nt3_sched_tick(h) is None
    assert h.saves == [] and h.execs == []


def test_non_dict_jobs_treated_empty(tmp_path):
    h = make(tmp_path, {})
    h.store[SCHED] = {"jobs": ["x"]}
    assert nt3_sched_tick(h) is None
    assert h.execs == []


def test_not_due_future(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": NOW + 100, "every_s": 60}})
    nt3_sched_tick(h)
    assert h.execs == [] and h.saves == []


def test_due_every_s_runs_and_reschedules(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": NOW - 1, "every_s": 120}})
    r = nt3_sched_tick(h)
    assert r is None
    assert len(h.execs) == 1
    assert h.execs[0]["status"] == "running" and h.execs[0]["run_started"] == NOW
    assert h.execs[0]["next_ts"] == NOW + 120
    assert len(h.saves) == 2
    j = jobs_of(h)["a"]
    assert j["status"] == "active"
    assert j["last_ok"] is True and j["last_out"] == "out" and j["run_count"] == 1
    assert j["history"][0]["manual"] is False and j["history"][0]["ms"] == 5
    assert j["next_ts"] == NOW + 120


def test_every_s_min_60(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "every_s": 5}})
    nt3_sched_tick(h)
    assert h.execs[0]["next_ts"] == NOW + 60


def test_missing_next_ts_is_due(tmp_path):
    h = make(tmp_path, {"a": {"name": "a"}})
    nt3_sched_tick(h)
    assert len(h.execs) == 1 and h.execs[0]["next_ts"] == NOW + 60


def test_bad_next_ts_is_due(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": "zz"}})
    nt3_sched_tick(h)
    assert len(h.execs) == 1


def test_cron_next_used(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "cron": "* * * * *"}})
    nt3_sched_tick(h)
    assert h.execs[0]["next_ts"] == 7777.0


def test_cron_next_none_falls_back_hour(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "cron": "bad"}})
    h._cron_next = lambda e, n: None
    nt3_sched_tick(h)
    assert h.execs[0]["next_ts"] == NOW + 3600


def test_once_job_marked_done(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "once": True, "next_ts_keep": 1}})
    nt3_sched_tick(h)
    assert h.execs[0]["next_ts"] == 0  # unchanged for once
    j = jobs_of(h)["a"]
    assert j["status"] == "done" and j["enabled"] is False
    assert j["next_ts"] == 0.0 and "done_at" in j
    assert h.logs == ["SCHED_ONESHOT_V1: a done ok=True"]


@pytest.mark.parametrize("job", [
    {"name": "a", "enabled": False, "next_ts": 0},
    {"name": "a", "status": "done", "next_ts": 0},
    {"name": "a", "status": "CANCELLED", "next_ts": 0},
    {"name": "a", "status": "running", "run_started": NOW - 10, "next_ts": 0},
])
def test_skipped_jobs(tmp_path, job):
    h = make(tmp_path, {"a": job})
    nt3_sched_tick(h)
    assert h.execs == [] and h.saves == []


def test_non_dict_job_skipped(tmp_path):
    h = make(tmp_path, {"a": "str", "b": {"name": "b", "next_ts": 0}})
    nt3_sched_tick(h)
    assert [e["name"] for e in h.execs] == ["b"]


def test_stale_running_reruns(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "status": "running", "run_started": NOW - 4000, "next_ts": 0}})
    nt3_sched_tick(h)
    assert len(h.execs) == 1


def test_running_bad_run_started_reruns(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "status": "running", "run_started": "x", "next_ts": 0}})
    nt3_sched_tick(h)
    assert len(h.execs) == 1


# ---- active slots ----

def test_active_slot_skips(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}, "b": {"name": "b", "next_ts": 0}})
    h._NT3_SCHED_ACTIVE.add("a")
    nt3_sched_tick(h)
    assert [e["name"] for e in h.execs] == ["b"]
    assert h._NT3_SCHED_ACTIVE == {"a"}  # tick never mutates the active set


def test_active_lock_released(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}})
    nt3_sched_tick(h)
    assert h._NT3_SCHED_ACTIVE_LOCK.acquire(False)
    h._NT3_SCHED_ACTIVE_LOCK.release()


# ---- MCP / events ----

def test_event_only_job_not_timer_due(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "event": "e1", "next_ts": 0}})
    nt3_sched_tick(h)
    assert h.execs == []


def test_event_match_triggers_without_reschedule(tmp_path):
    mgr = FakeMgr(["e1"])
    h = make(tmp_path, {"a": {"name": "a", "event": "e1", "next_ts": 5000, "every_s": 300}}, mcpm=[mgr])
    nt3_sched_tick(h)
    assert mgr.drained == 1
    assert len(h.execs) == 1
    assert h.execs[0]["next_ts"] == 5000  # only timer_due reschedules
    assert jobs_of(h)["a"]["status"] == "active"


def test_event_no_match(tmp_path):
    mgr = FakeMgr(["other"])
    h = make(tmp_path, {"a": {"name": "a", "event": "e1", "next_ts": 0}}, mcpm=[mgr])
    nt3_sched_tick(h)
    assert h.execs == []


def test_event_plus_timer_runs_on_timer(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "event": "e1", "timer": True, "next_ts": 0, "every_s": 100}})
    nt3_sched_tick(h)
    assert len(h.execs) == 1 and h.execs[0]["next_ts"] == NOW + 100


def test_sentinel_manager_not_drained(tmp_path):
    sent = FakeMgr(["e1"])
    h = make(tmp_path, {"a": {"name": "a", "event": "e1"}}, mcpm=[sent], sentinel=sent)
    nt3_sched_tick(h)
    assert sent.drained == 0 and h.execs == []


def test_drain_exception_ignored(tmp_path):
    mgr = FakeMgr(raises=True)
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}}, mcpm=[mgr])
    nt3_sched_tick(h)
    assert len(h.execs) == 1


def test_drain_none_and_non_list_mcpm(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}}, mcpm=[FakeMgr(None)])
    nt3_sched_tick(h)
    assert len(h.execs) == 1
    h2 = make(tmp_path, {"a": {"name": "a", "next_ts": 0}}, mcpm="notlist")
    nt3_sched_tick(h2)
    assert len(h2.execs) == 1


def test_manager_without_drain_attr(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}}, mcpm=[object()])
    nt3_sched_tick(h)
    assert len(h.execs) == 1


# ---- exec result / log / save ----

def test_failed_exec_recorded_and_truncated(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "once": True}}, exec_result=(False, "x" * 2000, 9))
    nt3_sched_tick(h)
    j = jobs_of(h)["a"]
    assert j["last_ok"] is False and len(j["last_out"]) == 1000
    assert len(j["history"][0]["out"]) == 300
    assert h.logs == ["SCHED_ONESHOT_V1: a done ok=False"]


def test_history_capped_at_10_and_run_count(tmp_path):
    hist = [{"i": i} for i in range(10)]
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "history": hist, "run_count": 4}})
    nt3_sched_tick(h)
    j = jobs_of(h)["a"]
    assert len(j["history"]) == 10 and j["history"][0] == {"i": 1}
    assert j["run_count"] == 5


def test_bad_history_replaced(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0, "history": "junk"}})
    nt3_sched_tick(h)
    assert len(jobs_of(h)["a"]["history"]) == 1


def test_job_removed_during_exec_no_second_save(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}})

    def ex(j):
        h.store[SCHED] = {"jobs": {}}
        return True, "o", 1

    h._nt3_sched_exec_job = ex
    nt3_sched_tick(h)
    assert len(h.saves) == 1


def test_exec_exception_propagates_after_first_save(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}})

    def ex(j):
        raise RuntimeError("x")

    h._nt3_sched_exec_job = ex
    with pytest.raises(RuntimeError):
        nt3_sched_tick(h)
    assert len(h.saves) == 1
    assert jobs_of(h)["a"]["status"] == "running"


def test_multiple_jobs_all_exec(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}, "b": {"name": "b", "next_ts": 0}})
    nt3_sched_tick(h)
    assert [e["name"] for e in h.execs] == ["a", "b"]
    assert len(h.saves) == 3  # one claim save + one per job


def test_exec_gets_copy_of_job(tmp_path):
    h = make(tmp_path, {"a": {"name": "a", "next_ts": 0}})
    nt3_sched_tick(h)
    assert h.execs[0]["status"] == "running"


# ---- wrapper ----

def test_harness_wrapper_forwards(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(harness):
        seen["h"] = harness
        return {"sentinel": 1}

    monkeypatch.setattr(gh, "_nt3_sched_tick_core", fake)
    assert gh._nt3_sched_tick() == {"sentinel": 1}
    assert seen["h"] is sys.modules[gh.__name__]


def test_harness_namespace_has_deps():
    import gama_harness as gh
    for n in ("WORKDIR", "_MCPM", "_MCPM_SENTINEL", "_NT3_SCHED", "_NT3_SCHED_ACTIVE",
              "_NT3_SCHED_ACTIVE_LOCK", "_NT3_SCHED_LOCK", "_cron_next", "_nt3_load", "_nt3_save",
              "_nt3_sched_event_match", "_nt3_sched_exec_job", "_nt3_sched_log", "os", "time"):
        assert hasattr(gh, n), n
    assert gama_nt3_sched_tick.nt3_sched_tick is nt3_sched_tick
