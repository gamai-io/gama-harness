"""Offline characterization tests for gama_nt3_sched_exec.nt3_sched_exec_job and harness wrapper g._nt3_sched_exec_job."""
import contextvars
import sys
import threading
import time as _real_time
import types

import pytest

import gama_harness as g
import gama_nt3_sched_exec as mod


class _TLS:
    pass


class _Clock:
    """Deterministic time facade (time.time advances 0.05s per call)."""

    def __init__(self):
        self.t = 1000.0

    def time(self):
        self.t += 0.05
        return self.t


def _ns(**over):
    h = types.SimpleNamespace()
    h._MISSING = object()
    h._NT3_SCHED_ACTIVE = set()
    h._NT3_SCHED_ACTIVE_LOCK = threading.RLock()
    h._TOOLSET_V = contextvars.ContextVar("toolset_v_test", default=None)
    h._TOOLSPEC_TLS = _TLS()
    h.logs = []
    h._nt3_sched_log = lambda m: h.logs.append(m)
    h.tool_calls = []
    h.agent_calls = []

    def _exec_tool(name, args):
        h.tool_calls.append((name, args))
        return {"ok": True, "out": "tool-out"}

    def _run_agent(text, sid=None, max_steps=None):
        h.agent_calls.append((text, sid, max_steps))
        return {"ok": True, "say": "agent-say"}

    h.exec_tool = _exec_tool
    h.run_agent = _run_agent
    h.threading = threading
    h.time = _Clock()
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def _no_inbox(monkeypatch):
    import gama_inbox
    q = []
    monkeypatch.setattr(gama_inbox, "queue", lambda text, kind="info", ts=None: q.append((text, kind)))
    return q


def test_tool_job_ok_and_log():
    h = _ns()
    ok, txt, ms = mod.nt3_sched_exec_job(h, {"name": "j1", "tool": "t", "args": {"a": 1}})
    assert ok is True and txt == "tool-out"
    assert h.tool_calls == [("t", {"a": 1})]
    assert h.agent_calls == []
    assert isinstance(ms, int) and ms >= 0
    assert len(h.logs) == 1 and h.logs[0].startswith("JOB j1 ok=True ms=")
    assert h.logs[0].endswith("tool-out")
    assert "j1" not in h._NT3_SCHED_ACTIVE


def test_tool_args_non_dict_becomes_empty():
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "j", "tool": "t", "args": "bad"})
    assert h.tool_calls == [("t", {})]


def test_agent_job_default_and_sid():
    h = _ns()
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "ag", "text": "hello"})
    assert ok is True and txt == "agent-say"
    assert h.agent_calls == [("hello", "schedule-ag", 12)]
    assert h.tool_calls == []


def test_agent_job_missing_text_empty_string():
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "ag"})
    assert h.agent_calls == [("", "schedule-ag", 12)]


def test_none_job_raises_in_runner_but_returns_failure():
    h = _ns()
    # _j None: runner catches TypeError, releases active slot and reports the error
    caught = []
    old_hook = threading.excepthook
    threading.excepthook = lambda args: caught.append(args.exc_type)
    try:
        ok, txt, ms = mod.nt3_sched_exec_job(h, None)
    finally:
        threading.excepthook = old_hook
    assert ok is False and "NoneType" in txt
    assert caught == []
    assert "" not in h._NT3_SCHED_ACTIVE
    assert h.logs and h.logs[0].startswith("JOB  ok=False")


def test_bad_job_get_raises_returns_failure_tuple():
    class Bad:
        def get(self, *a, **k):
            raise RuntimeError("bad job")

    h = _ns()
    ok, txt, ms = mod.nt3_sched_exec_job(h, Bad())
    assert ok is False and txt == "invalid job: bad job" and ms == 0
    assert h._NT3_SCHED_ACTIVE == set()
    ok2, txt2, ms2 = mod.nt3_sched_exec_job(h, "not-a-dict")
    assert ok2 is False and txt2.startswith("invalid job:") and ms2 == 0


def test_already_running_returns_early():
    h = _ns()
    h._NT3_SCHED_ACTIVE.add("busy")
    res = mod.nt3_sched_exec_job(h, {"name": "busy", "tool": "t"})
    assert res == (False, "already running", 0)
    assert h.tool_calls == [] and h.logs == []
    assert "busy" in h._NT3_SCHED_ACTIVE


def test_active_claimed_during_run_and_released():
    h = _ns()
    seen = {}

    def _et(name, args):
        seen["active"] = set(h._NT3_SCHED_ACTIVE)
        return {"ok": True, "out": "x"}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "c", "tool": "t"})
    assert seen["active"] == {"c"}
    assert h._NT3_SCHED_ACTIVE == set()


