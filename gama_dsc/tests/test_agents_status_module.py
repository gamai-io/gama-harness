"""Offline characterization tests for gama_agents_status (agents_status, agents_view, agents_wait) and harness wrappers."""
import os
import threading
import types

import pytest

import gama_agents_status as mod
import gama_harness as g

NOW = 1_000_000.0


class _Clock:
    def __init__(self, t=NOW):
        self.t = t
        self.sleeps = []

    def time(self):
        return self.t

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s


def _ns(**kw):
    clock = kw.pop("clock", None) or _Clock()
    d = dict(
        _ACTIVE_SUBS={}, _ACTIVE_SUBS_LOCK=threading.Lock(),
        _AGENTS={}, _AGENTS_LOCK=threading.Lock(),
        _BG_SUBS={}, _BG_SUBS_LOCK=threading.Lock(),
        _PROCS={}, _PROCS_LOCK=threading.Lock(),
        _agents_pending_approvals=lambda: set(),
        _external_profile=lambda: False,
        _nt_proc_state=lambda r: r.get("state", "running"),
        _secret_scrub=lambda s: s,
        _stop_flagged=lambda sid: False,
        job_list=lambda: {"jobs": []},
        os=os,
        stop_requested=lambda sid: False,
        time=clock,
        _sess_can_access=lambda sid, tok, adm: True,
        _sessions_rows=lambda lb, tok: [],
        _token_admin_ok=lambda tok: False,
    )
    d.update(kw)
    ns = types.SimpleNamespace(**d)
    ns.clock = clock
    ns.agents_status = lambda: mod.agents_status(ns)
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_AGENT_IDLE_TTL", raising=False)


# ---------------- agents_status ----------------

def test_status_empty():
    r = mod.agents_status(_ns())
    assert r == {"ok": True, "agents": [], "counts": {"working": 0, "blocked": 0, "idle": 0},
                 "subagents": [], "processes": [], "jobs": [], "ts": int(NOW)}


def test_status_basic_fields_and_defaults():
    ns = _ns()
    ns._AGENTS["a"] = {"sid": "s1", "state": "working", "since": NOW - 5.7, "ts": NOW - 1,
                       "tool": "bash", "last_ms": 12.0, "path": "/x"}
    ns._AGENTS["b"] = {}
    r = mod.agents_status(ns)
    a, b = r["agents"]
    assert a == {"sid": "s1", "state": "working", "since": int(NOW - 5.7), "tool": "bash",
                 "last_ms": 12, "path": "/x"}
    assert b == {"sid": "default", "state": "idle", "since": int(NOW), "tool": "", "last_ms": 0, "path": ""}
    assert r["counts"] == {"working": 1, "blocked": 0, "idle": 1}


def test_status_ttl_default_and_env(monkeypatch):
    ns = _ns()
    ns._AGENTS["a"] = {"sid": "old", "state": "working", "ts": NOW - 901}
    ns._AGENTS["b"] = {"sid": "new", "state": "working", "ts": NOW - 899}
    r = mod.agents_status(ns)
    assert {x["sid"]: x["state"] for x in r["agents"]} == {"old": "idle", "new": "working"}
    monkeypatch.setenv("GAMA_AGENT_IDLE_TTL", "10")
    r = mod.agents_status(ns)
    assert {x["sid"]: x["state"] for x in r["agents"]} == {"old": "idle", "new": "idle"}
    monkeypatch.setenv("GAMA_AGENT_IDLE_TTL", "garbage")
    r = mod.agents_status(ns)
    assert {x["sid"]: x["state"] for x in r["agents"]} == {"old": "idle", "new": "working"}


def test_status_ttl_only_applies_to_working():
    ns = _ns()
    ns._AGENTS["a"] = {"sid": "s", "state": "custom", "ts": NOW - 5000}
    assert mod.agents_status(ns)["agents"][0]["state"] == "custom"
    assert mod.agents_status(ns)["counts"]["custom"] == 1


def test_status_blocked_by_approval_and_orphan_approval():
    ns = _ns(_agents_pending_approvals=lambda: {"s1", "ghost"})
    ns._AGENTS["a"] = {"sid": "s1", "state": "working", "ts": NOW}
    r = mod.agents_status(ns)
    by = {x["sid"]: x for x in r["agents"]}
    assert by["s1"]["state"] == "blocked"
    assert by["ghost"] == {"sid": "ghost", "state": "blocked", "since": int(NOW),
                           "tool": "", "last_ms": 0, "path": ""}
    assert r["counts"]["blocked"] == 2


