"""Offline characterization tests for gama_nt3_schedule.nt3_schedule and harness wrapper g._nt3_schedule."""
import json
import re
import sys
import threading
import time
import types

import pytest

import gama_nt3_schedule as mod


class _Sid:
    def get(self):
        return "sid-test"


def _ns(tmp_path, **over):
    store = {"data": {"jobs": {}}}
    calls = {"ensure": 0, "exec": [], "save": 0, "logs": []}

    def load(path, default):
        return json.loads(json.dumps(store["data"])) if store["data"] is not None else default

    def save(path, data):
        calls["save"] += 1
        store["data"] = json.loads(json.dumps(data))

    def ensure():
        calls["ensure"] += 1

    def exec_job(job, _preclaimed=False):
        calls["exec"].append((dict(job), _preclaimed))
        return True, "done-output", 5

    def cron_parse(s):
        return s.split() if len(s.split()) == 5 else None

    def cron_next(s):
        return None if s.startswith("59 23 31 2") else time.time() + 3600

    def parse_at(s):
        try:
            return time.mktime(time.strptime(s, "%Y-%m-%dT%H:%M:%S"))
        except Exception:
            return None

    ns = types.SimpleNamespace(
        _NT3_SCHED=str(tmp_path / "sched.json"),
        _NT3_SCHED_ACTIVE=set(),
        _NT3_SCHED_ACTIVE_LOCK=threading.RLock(),
        _NT3_SCHED_LOCK=threading.RLock(),
        _NT3_SCHED_STARTED=[False],
        _NT3_ID_RE=re.compile(r"^[A-Za-z0-9._-]{1,64}$"),
        _NT3_MAX_SCHED=3,
        _ALIAS_TOOLS={"write": "write_file", "gama-local_bash": "bash"},
        _DANGER_TOOL_NAMES={"bash", "write_file"},
        _NT_DESTR=re.compile(r"rm -rf|drop table", re.I),
        _GATE_DESTR=re.compile(r"delete everything", re.I),
        _CUR_SID_V=_Sid(),
        _folda=lambda s: s,
        _toolset_allowed=lambda t: True,
        _toolset_current=lambda: None,
        _cron_parse=cron_parse,
        _cron_next=cron_next,
        _nt3_parse_at=parse_at,
        _nt3_load=load,
        _nt3_save=save,
        _nt3_sched_ensure=ensure,
        _nt3_sched_exec_job=exec_job,
        log=lambda m: calls["logs"].append(m),
        json=json,
        threading=threading,
        time=time,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    ns.store = store
    ns.calls = calls
    return ns


@pytest.fixture
def ns(tmp_path):
    return _ns(tmp_path)


def run(ns, **args):
    return mod.nt3_schedule(ns, args)


def jobs(ns):
    return ns.store["data"]["jobs"]


# ---- action / name validation ----

def test_default_action_is_list_and_empty(ns):
    r = mod.nt3_schedule(ns, {})
    assert r == {"ok": True, "count": 0, "running": False, "jobs": []}
    assert ns.calls["ensure"] == 1


def test_bad_action(ns):
    r = run(ns, action="explode")
    assert r == {"ok": False, "err": "action must be add|list|remove|pause|resume|run_now|edit"}
    assert ns.calls["ensure"] == 0


def test_action_case_insensitive(ns):
    assert run(ns, action="  LIST ")["ok"] is True


@pytest.mark.parametrize("name", ["", "bad name", "a/b", "x" * 65])
def test_name_validation(ns, name):
    r = run(ns, action="add", name=name, text="hi")
    assert r["ok"] is False and r["err"].startswith("name je obavezan")


@pytest.mark.parametrize("act", ["remove", "pause", "resume", "run_now", "edit", "update"])
def test_non_list_requires_name(ns, act):
    r = run(ns, action=act)
    assert r["ok"] is False and r["err"].startswith("name je obavezan")


# ---- add ----

def test_add_requires_text_or_tool(ns):
    assert run(ns, action="add", name="j") == {"ok": False, "err": "text ili tool je obavezan"}


def test_add_text_defaults(ns):
    r = run(ns, action="add", name="j1", text="check mail")
    assert r["ok"] is True and r["dedup"] is False and r["id"] == "j1" and r["count"] == 1
    j = r["job"]
    assert j["text"] == "check mail" and j["tool"] == "" and j["enabled"] is True
    assert j["status"] == "active" and j["once"] is False and j["every_s"] == 60
    assert j["timer"] is True and j["cron"] is None and j["event"] is None
    assert j["run_count"] == 0 and j["history"] == [] and j["timeout_s"] is None
    assert 50 <= r["next_in_s"] <= 60
    assert jobs(ns)["j1"]["name"] == "j1"
    assert "tools" not in j


def test_add_destructive_text_blocked(ns):
    for t in ("please rm -rf /", "DROP TABLE x", "delete everything now"):
        r = run(ns, action="add", name="j", text=t)
        assert r["ok"] is False and r["err"].startswith("ACTION_GATE")
    assert jobs(ns) == {}


@pytest.mark.parametrize("tool,canon", [("bash", "bash"), ("write", "write_file"), ("gama-local_bash", "bash")])
def test_add_danger_tool_gate(ns, tool, canon):
    r = run(ns, action="add", name="j", tool=tool)
    assert r["ok"] is False
    assert r["err"] == "ACTION_GATE: tool '%s' (canonical '%s') is not allowed in schedule" % (tool, canon)


def test_add_safe_tool(ns):
    r = run(ns, action="add", name="j", tool="web_search", args={"q": "x"})
    assert r["ok"] is True and r["job"]["tool"] == "web_search" and r["job"]["args"] == {"q": "x"}


def test_add_non_dict_args_become_empty(ns):
    r = run(ns, action="add", name="j", tool="web_search", args=[1])
    assert r["job"]["args"] == {}


def test_add_toolset_denied(tmp_path):
    n = _ns(tmp_path, _toolset_current=lambda: {"schedule", "__none__"}, _toolset_allowed=lambda t: False)
    r = run(n, action="add", name="j", tool="web_search")
    assert r["ok"] is False and r["denied"] == "toolset"
    assert r["allowed"] == ["schedule"] and r["err"].startswith("TOOLSET_V1")


def test_add_toolset_recorded_in_job(tmp_path):
    n = _ns(tmp_path, _toolset_current=lambda: {"b", "a", "__none__"})
    r = run(n, action="add", name="j", text="hello")
    assert r["job"]["tools"] == ["a", "b"]


def test_add_cron_invalid(ns):
    r = run(ns, action="add", name="j", text="t", cron="* * *")
    assert r["ok"] is False and r["err"].startswith("cron must have 5 fields")


def test_add_cron_no_next(ns):
    r = run(ns, action="add", name="j", text="t", cron="59 23 31 2 *")
    assert r == {"ok": False, "err": "cron has no next occurrence (check the fields)"}


def test_add_cron_ok(ns):
    r = run(ns, action="add", name="j", text="t", cron="0 9 * * 1")
    assert r["ok"] is True and r["job"]["cron"] == "0 9 * * 1" and r["job"]["once"] is False
    assert 3500 <= r["next_in_s"] <= 3600


def test_add_at_invalid(ns):
    r = run(ns, action="add", name="j", text="t", at="tomorrow")
    assert r["ok"] is False and r["err"].startswith("at is not an ISO time")


def test_add_at_is_oneshot(ns):
    r = run(ns, action="add", name="j", text="t", at="2099-01-01T10:00:00")
    j = r["job"]
    assert r["ok"] is True and j["once"] is True and j["every_s"] == 0 and j["at"] == "2099-01-01T10:00:00"


def test_add_at_with_every_is_recurring(ns):
    r = run(ns, action="add", name="j", text="t", at="2099-01-01T10:00:00", every_s=120)
    assert r["job"]["once"] is False and r["job"]["every_s"] == 120


def test_add_every_min_60_and_garbage(ns):
    assert run(ns, action="add", name="a", text="t1", every_s=5)["job"]["every_s"] == 60
    assert run(ns, action="add", name="b", text="t2", every_s="abc")["job"]["every_s"] == 60
    assert run(ns, action="add", name="c", text="t3", every_s=300)["job"]["every_s"] == 300


def test_add_event_only_job(ns):
    r = run(ns, action="add", name="j", text="t", event="file_changed")
    j = r["job"]
    assert j["event"] == "file_changed" and j["timer"] is False and j["every_s"] == 0
    assert j["next_ts"] == 0.0 and j["once"] is False


def test_add_timeout_clamped(ns):
    assert run(ns, action="add", name="a", text="t1", timeout_s=99999)["job"]["timeout_s"] == 7200
    assert run(ns, action="add", name="b", text="t2", timeout_s=30)["job"]["timeout_s"] == 30


def test_add_text_truncated(ns):
    r = run(ns, action="add", name="j", text="x" * 5000)
    assert len(r["job"]["text"]) == 4000


def test_add_duplicate_name(ns):
    run(ns, action="add", name="j", text="one")
    # age the job so dedup does not trigger
    jobs(ns)["j"]["created"] = time.time() - 1000
    r = run(ns, action="add", name="j", text="two")
    assert r == {"ok": False, "err": "job 'j' already exists (add replace:true)"}


def test_add_replace(ns):
    run(ns, action="add", name="j", text="one")
    r = run(ns, action="add", name="j", text="two", replace=True)
    assert r["ok"] is True and r["count"] == 1 and jobs(ns)["j"]["text"] == "two"


def test_add_dedup_within_60s(ns):
    first = run(ns, action="add", name="j1", text="same")
    r = run(ns, action="add", name="j2", text="same")
    assert r["ok"] is True and r["dedup"] is True and r["id"] == "j1" and r["name"] == "j1"
    assert r["count"] == 1 and "j2" not in jobs(ns)
    assert any("SCHED_DEDUP_V1" in m for m in ns.calls["logs"])
    assert first["job"]["sig"] == r["job"]["sig"]


def test_add_dedup_skipped_for_old_or_done(ns):
    run(ns, action="add", name="j1", text="same")
    jobs(ns)["j1"]["status"] = "done"
    r = run(ns, action="add", name="j2", text="same")
    assert r["dedup"] is False and set(jobs(ns)) == {"j1", "j2"}


def test_add_max_jobs_cap(ns):
    for i in range(3):
        assert run(ns, action="add", name="j%d" % i, text="t%d" % i)["ok"]
    r = run(ns, action="add", name="j9", text="other")
    assert r == {"ok": False, "err": "max 3 jobs; remove some"}


def test_add_purges_done_when_full(ns):
    for i in range(3):
        run(ns, action="add", name="j%d" % i, text="t%d" % i)
    jobs(ns)["j0"]["status"] = "done"
    r = run(ns, action="add", name="new", text="fresh")
    assert r["ok"] is True and "j0" not in jobs(ns) and "new" in jobs(ns)
    assert any("SCHED_PURGE_V1" in m for m in ns.calls["logs"])


def test_add_purges_expired_oneshot(ns):
    for i in range(3):
        run(ns, action="add", name="j%d" % i, text="t%d" % i)
    jobs(ns)["j1"]["once"] = True
    jobs(ns)["j1"]["next_ts"] = time.time() - 1000
    r = run(ns, action="add", name="new", text="fresh")
    assert r["ok"] is True and "j1" not in jobs(ns)


# ---- list ----

def test_list_sorted_with_in_s(ns):
    run(ns, action="add", name="late", text="t1", every_s=600)
    run(ns, action="add", name="soon", text="t2", every_s=60)
    jobs(ns)["junk"] = "not-a-dict"
    ns.store["data"]["jobs"] = dict(jobs(ns))
    ns._NT3_SCHED_STARTED[0] = True
    r = run(ns, action="list")
    assert r["ok"] is True and r["count"] == 2 and r["running"] is True
    assert [j["name"] for j in r["jobs"]] == ["soon", "late"]
    assert 50 <= r["jobs"][0]["in_s"] <= 60


# ---- remove / pause / resume ----

def test_remove_unknown(ns):
    assert run(ns, action="remove", name="zz") == {"ok": False, "err": "unknown job: zz"}


def test_remove(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="remove", name="j")
    assert r == {"ok": True, "name": "j", "action": "remove", "enabled": False, "count": 0}
    assert jobs(ns) == {}


def test_pause_resume(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="pause", name="j")
    assert r == {"ok": True, "name": "j", "action": "pause", "enabled": False, "count": 1}
    assert jobs(ns)["j"]["enabled"] is False
    r = run(ns, action="resume", name="j")
    assert r["enabled"] is True and jobs(ns)["j"]["enabled"] is True


# ---- edit ----

def test_edit_unknown(ns):
    assert run(ns, action="edit", name="zz", text="x") == {"ok": False, "err": "unknown job: zz"}


def test_edit_text_switches_to_text_mode_and_keeps_state(ns):
    run(ns, action="add", name="j", tool="web_search", args={"q": 1})
    jobs(ns)["j"]["run_count"] = 4
    r = run(ns, action="update", name="j", text="new text")
    assert r["ok"] is True and r["action"] == "edit" and r["id"] == "j" and r["count"] == 1
    j = jobs(ns)["j"]
    assert j["text"] == "new text" and j["tool"] == "" and j["run_count"] == 4 and "updated" in j


def test_edit_keeps_old_tool_when_text_absent(ns):
    run(ns, action="add", name="j", tool="web_search")
    r = run(ns, action="edit", name="j", every_s=300)
    assert r["job"]["tool"] == "web_search" and r["job"]["every_s"] == 300 and r["job"]["once"] is False


def test_edit_clearing_everything_errors(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="edit", name="j", text="")
    assert r == {"ok": False, "err": "text ili tool je obavezan"}


def test_edit_destructive_text_blocked(ns):
    run(ns, action="add", name="j", text="t")
    assert run(ns, action="edit", name="j", text="rm -rf /")["err"].startswith("ACTION_GATE")


def test_edit_danger_tool_blocked(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="edit", name="j", tool="write")
    assert r["ok"] is False and "canonical 'write_file'" in r["err"]


def test_edit_toolset_denied(tmp_path):
    n = _ns(tmp_path)
    run(n, action="add", name="j", text="t")
    n._toolset_current = lambda: {"a"}
    n._toolset_allowed = lambda t: False
    r = run(n, action="edit", name="j", tool="web_search")
    assert r["ok"] is False and r["denied"] == "toolset"


def test_edit_cron_invalid_and_at_invalid(ns):
    run(ns, action="add", name="j", text="t")
    assert run(ns, action="edit", name="j", cron="bad")["err"].startswith("cron must have 5 fields")
    assert run(ns, action="edit", name="j", at="nope")["err"] == "at is not an ISO time"


def test_edit_cron_no_next(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="edit", name="j", cron="59 23 31 2 *")
    assert r == {"ok": False, "err": "cron has no next occurrence"}


def test_edit_at_makes_oneshot(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="edit", name="j", at="2099-01-01T10:00:00")
    assert r["job"]["once"] is True and r["job"]["every_s"] == 0


def test_edit_event_only_and_back_to_timer(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="edit", name="j", event="evt", every_s="")
    assert r["job"]["event"] == "evt"
    r = run(ns, action="edit", name="j", event="evt", at="", every_s="")
    assert r["ok"] is True


@pytest.mark.parametrize("val,err", [("abc", "timeout_s must be an integer (seconds)"),
                                     (True, "timeout_s must be an integer (seconds)"),
                                     (-5, "timeout_s must be >= 0")])
def test_edit_timeout_errors(ns, val, err):
    run(ns, action="add", name="j", text="t")
    assert run(ns, action="edit", name="j", timeout_s=val) == {"ok": False, "err": err}


def test_edit_timeout_values(ns):
    run(ns, action="add", name="j", text="t")
    assert run(ns, action="edit", name="j", timeout_s=99999)["job"]["timeout_s"] == 7200
    assert run(ns, action="edit", name="j", timeout_s=0)["job"]["timeout_s"] is None


# ---- run_now ----

def _wait(pred, t=3.0):
    end = time.time() + t
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.01)
    return False