def test_preclaimed_skips_claim_check_and_still_releases():
    h = _ns()
    h._NT3_SCHED_ACTIVE.add("pre")
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "pre", "tool": "t"}, _preclaimed=True)
    assert ok is True and txt == "tool-out"
    assert "pre" not in h._NT3_SCHED_ACTIVE


def test_preclaimed_not_in_active_does_not_add():
    h = _ns()
    seen = {}

    def _et(name, args):
        seen["a"] = set(h._NT3_SCHED_ACTIVE)
        return {"ok": True, "out": "x"}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "p2", "tool": "t"}, _preclaimed=True)
    assert seen["a"] == set()


def test_toolset_list_sets_contextvar_and_tls_then_restores():
    h = _ns()
    seen = {}

    def _et(name, args):
        seen["v"] = h._TOOLSET_V.get()
        seen["raw"] = getattr(h._TOOLSPEC_TLS, "raw", "unset")
        return {"ok": True, "out": "x"}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "ts", "tool": "t", "tools": ["b", "a"]})
    assert seen["v"] == {"a", "b"}
    assert seen["raw"] == ["a", "b"]


def test_toolset_empty_means_none_sentinel():
    h = _ns()
    seen = {}

    def _et(name, args):
        seen["v"] = h._TOOLSET_V.get()
        seen["raw"] = h._TOOLSPEC_TLS.raw
        return {"ok": True, "out": "x"}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "ts", "tool": "t", "tools": []})
    assert seen["v"] == {"__none__"}
    assert seen["raw"] == ["__none__"]


def test_toolset_non_list_means_none_sentinel():
    h = _ns()
    seen = {}
    h.exec_tool = lambda n, a: seen.setdefault("v", h._TOOLSET_V.get()) and {"ok": True}
    mod.nt3_sched_exec_job(h, {"name": "ts", "tool": "t", "tools": "abc"})
    assert seen["v"] == {"__none__"}


def test_no_tools_key_leaves_toolset_untouched():
    h = _ns()
    seen = {}

    def _et(name, args):
        seen["v"] = h._TOOLSET_V.get()
        seen["raw"] = getattr(h._TOOLSPEC_TLS, "raw", "unset")
        return {"ok": True}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "n", "tool": "t"})
    assert seen == {"v": None, "raw": "unset"}


def test_tls_raw_previous_restored_in_runner_thread():
    h = _ns()
    # TLS is a plain object shared across threads, so a pre-set raw is restored.
    h._TOOLSPEC_TLS.raw = ["orig"]
    mod.nt3_sched_exec_job(h, {"name": "r", "tool": "t", "tools": ["x"]})
    assert h._TOOLSPEC_TLS.raw == ["orig"]


def test_tls_raw_deleted_when_previously_missing():
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "r", "tool": "t", "tools": ["x"]})
    assert not hasattr(h._TOOLSPEC_TLS, "raw")


def test_exception_in_tool_becomes_err_result():
    h = _ns()

    def _boom(name, args):
        raise RuntimeError("kaboom" + "x" * 500)

    h.exec_tool = _boom
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "e", "tool": "t"})
    assert ok is False
    assert txt.startswith("kaboom") and len(txt) == 200
    assert "ok=False" in h.logs[0]
    assert h._NT3_SCHED_ACTIVE == set()


def test_exception_in_agent_becomes_err_result():
    h = _ns()

    def _boom(*a, **k):
        raise ValueError("agentfail")

    h.run_agent = _boom
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "e", "text": "x"})
    assert (ok, txt) == (False, "agentfail")


def test_timeout_returns_timeout_and_log():
    h = _ns()
    ev = threading.Event()

    def _slow(name, args):
        ev.wait(5)
        return {"ok": True}

    h.exec_tool = _slow
    try:
        ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "slow", "tool": "t", "timeout_s": 0.1})
        assert ok is False
        assert txt == "timeout after 0s"
        assert "timeout after 0s" in h.logs[0]
        # still claimed while thread alive
        assert "slow" in h._NT3_SCHED_ACTIVE
    finally:
        ev.set()
        for t in threading.enumerate():
            if t.name == "sched-job-slow":
                t.join(2)
    assert "slow" not in h._NT3_SCHED_ACTIVE