def test_status_stopped_is_idle_but_approval_wins():
    ns = _ns(_stop_flagged=lambda s: s == "f", stop_requested=lambda s: s == "r",
             _agents_pending_approvals=lambda: {"p"})
    for sid in ("f", "r", "p", "w"):
        ns._AGENTS[sid] = {"sid": sid, "state": "working", "ts": NOW}
    st = {x["sid"]: x["state"] for x in mod.agents_status(ns)["agents"]}
    assert st == {"f": "idle", "r": "idle", "p": "blocked", "w": "working"}


def test_status_subagents_active_and_bg_dedup():
    ns = _ns()
    ns._ACTIVE_SUBS["1"] = {"status": "running", "bg_id": "b1", "id": "1"}
    ns._ACTIVE_SUBS["2"] = {"status": "done", "id": "2"}
    ns._BG_SUBS["b1"] = {"status": "running", "id": "b1"}  # dup via bg_id
    ns._BG_SUBS["b2"] = {"status": "running", "id": "b2"}
    ns._BG_SUBS["b3"] = {"status": "done", "id": "b3"}
    ids = [s["id"] for s in mod.agents_status(ns)["subagents"]]
    assert ids == ["1", "b2"]


def test_status_subagents_external_profile_projection():
    ns = _ns(_external_profile=lambda: True)
    ns._ACTIVE_SUBS["1"] = {"status": "running", "sub_sid": "ss", "parent_sid": "p", "role": "r",
                            "description": "d" * 200, "ts": "5", "secret": "x"}
    s = mod.agents_status(ns)["subagents"][0]
    assert s == {"id": "ss", "sub_sid": "ss", "parent_sid": "p", "status": "running",
                 "role": "r", "description": "d" * 80, "ts": 5.0}


def test_status_external_profile_error_clears_subs():
    def boom():
        raise RuntimeError
    ns = _ns(_external_profile=boom)
    ns._ACTIVE_SUBS["1"] = {"status": "running"}
    assert mod.agents_status(ns)["subagents"] == []


def test_status_processes_scrub_trunc_filter_and_last12():
    ns = _ns(_secret_scrub=lambda s: s.replace("SECRET", "***"))
    ns._PROCS["x"] = {"pid": 1, "cmd": "SECRET", "state": "exited"}
    for i in range(15):
        ns._PROCS[i] = {"pid": 100 + i, "cmd": "run SECRET " + "z" * 200, "sid": "s", "t0": NOW - 30}
    ps = mod.agents_status(ns)["processes"]
    assert len(ps) == 12
    assert [p["pid"] for p in ps] == list(range(103, 115))
    assert ps[0]["cmd"].startswith("run *** z") and len(ps[0]["cmd"]) == 120
    assert "SECRET" not in ps[0]["cmd"]
    assert ps[0]["age_s"] == 30 and ps[0]["sid"] == "s"


def test_status_processes_error_gives_empty():
    def boom(r):
        raise RuntimeError
    ns = _ns(_nt_proc_state=boom)
    ns._PROCS["a"] = {"pid": 1}
    assert mod.agents_status(ns)["processes"] == []


def test_status_jobs_running_only_and_trunc():
    jl = {"jobs": [{"id": "j1", "sid": "s", "preview": "p" * 100, "engine": "e", "status": "running"},
                   {"id": "j2", "status": "done"}]}
    r = mod.agents_status(_ns(job_list=lambda: jl))
    assert r["jobs"] == [{"id": "j1", "sid": "s", "preview": "p" * 80, "engine": "e", "status": "running"}]


def test_status_jobs_error_and_none():
    def boom():
        raise RuntimeError
    assert mod.agents_status(_ns(job_list=boom))["jobs"] == []
    assert mod.agents_status(_ns(job_list=lambda: {"jobs": None}))["jobs"] == []


# ---------------- agents_view ----------------

def _status(*agents):
    return {"ok": True, "agents": list(agents), "counts": {}}


def _ag(sid, state, since=0, tool="", last_ms=0, path=""):
    return {"sid": sid, "state": state, "since": since, "tool": tool, "last_ms": last_ms, "path": path}


def _view_ns(status, rows=(), **kw):
    ns = _ns(**kw)
    ns.agents_status = lambda: status
    ns._sessions_rows = kw.get("_sessions_rows") or (lambda lb, tok: [dict(r) for r in rows])
    return ns