def test_run_now_unknown(ns):
    assert run(ns, action="run_now", name="zz") == {"ok": False, "err": "unknown job: zz"}


def test_run_now_executes_and_records_history(ns):
    run(ns, action="add", name="j", text="t")
    r = run(ns, action="run_now", name="j")
    assert r["ok"] is True and r["started"] is True and r["action"] == "run_now" and r["name"] == "j"
    assert _wait(lambda: jobs(ns)["j"].get("run_count") == 1 and jobs(ns)["j"]["status"] == "active")
    j = jobs(ns)["j"]
    assert j["last_ok"] is True and j["last_out"] == "done-output"
    assert j["history"][-1]["manual"] is True and j["history"][-1]["ms"] == 5
    assert ns.calls["exec"][0][1] is True  # _preclaimed


def test_run_now_busy_when_active(ns):
    run(ns, action="add", name="j", text="t")
    ns._NT3_SCHED_ACTIVE.add("j")
    r = run(ns, action="run_now", name="j")
    assert r == {"ok": False, "name": "j", "busy": True, "err": "job 'j' is already running"}


def test_run_now_busy_when_status_running_recent(ns):
    run(ns, action="add", name="j", text="t")
    jobs(ns)["j"]["status"] = "running"
    jobs(ns)["j"]["run_started"] = time.time() - 10
    assert run(ns, action="run_now", name="j")["busy"] is True


