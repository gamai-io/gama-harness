"""Batch 183 offline tests: cooperative CancelToken registry, AgentLoop cancel, cancel tool, agent_p2 wiring."""
import contextvars
import inspect
import os
import sys
import threading
import time
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from gama_core.agent import cancel_token as ct
from gama_core.tools import tool_subagent_cancel as cancel_mod
from gama_agent.loop import AgentLoop
from gama_agent.types import LoopBudget


@pytest.fixture(autouse=True)
def _clean_registry():
    ct._TOKENS.clear()
    yield
    ct._TOKENS.clear()


# ---------------- CancelToken ----------------

def test_token_initial_state():
    t = ct.CancelToken()
    assert t.is_cancelled() is False and t.check() is False and t.reason == ""


def test_token_cancel_sets_reason_and_returns_self():
    t = ct.CancelToken()
    assert t.cancel("why") is t
    assert t.is_cancelled() is True and t.check() is True
    assert t.reason == "why"


def test_token_cancel_idempotent_first_reason_wins():
    t = ct.CancelToken()
    t.cancel("first")
    t.cancel("second")
    assert t.reason == "first" and t.is_cancelled()


def test_token_cancel_none_reason_becomes_empty():
    t = ct.CancelToken().cancel(None)
    assert t.is_cancelled() and t.reason == ""


def test_token_reset():
    t = ct.CancelToken().cancel("x")
    assert t.reset() is t
    assert t.is_cancelled() is False and t.reason == ""
    t.cancel("again")
    assert t.reason == "again"


def test_token_wait():
    t = ct.CancelToken()
    t0 = time.time()
    assert t.wait(0) is False
    assert t.wait(0.02) is False
    assert time.time() - t0 < 1.0
    t.cancel("z")
    assert t.wait(0) is True
    assert t.wait(None) is True
    assert t.wait("bad") in (True, False)  # never raises


def test_token_wait_wakes_on_cancel_from_other_thread():
    t = ct.CancelToken()
    threading.Timer(0.02, lambda: t.cancel("late")).start()
    assert t.wait(2.0) is True and t.reason == "late"


# ---------------- registry ----------------

def test_token_for_creates_and_reuses():
    a = ct.token_for("s1")
    assert isinstance(a, ct.CancelToken)
    assert ct.token_for("s1") is a
    assert ct.token_for("s2") is not a


def test_registry_is_cancelled_false_for_unknown():
    assert ct.is_cancelled("nope") is False
    assert "nope" not in ct._TOKENS  # is_cancelled does not create


def test_cancel_sid_creates_and_cancels():
    tok = ct.cancel_sid("s1", "stopped")
    assert tok.is_cancelled() and tok.reason == "stopped"
    assert ct.is_cancelled("s1") is True
    assert ct.token_for("s1") is tok
    assert ct.reason_for("s1") == "stopped"


def test_reset_sid_replaces_with_fresh_token():
    old = ct.cancel_sid("s1", "r")
    new = ct.reset_sid("s1")
    assert new is not old and new.is_cancelled() is False
    assert ct.is_cancelled("s1") is False
    assert ct.token_for("s1") is new
    # holders of the old token still see it cancelled
    assert old.is_cancelled() is True


def test_clear_sid_removes():
    ct.cancel_sid("s1", "r")
    ct.clear_sid("s1")
    assert ct.is_cancelled("s1") is False and ct.reason_for("s1") == ""
    ct.clear_sid("missing")  # no raise
    assert ct.token_for("s1").is_cancelled() is False


def test_registry_sid_none_and_non_str_keys():
    ct.cancel_sid(None, "n")
    assert ct.is_cancelled("") is True
    ct.cancel_sid(42, "n")
    assert ct.is_cancelled("42") is True


# ---------------- tool_subagent_cancel -> cancel_sid ----------------

def _cancel_harness(active=None, bg=None, sid="P"):
    log = []
    return types.SimpleNamespace(
        _ACTIVE_SUBS=dict(active or {}), _ACTIVE_SUBS_LOCK=threading.Lock(),
        _BG_SUBS=dict(bg or {}), _BG_SUBS_LOCK=threading.Lock(),
        _CUR_SID_V=contextvars.ContextVar("sid_c", default=sid),
        _bg_subs_ensure_loaded=lambda: None, _bg_subs_save=lambda: None,
        _cancel_sid_io=lambda s: log.append(("io", s)), _no_limit=lambda: False,
        _stop_flag_set=lambda s: log.append(("flag", s)),
        _superadmin=lambda s: False, _token_admin_ok=lambda: False,
        stop_apply=lambda sid=None, **kw: log.append(("stop", sid)), log=log)