def test_timeout_int_formatting():
    h = _ns()
    ev = threading.Event()
    h.exec_tool = lambda n, a: (ev.wait(5), {"ok": True})[1]
    try:
        # patch join so we don't wait 2 real seconds
        orig = threading.Thread.join

        def _fast(self, timeout=None):
            return orig(self, 0.05 if timeout else None)

        threading.Thread.join = _fast
        try:
            _, txt, _ = mod.nt3_sched_exec_job(h, {"name": "slow2", "tool": "t", "timeout_s": 2.9})
        finally:
            threading.Thread.join = orig
        assert txt == "timeout after 2s"
    finally:
        ev.set()
        for t in threading.enumerate():
            if t.name == "sched-job-slow2":
                t.join(2)


def test_bad_timeout_value_ignored():
    h = _ns()
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "bt", "tool": "t", "timeout_s": "abc"})
    assert ok is True and txt == "tool-out"


def test_timeout_not_hit_returns_result():
    h = _ns()
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "fast", "tool": "t", "timeout_s": 5})
    assert (ok, txt) == (True, "tool-out")


@pytest.mark.parametrize("key", ["say", "text", "answer", "out", "err"])
def test_text_field_priority(key):
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, key: "val-" + key}
    _, txt, _ = mod.nt3_sched_exec_job(h, {"name": "k", "tool": "t"})
    assert txt == "val-" + key


def test_text_priority_order():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "err": "E", "out": "O", "answer": "A", "text": "T", "say": "S"}
    _, txt, _ = mod.nt3_sched_exec_job(h, {"name": "k", "tool": "t"})
    assert txt == "S"


def test_non_dict_result_is_not_ok():
    h = _ns()
    h.exec_tool = lambda n, a: "plain string"
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "nd", "tool": "t"})
    assert ok is False and txt == ""


def test_none_result_is_not_ok():
    h = _ns()
    h.exec_tool = lambda n, a: None
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "nn", "tool": "t"})
    assert (ok, txt) == (False, "")


def test_ok_false_result_propagates():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": False, "err": "nope"}
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "f", "tool": "t"})
    assert (ok, txt) == (False, "nope")


@pytest.mark.parametrize("blocked", ["toolset", "denied"])
def test_toolset_denied_all_blocked_flips_ok(blocked):
    h = _ns()
    h.run_agent = lambda text, sid=None, max_steps=None: {
        "ok": True, "say": "done", "trajectory": [{"blocked": blocked, "ok": False}]}
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "d", "text": "x"})
    assert ok is False
    # text computed from flipped result: say still has priority
    assert txt == "done"
    assert "ok=False" in h.logs[0]


def test_toolset_denied_err_text_when_no_say():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "trajectory": [{"blocked": "toolset"}]}
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "d", "tool": "t"})
    assert ok is False
    assert txt.startswith("toolset_denied:")


def test_toolset_denied_but_some_ok_step_keeps_ok():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "say": "s", "trajectory": [
        {"blocked": "toolset"}, {"ok": True}]}
    ok, _, _ = mod.nt3_sched_exec_job(h, {"name": "d", "tool": "t"})
    assert ok is True


def test_other_blocked_reason_ignored():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "say": "s", "trajectory": [{"blocked": "other"}]}
    ok, _, _ = mod.nt3_sched_exec_job(h, {"name": "d", "tool": "t"})
    assert ok is True


def test_non_list_trajectory_ignored():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "say": "s", "trajectory": "x"}
    ok, _, _ = mod.nt3_sched_exec_job(h, {"name": "d", "tool": "t"})
    assert ok is True


def test_log_truncates_and_strips_newlines():
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True, "say": "a\nb" + "z" * 1000}
    _, txt, _ = mod.nt3_sched_exec_job(h, {"name": "L", "tool": "t"})
    assert "\n" in txt and len(txt) == 1003
    log = h.logs[0]
    assert "\n" not in log
    assert log.endswith("a b" + "z" * 297)


def test_ms_uses_harness_clock():
    h = _ns()
    _, _, ms = mod.nt3_sched_exec_job(h, {"name": "ms", "tool": "t"})
    # two clock reads 0.05 apart -> 50ms
    assert abs(ms - 50) <= 1


def test_inbox_queue_called_with_schedule_kind(_no_inbox):
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "ib", "tool": "t"})
    assert _no_inbox == [("⏱ schedule ib: tool-out", "schedule")]


def test_inbox_fallback_text_ok_and_fail(_no_inbox):
    h = _ns()
    h.exec_tool = lambda n, a: {"ok": True}
    mod.nt3_sched_exec_job(h, {"name": "a", "tool": "t"})
    h.exec_tool = lambda n, a: {"ok": False}
    mod.nt3_sched_exec_job(h, {"name": "b", "tool": "t"})
    assert _no_inbox[0][0].endswith("a: ok")
    assert _no_inbox[1][0].endswith("b: fail")