def test_run_now_stale_running_allowed(ns):
    run(ns, action="add", name="j", text="t")
    jobs(ns)["j"]["status"] = "running"
    jobs(ns)["j"]["run_started"] = time.time() - 7200
    assert run(ns, action="run_now", name="j")["ok"] is True
    _wait(lambda: jobs(ns)["j"].get("run_count") == 1)


def test_run_now_exec_exception_recorded(tmp_path):
    def boom(job, _preclaimed=False):
        raise RuntimeError("kaboom")
    n = _ns(tmp_path, _nt3_sched_exec_job=boom)
    run(n, action="add", name="j", text="t")
    assert run(n, action="run_now", name="j")["ok"] is True
    assert _wait(lambda: n.store["data"]["jobs"]["j"].get("run_count") == 1)
    j = n.store["data"]["jobs"]["j"]
    assert j["last_ok"] is False and j["last_out"] == "kaboom"
    assert "j" not in n._NT3_SCHED_ACTIVE


def test_run_now_thread_start_failure(tmp_path):
    class BadThreading:
        def Thread(self, *a, **k):
            raise RuntimeError("no threads")
    n = _ns(tmp_path)
    run(n, action="add", name="j", text="t")
    n.threading = BadThreading()
    r = run(n, action="run_now", name="j")
    assert r["ok"] is False and r["err"] == "could not start job thread: no threads"
    assert "j" not in n._NT3_SCHED_ACTIVE


# ---- wrapper delegation ----

def test_wrapper_delegates(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, args):
        seen["h"], seen["args"] = h, args
        return {"ok": True, "sentinel": 1}

    monkeypatch.setattr(g, "_nt3_schedule_core", fake)
    r = g._nt3_schedule({"action": "list"})
    assert r == {"ok": True, "sentinel": 1}
    assert seen["h"] is sys.modules["gama_harness"] and seen["args"] == {"action": "list"}


def test_wrapper_live_bad_action():
    import gama_harness as g
    r = g._nt3_schedule({"action": "bogus"})
    assert r == {"ok": False, "err": "action must be add|list|remove|pause|resume|run_now|edit"}