def test_view_merge_sort_and_counts():
    rows = [{"sid": "i", "ts": 5, "n": 2, "title": "T", "last": "L", "name": "N"},
            {"sid": "w", "ts": 1}, {"sid": "b", "ts": 1}, {"sid": "i2", "ts": 9}]
    st = _status(_ag("w", "working", 10, "bash", 7, "/p"), _ag("b", "blocked"), _ag("live", "working", 3))
    r = mod.agents_view(_view_ns(st, rows))
    assert [a["sid"] for a in r["agents"]] == ["b", "live", "w", "i2", "i"]
    assert r["counts"] == {"blocked": 1, "working": 2, "idle": 2}
    assert r["total"] == r["count"] == 5 and r["ts"] == int(NOW)
    w = next(a for a in r["agents"] if a["sid"] == "w")
    assert w["live"] and w["tool"] == "bash" and w["since"] == 10 and w["last_ms"] == 7 and w["path"] == "/p"
    live = next(a for a in r["agents"] if a["sid"] == "live")
    assert live["ts"] == 3 and live["title"] == "" and live["n"] == 0
    i = next(a for a in r["agents"] if a["sid"] == "i")
    assert (i["name"], i["title"], i["last"], i["n"], i["ts"], i["live"], i["state"]) == \
        ("N", "T", "L", 2, 5, False, "idle")


def test_view_unknown_state_becomes_idle():
    r = mod.agents_view(_view_ns(_status(_ag("a", "weird"))))
    assert r["agents"][0]["state"] == "idle" and r["counts"]["idle"] == 1


def test_view_limit_clamp():
    rows = [{"sid": f"s{i}", "ts": i} for i in range(250)]
    st = _status()
    assert mod.agents_view(_view_ns(st, rows), limit=3)["count"] == 3
    r = mod.agents_view(_view_ns(st, rows), limit=3)
    assert r["total"] == 250
    assert mod.agents_view(_view_ns(st, rows), limit=9999)["count"] == 200
    assert mod.agents_view(_view_ns(st, rows), limit=-5)["count"] == 1
    assert mod.agents_view(_view_ns(st, rows), limit=0)["count"] == 50
    assert mod.agents_view(_view_ns(st, rows), limit="abc")["count"] == 50
    assert mod.agents_view(_view_ns(st, rows), limit=None)["count"] == 50


def test_view_hide_bench_only_idle():
    rows = [{"sid": "bi", "bench": True, "ts": 1}, {"sid": "bw", "bench": True, "ts": 1},
            {"sid": "n", "ts": 1}]
    st = _status(_ag("bw", "working"))
    r = mod.agents_view(_view_ns(st, rows), hide_bench=True)
    assert sorted(a["sid"] for a in r["agents"]) == ["bw", "n"]
    r = mod.agents_view(_view_ns(st, rows), hide_bench=False)
    assert sorted(a["sid"] for a in r["agents"]) == ["bi", "bw", "n"]
    assert next(a for a in r["agents"] if a["sid"] == "bi")["bench"] is True


def test_view_nonloopback_filters_by_access_and_passes_token():
    calls = []

    def can(sid, tok, adm):
        calls.append((sid, tok, adm))
        return sid == "ok"
    st = _status(_ag("ok", "working"), _ag("no", "working"))
    ns = _view_ns(st, _sess_can_access=can)
    ns._sess_can_access = can
    r = mod.agents_view(ns, is_loopback=False, token="tk")
    assert [a["sid"] for a in r["agents"]] == ["ok"]
    assert ("no", "tk", False) in calls


def test_view_loopback_and_admin_skip_filter():
    can = lambda *a: False
    st = lambda: _status(_ag("x", "working"))
    ns = _view_ns(st()); ns._sess_can_access = can
    assert mod.agents_view(ns, is_loopback=True)["total"] == 1
    ns = _view_ns(st()); ns._sess_can_access = can; ns._token_admin_ok = lambda t: t == "adm"
    assert mod.agents_view(ns, is_loopback=False, token="adm")["total"] == 1
    ns = _view_ns(st()); ns._sess_can_access = can; ns._token_admin_ok = lambda t: t == "adm"
    assert mod.agents_view(ns, is_loopback=False, token="other")["total"] == 0


def test_view_sessions_rows_receives_args_and_errors_tolerated():
    seen = []
    ns = _view_ns(_status(_ag("a", "idle")))
    ns._sessions_rows = lambda lb, tok: seen.append((lb, tok)) or []
    mod.agents_view(ns, is_loopback=False, token="t")
    assert seen == [(False, "t")]

    def boom(lb, tok):
        raise RuntimeError
    ns._sessions_rows = boom
    assert mod.agents_view(ns, is_loopback=True)["total"] == 1


def test_view_status_error_fallback():
    ns = _ns()

    def boom():
        raise RuntimeError
    ns.agents_status = boom
    ns._sessions_rows = lambda lb, tok: [{"sid": "r", "ts": 1}]
    r = mod.agents_view(ns)
    assert [a["sid"] for a in r["agents"]] == ["r"] and r["agents"][0]["live"] is False