def test_inbox_failure_swallowed(monkeypatch):
    import gama_inbox

    def _bad(*a, **k):
        raise RuntimeError("inbox down")

    monkeypatch.setattr(gama_inbox, "queue", _bad)
    h = _ns()
    ok, txt, _ = mod.nt3_sched_exec_job(h, {"name": "x", "tool": "t"})
    assert (ok, txt) == (True, "tool-out")


def test_profile_dict_sets_and_resets_active_profile(monkeypatch):
    import gama_permission_profiles as pp
    calls = []
    monkeypatch.setattr(pp, "set_active_profile", lambda p: calls.append(("set", p)) or "TOK")
    monkeypatch.setattr(pp, "reset_active_profile", lambda t: calls.append(("reset", t)))
    h = _ns()
    prof = {"allow": ["x"]}
    mod.nt3_sched_exec_job(h, {"name": "pp", "tool": "t", "profile": prof})
    assert calls == [("set", prof), ("reset", "TOK")]


def test_profile_non_dict_not_set(monkeypatch):
    import gama_permission_profiles as pp
    calls = []
    monkeypatch.setattr(pp, "set_active_profile", lambda p: calls.append(("set", p)) or "TOK")
    monkeypatch.setattr(pp, "reset_active_profile", lambda t: calls.append(("reset", t)))
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "pp", "tool": "t", "profile": "str"})
    assert calls == []


def test_profile_reset_called_even_if_tool_raises(monkeypatch):
    import gama_permission_profiles as pp
    calls = []
    monkeypatch.setattr(pp, "set_active_profile", lambda p: "TOK")
    monkeypatch.setattr(pp, "reset_active_profile", lambda t: calls.append(t))
    h = _ns()
    h.exec_tool = lambda n, a: (_ for _ in ()).throw(RuntimeError("x"))
    ok, _, _ = mod.nt3_sched_exec_job(h, {"name": "pp", "tool": "t", "profile": {}})
    assert ok is False and calls == ["TOK"]


def test_tool_precedence_over_text():
    h = _ns()
    mod.nt3_sched_exec_job(h, {"name": "both", "tool": "t", "text": "ignored"})
    assert h.tool_calls and not h.agent_calls


def test_runs_in_daemon_thread_with_name():
    h = _ns()
    seen = {}

    def _et(n, a):
        t = threading.current_thread()
        seen["name"], seen["daemon"] = t.name, t.daemon
        return {"ok": True}

    h.exec_tool = _et
    mod.nt3_sched_exec_job(h, {"name": "th", "tool": "t"})
    assert seen == {"name": "sched-job-th", "daemon": True}


# ---- harness wrapper ----

def test_wrapper_forwards_harness_and_preclaimed(monkeypatch):
    calls = []

    def _core(harness, j, _preclaimed=False):
        calls.append((harness, j, _preclaimed))
        return "R"

    monkeypatch.setattr(g, "_nt3_sched_exec_job_core", _core)
    assert g._nt3_sched_exec_job({"name": "w"}) == "R"
    assert g._nt3_sched_exec_job({"name": "w2"}, _preclaimed=True) == "R"
    assert calls[0] == (sys.modules[g.__name__], {"name": "w"}, False)
    assert calls[1][2] is True
    assert calls[0][0] is g


def test_wrapper_real_harness_has_ten_deps():
    for n in ("_MISSING", "_NT3_SCHED_ACTIVE", "_NT3_SCHED_ACTIVE_LOCK", "_TOOLSET_V",
              "_TOOLSPEC_TLS", "_nt3_sched_log", "exec_tool", "run_agent", "threading", "time"):
        assert hasattr(g, n), n


def test_wrapper_already_running_with_live_harness(monkeypatch):
    monkeypatch.setattr(g, "_NT3_SCHED_ACTIVE", set(["zz_busy"]))
    assert g._nt3_sched_exec_job({"name": "zz_busy"}) == (False, "already running", 0)


def test_wrapper_end_to_end_with_patched_harness(monkeypatch, _no_inbox):
    logs = []
    monkeypatch.setattr(g, "_NT3_SCHED_ACTIVE", set())
    monkeypatch.setattr(g, "_nt3_sched_log", lambda m: logs.append(m))
    monkeypatch.setattr(g, "exec_tool", lambda n, a: {"ok": True, "out": "live-" + n})
    ok, txt, ms = g._nt3_sched_exec_job({"name": "e2e", "tool": "mytool"})
    assert (ok, txt) == (True, "live-mytool")
    assert logs and logs[0].startswith("JOB e2e ok=True")