def test_cancel_tool_cancels_running_target_token():
    h = _cancel_harness(active={"sub-1": {"sub_sid": "sub-1", "status": "running", "parent_sid": "P",
                                          "id": "i1", "bg_id": ""}})
    ct.reset_sid("sub-1")
    r = cancel_mod.tool_subagent_cancel(h, {"id": "sub-1"})
    assert r["ok"] and r["count"] == 1
    assert ct.is_cancelled("sub-1") is True
    assert ct.reason_for("sub-1") == "cancelled"
    assert ("flag", "sub-1") in h.log


def test_cancel_tool_cancels_queued_bg_and_running_bg_token():
    h = _cancel_harness(bg={
        "bg_q": {"status": "queued", "parent_sid": "P", "sub_sid": ""},
        "bg_r": {"status": "running", "parent_sid": "P", "sub_sid": "sub-r"},
    })
    r = cancel_mod.tool_subagent_cancel(h, {"id": "bg_q"})
    assert r["ok"] and h._BG_SUBS["bg_q"]["status"] == "cancelled"
    assert h._BG_SUBS["bg_q"]["cancelled"] is True
    r = cancel_mod.tool_subagent_cancel(h, {"id": "bg_r"})
    assert r["ok"] and h._BG_SUBS["bg_r"]["status"] == "cancelled"
    assert ct.is_cancelled("sub-r") is True


def test_cancel_tool_all_includes_queued():
    h = _cancel_harness(bg={
        "bg_q": {"status": "queued", "parent_sid": "P", "sub_sid": ""},
        "bg_d": {"status": "done", "parent_sid": "P", "sub_sid": "sub-d"},
    })
    r = cancel_mod.tool_subagent_cancel(h, {"all": True})
    assert r["count"] == 1 and h._BG_SUBS["bg_q"]["status"] == "cancelled"
    assert h._BG_SUBS["bg_d"]["status"] == "done"
    assert ct.is_cancelled("sub-d") is False


def test_cancel_tool_not_owner_does_not_cancel_token():
    h = _cancel_harness(active={"sub-1": {"sub_sid": "sub-1", "status": "running", "parent_sid": "OTHER",
                                          "id": "i1", "bg_id": ""}})
    r = cancel_mod.tool_subagent_cancel(h, {"id": "sub-1"})
    assert r["ok"] is False and ct.is_cancelled("sub-1") is False


# ---------------- AgentLoop cancel_token ----------------

def _no_llm():
    calls = []

    def llm(messages, tools):
        calls.append(1)
        return {"content": "should not happen", "tool_calls": []}
    return llm, calls


def _tool_ok(name, args):
    return {"ok": True, "output": "ok", "error": "", "meta": {}}


def test_agentloop_accepts_cancel_token_param():
    assert "cancel_token" in inspect.signature(AgentLoop.__init__).parameters
    tok = ct.CancelToken()
    assert AgentLoop(lambda m, t: {}, _tool_ok, cancel_token=tok).cancel_token is tok


def test_agentloop_pre_cancelled_returns_cancelled_without_llm():
    llm, calls = _no_llm()
    tok = ct.CancelToken().cancel("user")
    t0 = time.time()
    res = AgentLoop(llm, _tool_ok, budget=LoopBudget(max_steps=3), cancel_token=tok).run("do something")
    assert time.time() - t0 < 2.0
    assert calls == []
    assert res.status == "stopped" and res.gate == "cancelled"
    assert res.answer == "cancelled"
    assert "cancelled" in res.reason and "user" in res.reason
    assert getattr(res, "cancelled", False) is True
    assert getattr(res, "ok", True) is False


def test_agentloop_pre_cancelled_without_reason():
    llm, calls = _no_llm()
    tok = ct.CancelToken().cancel()
    res = AgentLoop(llm, _tool_ok, budget=LoopBudget(max_steps=2), cancel_token=tok).run("x")
    assert res.reason == "cancelled" and calls == []


def test_agentloop_cancel_via_registry_token_and_callable():
    llm, calls = _no_llm()
    tok = ct.cancel_sid("s-reg", "stopped")
    res = AgentLoop(llm, _tool_ok, budget=LoopBudget(max_steps=2), cancel_token=tok).run("x")
    assert res.gate == "cancelled" and calls == []
    # callable form
    llm2, calls2 = _no_llm()
    res = AgentLoop(llm2, _tool_ok, budget=LoopBudget(max_steps=2), cancel_token=lambda: True).run("x")
    assert res.gate == "cancelled" and calls2 == []