def test_view_skips_rows_without_sid_and_ties_by_ts_desc():
    rows = [{"ts": 1}, {"sid": "a", "ts": 1}, {"sid": "b", "ts": 5}]
    r = mod.agents_view(_view_ns(_status(), rows))
    assert [a["sid"] for a in r["agents"]] == ["b", "a"]


# ---------------- agents_wait ----------------

def _wait_ns(seq, clock=None):
    ns = _ns(clock=clock)
    it = iter(seq)
    last = [None]

    def st():
        try:
            last[0] = next(it)
        except StopIteration:
            pass
        return last[0]
    ns.agents_status = st
    return ns


def test_wait_immediate_match_default_state_blocked():
    ns = _wait_ns([{"agents": [_ag("a", "working"), _ag("b", "blocked")]}])
    r = mod.agents_wait(ns)
    assert r["matched"] and r["agent"]["sid"] == "b" and r["waited_ms"] == 0 and r["ok"]
    assert ns.clock.sleeps == []


def test_wait_polls_then_matches_with_sid():
    ns = _wait_ns([{"agents": [_ag("a", "idle")]},
                   {"agents": [_ag("a", "idle"), _ag("c", "idle")]},
                   {"agents": [_ag("a", "working"), _ag("c", "idle")]}])
    r = mod.agents_wait(ns, sid=" c ", state=" IDLE ", timeout=10)
    assert r["agent"]["sid"] == "a" or r["agent"]["sid"] == "c"
    # first poll: only 'a' idle with sid filter c -> no match; second poll -> c matches
    assert r["agent"]["sid"] == "c" and r["waited_ms"] == 500
    assert ns.clock.sleeps == [0.5]


def test_wait_timeout():
    ns = _wait_ns([{"agents": []}])
    r = mod.agents_wait(ns, state="blocked", timeout=1.2)
    assert r == {"ok": True, "matched": False, "agent": None, "timeout": True, "waited_ms": 1500}
    assert ns.clock.sleeps == [0.5, 0.5, 0.5]


def test_wait_timeout_zero_and_clamps():
    ns = _wait_ns([{"agents": []}])
    r = mod.agents_wait(ns, timeout=0)
    assert r["timeout"] and r["waited_ms"] == 0 and ns.clock.sleeps == []
    ns = _wait_ns([{"agents": []}])
    assert mod.agents_wait(ns, timeout=-5)["waited_ms"] == 0
    ns = _wait_ns([{"agents": []}])
    r = mod.agents_wait(ns, timeout=99999)
    assert r["waited_ms"] == 300000
    ns = _wait_ns([{"agents": []}])
    r = mod.agents_wait(ns, timeout="bad")
    assert r["waited_ms"] == 30000


def test_wait_empty_state_matches_any_agent():
    ns = _wait_ns([{"agents": [_ag("z", "working")]}])
    assert mod.agents_wait(ns, state="")["agent"]["sid"] == "z"
    ns = _wait_ns([{"agents": [_ag("z", "working"), _ag("y", "idle")]}])
    assert mod.agents_wait(ns, sid="y", state=None)["agent"]["sid"] == "y"


# ---------------- harness wrappers ----------------

def test_wrapper_status_forwards_harness_module(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "agents_status_core", lambda h: seen.append(h) or {"ok": True, "x": 1})
    assert g.agents_status() == {"ok": True, "x": 1}
    assert seen[0] is g


def test_wrapper_view_forwards_kwargs(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "agents_view_core", lambda h, **kw: seen.append((h, kw)) or "R")
    assert g.agents_view(limit=7, hide_bench=False, is_loopback=False, token="tk") == "R"
    assert seen == [(g, {"limit": 7, "hide_bench": False, "is_loopback": False, "token": "tk"})]
    seen.clear()
    g.agents_view()
    assert seen[0][1] == {"limit": 50, "hide_bench": True, "is_loopback": True, "token": ""}


def test_wrapper_wait_forwards_kwargs(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "agents_wait_core", lambda h, **kw: seen.append((h, kw)) or "R")
    assert g.agents_wait("s1", "idle", 2.5) == "R"
    assert seen == [(g, {"sid": "s1", "state": "idle", "timeout": 2.5})]
    seen.clear()
    g.agents_wait()
    assert seen[0][1] == {"sid": "", "state": "blocked", "timeout": 30.0}


def test_wrapper_status_live_harness_smoke():
    r = g.agents_status()
    assert r["ok"] is True and set(r["counts"]) >= {"working", "blocked", "idle"}
    assert isinstance(r["agents"], list) and isinstance(r["ts"], int)