def test_agentloop_not_cancelled_runs_normally():
    calls = []

    def llm(messages, tools):
        calls.append(1)
        return {"content": "final answer", "tool_calls": []}
    tok = ct.CancelToken()
    res = AgentLoop(llm, _tool_ok, budget=LoopBudget(max_steps=2), cancel_token=tok).run("say hi")
    assert calls, "llm should be invoked"
    assert res.gate != "cancelled" and res.status != "stopped"


def test_agentloop_cancel_during_llm_call_stops_after_it():
    tok = ct.CancelToken()
    calls = []

    def llm(messages, tools):
        calls.append(1)
        tok.cancel("mid-llm")
        return {"content": "", "tool_calls": [{"name": "noop", "args": {}, "id": "c1"}]}

    tool_calls = []

    def tool(name, args):
        tool_calls.append(name)
        return {"ok": True, "output": "ok", "error": "", "meta": {}}

    res = AgentLoop(llm, tool, tools=[{"name": "noop"}], budget=LoopBudget(max_steps=5),
                    cancel_token=tok).run("x")
    assert len(calls) == 1 and tool_calls == []
    assert res.gate == "cancelled" and "mid-llm" in res.reason


def test_agentloop_cancel_during_tool_execution_returns_cancelled():
    tok = ct.CancelToken()
    started = threading.Event()
    release = threading.Event()
    llm_calls = []

    def llm(messages, tools):
        llm_calls.append(1)
        return {"content": "", "tool_calls": [{"name": "slow", "args": {}, "id": "c1"}]}

    def tool(name, args):
        started.set()
        tok.cancel("in-tool")  # cancelled while the tool is still executing
        release.wait(5.0)
        return {"ok": True, "output": "late", "error": "", "meta": {}}

    t0 = time.time()
    try:
        res = AgentLoop(llm, tool, tools=[{"name": "slow"}],
                        budget=LoopBudget(max_steps=5, tool_timeout_s=30.0),
                        cancel_token=tok).run("go")
    finally:
        release.set()
    assert started.is_set()
    assert len(llm_calls) == 1
    assert res.gate == "cancelled" and res.status == "stopped"
    assert "in-tool" in res.reason
    assert time.time() - t0 < 6.0


def test_agentloop_cancel_fn_called_on_tool_cancel():
    tok = ct.CancelToken()
    release = threading.Event()
    seen = []

    def llm(messages, tools):
        return {"content": "", "tool_calls": [{"name": "slow", "args": {"a": 1}, "id": "c1"}]}

    def tool(name, args):
        tok.cancel("c")
        release.wait(5.0)
        return {"ok": True, "output": "", "error": "", "meta": {}}

    try:
        AgentLoop(llm, tool, tools=[{"name": "slow"}],
                  budget=LoopBudget(max_steps=3, tool_timeout_s=30.0),
                  cancel_fn=lambda n, a, why: seen.append((n, why)), cancel_token=tok).run("go")
    finally:
        release.set()
    assert ("slow", "cancel") in seen


# ---------------- agent_p2 / run_agent_core wiring (source-level) ----------------

def _src(mod):
    with open(inspect.getsourcefile(mod), encoding="utf-8") as f:
        return f.read()


def test_agent_p2_passes_cancel_token_and_hard_timeout_cancel_sid():
    from gama_core.agent import agent_p2
    src = _src(agent_p2)
    assert "cancel_token=_ctok" in src
    assert '_ct_cancel_sid(str(sid or ""), "hard_timeout")' in src
    assert "_ct_reset_sid(_cts)" in src
    assert "_ct_clear_sid(str(sid or \"\"))" in src
    assert agent_p2._ct_reset_sid is ct.reset_sid
    assert agent_p2._ct_cancel_sid is ct.cancel_sid
    assert agent_p2._ct_token_for is ct.token_for
    assert agent_p2._ct_clear_sid is ct.clear_sid


def test_agent_p2_marks_result_cancelled_in_source():
    from gama_core.agent import agent_p2
    src = _src(agent_p2)
    assert '_out2["cancelled"] = True' in src
    assert "_cancel_hit" in src


def test_run_agent_core_checks_token():
    from gama_core.agent import run_agent_core
    src = _src(run_agent_core)
    assert run_agent_core._ct_token_for is ct.token_for
    assert run_agent_core._ct_reset_sid is ct.reset_sid
    assert src.count("_ct_cancelled()") >= 3
    assert '"engine": "cancelled"' in src and '"cancelled": True' in src


def test_subagent_tools_batch_timeout_cancels_child_token_source():
    from gama_core.agent import subagent_tools
    assert subagent_tools._cancel_token_sid.__name__ == "_cancel_token_sid"
    subagent_tools._cancel_token_sid("sub-zz", "cancelled")
    assert ct.is_cancelled("sub-zz") is True and ct.reason_for("sub-zz") == "cancelled"
