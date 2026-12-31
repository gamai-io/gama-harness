"""Offline characterization tests for gama_exec_tool_timed.exec_tool_timed
and the harness wrapper g._exec_tool_timed."""
import contextvars
import json as _json
import os as _real_os
import re as _real_re
import threading
import time as _real_time
import types

import pytest

import gama_exec_tool_timed as m
import gama_harness as g


def _mk(**over):
    h = types.SimpleNamespace()
    h._AGENT_TOOL_CTX = contextvars.ContextVar("agent_ctx_t", default=False)
    h._ALIAS_TOOLS = {}
    h._CUR_SID_V = contextvars.ContextVar("sid_t", default="")
    h._EXEC_CACHE_LOCK = threading.Lock()
    h._HOOKS_STATS = {"post": 0}
    h._LOOP_GUARD = {}
    h._MUTATING = {"fs_write"}
    h._MUTATING_SHELL = {"shell"}
    h._REP_G = {}
    h._TIMEOUT_CLEANED = {}
    h._TIMEOUT_CLEANED_LOCK = threading.Lock()
    h._TOOLSPEC_TLS = threading.local()
    h._TOOL_CACHE = {}
    h._TOOL_CALL_ID_V = contextvars.ContextVar("call_id_t", default="")
    h._TOOL_DEADLINE_V = contextvars.ContextVar("deadline_t", default=None)
    h._TOOL_SLOW_S = 1000.0
    h._TOOL_TTL = {}
    h._deadline_hit = lambda sid: False
    h._freeze_blocked = lambda sid, p, a: None
    h._hook_stop_get = lambda sid: False
    h.kills = []
    h._kill_active_pgids = lambda key: (h.kills.append(key), 1 if not key.startswith("call:") else 0)[1]
    h._profile = lambda: "PROF"
    h._re = _real_re
    h._read_tests_preflight = lambda n, a: None
    h.hook_calls = []
    h._run_hooks = lambda ev, payload, tool=None: (h.hook_calls.append((ev, payload, tool)), {})[1]
    h.profiles = []
    h._set_profile = lambda p: h.profiles.append(p)
    h._stop_flagged = lambda sid: False
    h._tool_cache_key = lambda n, a: (n, _json.dumps(a, sort_keys=True, default=str))
    h._tool_canon = lambda n: "canon_" + str(n)
    h.lat = []
    h._tool_lat_add = lambda n, dt, ok=True, timeout=False: h.lat.append((n, ok, timeout))
    h.ui = []
    h._ui_tool_result = lambda *a, **k: h.ui.append((a, k))
    h._workdir_boundary_block = lambda n, a: None
    h.calls = []

    def exec_tool(n, a):
        h.calls.append((n, a))
        return {"ok": True, "out": "x"}
    h.exec_tool = exec_tool
    h.json = _json
    h.logs = []
    h.log = lambda msg, *a, **k: h.logs.append(msg)
    h.os = _real_os
    h.stop_requested = lambda sid: False
    h.time = _real_time
    for k, v in over.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv("GAMA_LOOP_GUARD", raising=False)
    monkeypatch.delenv("GAMA_REPEAT_GUARD_N", raising=False)


def test_success_returns_exec_result_and_logs_latency():
    h = _mk()
    r = m.exec_tool_timed(h, "fs_read", {"path": "a"}, 5)
    assert r == {"ok": True, "out": "x"}
    assert h.calls == [("fs_read", {"path": "a"})]
    assert h.lat == [("fs_read", True, False)]
    assert any(s.startswith("TOOL_EXEC_V1 fs_read") for s in h.logs)
    assert "PROF" in h.profiles


def test_error_result_logged_and_returned():
    h = _mk(exec_tool=lambda n, a: {"ok": False, "err": "boom"})
    r = m.exec_tool_timed(h, "fs_read", {}, 5)
    assert r == {"ok": False, "err": "boom"}
    assert any("TOOL_ERR_V1 fs_read: boom" in s for s in h.logs)
    assert any("err=boom" in s for s in h.logs)
    assert h.lat == [("fs_read", False, False)]


def test_exec_tool_exception_returns_err_dict():
    def bad(n, a):
        raise RuntimeError("kaput")
    h = _mk(exec_tool=bad)
    r = m.exec_tool_timed(h, "fs_read", {}, 5)
    assert r["ok"] is False and "kaput" in r["err"]


def test_slow_tool_logs_warning():
    h = _mk(_TOOL_SLOW_S=0.0)
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert any(s.startswith("TOOL_SLOW_V1") for s in h.logs)


def test_context_vars_propagate_to_tool_thread():
    seen = {}

    def ex(n, a):
        seen["ctx"] = h._AGENT_TOOL_CTX.get()
        seen["cid"] = h._TOOL_CALL_ID_V.get()
        seen["dl"] = h._TOOL_DEADLINE_V.get()
        return {"ok": True}
    h = _mk(exec_tool=ex)
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert seen["ctx"] is True and seen["cid"] and seen["dl"] is not None
    # contextvars reset in caller
    assert h._AGENT_TOOL_CTX.get() is False


def test_toolspec_tls_propagated():
    seen = {}
    h = _mk()
    h._TOOLSPEC_TLS.raw = "RAW"

    def ex(n, a):
        seen["raw"] = getattr(h._TOOLSPEC_TLS, "raw", None)
        return {"ok": True}
    h.exec_tool = ex
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert seen["raw"] == "RAW"


def test_timeout_nonmutating():
    ev = threading.Event()

    def slow(n, a):
        ev.wait(3)
        return {"ok": True}
    h = _mk(exec_tool=slow)
    h._CUR_SID_V.set("S1")
    r = m.exec_tool_timed(h, "web_fetch", {"u": 1}, 0.1)
    ev.set()
    assert r["ok"] is False and r["timeout"] is True
    assert "did not respond" in r["err"] and "may_have_run" not in r
    assert h.kills[0] == "S1" and h.kills[1].startswith("call:")
    assert any("PROC_GROUP_KILL_V1" in s for s in h.logs)
    assert any("TOOL_TIMEOUT_V1" in s for s in h.logs)
    assert ("web_fetch", False, True) in h.lat
    assert h._HOOKS_STATS["post"] == 1
    assert h.hook_calls[0][0] == "PostToolUse" and h.hook_calls[0][2] == "canon_web_fetch"
    assert h.ui and len(h._TIMEOUT_CLEANED) == 1


@pytest.mark.parametrize("name", ["fs_write", "shell"])
def test_timeout_mutating_sets_may_have_run(name):
    ev = threading.Event()
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {"ok": True})[1])
    r = m.exec_tool_timed(h, name, {}, 0.1)
    ev.set()
    assert r["timeout"] and r["may_have_run"] and r["no_retry"]


def test_timeout_hook_context_and_block_merged():
    ev = threading.Event()
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1],
            _run_hooks=lambda ev_, p, tool=None: {"context": ["a", "b"], "blocked": True,
                                                 "reason": "nope", "errors": ["e"]})
    r = m.exec_tool_timed(h, "web_fetch", {}, 0.1)
    ev.set()
    assert r["hook_context"] == "a | b"
    assert r["hook_post_blocked"] == "nope"
    assert r["hook_post_errors"] == ["e"]


def test_timeout_hook_exception_logged_and_ignored():
    ev = threading.Event()

    def boom(*a, **k):
        raise ValueError("hookfail")
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1], _run_hooks=boom)
    r = m.exec_tool_timed(h, "web_fetch", {}, 0.1)
    ev.set()
    assert r["timeout"]
    assert any("PostToolUse timeout greska: hookfail" in s for s in h.logs)


def test_timeout_cleanup_runs_once_per_call_id():
    ev = threading.Event()
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1])
    m.exec_tool_timed(h, "web_fetch", {}, 0.1)
    ev.set()
    cid = next(iter(h._TIMEOUT_CLEANED))
    assert h._HOOKS_STATS["post"] == 1 and cid


def test_stop_requested_interrupts_wait():
    ev = threading.Event()
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1], stop_requested=lambda sid: True)
    h._CUR_SID_V.set("S2")
    t0 = _real_time.time()
    r = m.exec_tool_timed(h, "web_fetch", {}, 30)
    ev.set()
    assert _real_time.time() - t0 < 5
    assert r["timeout"] is True
    assert any("TOOL_STOP_V1" in s for s in h.logs)
    assert not any("TOOL_TIMEOUT_V1" in s for s in h.logs)


@pytest.mark.parametrize("attr", ["_stop_flagged", "_hook_stop_get", "_deadline_hit"])
def test_other_stop_signals(attr):
    ev = threading.Event()
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1], **{attr: lambda sid: True})
    h._CUR_SID_V.set("S3")
    r = m.exec_tool_timed(h, "web_fetch", {}, 30)
    ev.set()
    assert r["timeout"] is True
    assert any("TOOL_STOP_V1" in s for s in h.logs)


def test_kill_pgids_failure_ignored():
    ev = threading.Event()

    def k(key):
        raise OSError("x")
    h = _mk(exec_tool=lambda n, a: (ev.wait(3), {})[1], _kill_active_pgids=k)
    r = m.exec_tool_timed(h, "web_fetch", {}, 0.1)
    ev.set()
    assert r["timeout"]


def test_cache_miss_then_hit_early():
    h = _mk(_TOOL_TTL={"fs_read": 60})
    r1 = m.exec_tool_timed(h, "fs_read", {"p": 1}, 5)
    assert "cached" not in r1 and len(h._TOOL_CACHE) == 1
    r2 = m.exec_tool_timed(h, "fs_read", {"p": 1}, 5)
    assert r2["cached"] is True and len(h.calls) == 1
    assert "cached" not in h._TOOL_CACHE[next(iter(h._TOOL_CACHE))][1]


def test_cache_ttl_expired():
    h = _mk(_TOOL_TTL={"fs_read": 1})
    key = h._tool_cache_key("fs_read", {"p": 1})
    h._TOOL_CACHE[key] = (_real_time.time() - 100, {"ok": True, "old": 1})
    r = m.exec_tool_timed(h, "fs_read", {"p": 1}, 5)
    assert r == {"ok": True, "out": "x"} and len(h.calls) == 1
    assert h._TOOL_CACHE[key][1] == r


def test_error_result_not_cached():
    h = _mk(_TOOL_TTL={"fs_read": 60}, exec_tool=lambda n, a: {"ok": False, "err": "e"})
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert h._TOOL_CACHE == {}


def test_cache_eviction_over_2000():
    h = _mk(_TOOL_TTL={"fs_read": 60})
    for i in range(2000):
        h._TOOL_CACHE[("k", i)] = (_real_time.time(), {"ok": True})
    m.exec_tool_timed(h, "fs_read", {"p": 1}, 5)
    assert len(h._TOOL_CACHE) == 2000
    assert ("k", 0) not in h._TOOL_CACHE


def test_alias_resolution():
    h = _mk(_ALIAS_TOOLS={"cat": "fs_read"})
    m.exec_tool_timed(h, "cat", {}, 5)
    assert h.calls[0][0] == "fs_read"


def test_freeze_blocks_write_tools():
    blocked = {"ok": False, "gate": "freeze"}
    seen = []
    h = _mk(_freeze_blocked=lambda sid, p, a: (seen.append((sid, p)), blocked)[1])
    h._CUR_SID_V.set("S")
    assert m.exec_tool_timed(h, "fs_write", {"path": "/x/y.py"}, 5) is blocked
    assert seen == [("S", "/x/y.py")]
    assert h.calls == []
    assert any("FREEZE_V1" in s and "y.py" in s for s in h.logs)


def test_freeze_multi_file_edit_uses_first_edit_path():
    seen = []
    h = _mk(_freeze_blocked=lambda sid, p, a: (seen.append(p), None)[1])
    m.exec_tool_timed(h, "multi_file_edit", {"edits": [{"path": "/a/b.py"}]}, 5)
    assert seen == ["/a/b.py"]
    assert h.calls  # not blocked


def test_freeze_not_consulted_for_readonly():
    h = _mk(_freeze_blocked=lambda *a: pytest.fail("called"))
    m.exec_tool_timed(h, "fs_read", {}, 5)


def test_read_tests_preflight_blocks():
    gate = {"ok": False, "gate": "read_tests"}
    h = _mk(_read_tests_preflight=lambda n, a: gate)
    assert m.exec_tool_timed(h, "fs_read", {"path": "tests/test_a.py"}, 5) is gate
    assert h.calls == []
    assert any("READ_TESTS_GATE_V1" in s for s in h.logs)


def test_workdir_boundary_block():
    blk = {"ok": False, "err": "outside"}
    h = _mk(_workdir_boundary_block=lambda n, a: blk)
    assert m.exec_tool_timed(h, "fs_read", {}, 5) is blk
    assert h.calls == []


def test_loop_guard_blocks_at_16_and_logs_at_8():
    h = _mk(_REP_G={})
    h._CUR_SID_V.set("LG")
    res = []
    for i in range(16):
        h._REP_G.clear()  # isolate from repeat guard
        res.append(m.exec_tool_timed(h, "fs_read", {"p": 1}, 5))
    assert sum("LOOP_GUARD_V1: canonical" in s for s in h.logs) == 2
    assert res[14].get("ok") is True
    assert res[15]["gate"] == "loop_guard" and res[15]["ok"] is False
    assert len(h.calls) == 15


def test_loop_guard_disabled_by_env(monkeypatch):
    monkeypatch.setenv("GAMA_LOOP_GUARD", "off")
    h = _mk()
    for _ in range(3):
        m.exec_tool_timed(h, "fs_read", {}, 5)
    assert h._LOOP_GUARD == {}


def test_loop_guard_state_evicts_over_200():
    h = _mk()
    for i in range(201):
        h._LOOP_GUARD["s%d" % i] = {"canon": {}}
    h._CUR_SID_V.set("new")
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert len(h._LOOP_GUARD) == 201 - 1 + 1 - 0 or len(h._LOOP_GUARD) <= 202
    assert "s0" not in h._LOOP_GUARD


def test_repeat_guard_generic(monkeypatch):
    monkeypatch.setenv("GAMA_REPEAT_GUARD_N", "2")
    monkeypatch.setenv("GAMA_LOOP_GUARD", "0")
    h = _mk()
    rs = [m.exec_tool_timed(h, "fs_read", {"p": 1}, 5) for _ in range(3)]
    assert rs[0]["ok"] and rs[1]["ok"]
    assert rs[2]["ok"] is False and rs[2]["err"].startswith("REPEAT_GUARD_V1")
    assert len(h.calls) == 2


def test_repeat_guard_test_command(monkeypatch):
    monkeypatch.setenv("GAMA_REPEAT_GUARD_N", "1")
    h = _mk()
    m.exec_tool_timed(h, "shell", {"cmd": "pytest -q"}, 5)
    r = m.exec_tool_timed(h, "shell", {"cmd": "pytest -q"}, 5)
    assert r["rerun"] and r["no_evidence"] and "REPEAT_GUARD_V1" in r["err"]


def test_repeat_guard_exempts_poll_tools(monkeypatch):
    monkeypatch.setenv("GAMA_REPEAT_GUARD_N", "1")
    h = _mk()
    for _ in range(4):
        assert m.exec_tool_timed(h, "process", {}, 5)["ok"] is True


def test_repeat_guard_window_resets_after_60s(monkeypatch):
    monkeypatch.setenv("GAMA_REPEAT_GUARD_N", "1")
    monkeypatch.setenv("GAMA_LOOP_GUARD", "0")
    h = _mk()
    key = "rep:default|fs_read|" + _json.dumps({}, ensure_ascii=False, sort_keys=True)
    h._REP_G[key] = (_real_time.time() - 120, 50)
    assert m.exec_tool_timed(h, "fs_read", {}, 5)["ok"] is True


def test_profile_failure_tolerated():
    def bad():
        raise RuntimeError
    h = _mk(_profile=bad)
    assert m.exec_tool_timed(h, "fs_read", {}, 5)["ok"] is True
    assert None in h.profiles


def test_contextvar_set_failure_falls_back_to_run_tool2(monkeypatch):
    import contextvars as cv

    def bad_copy():
        raise RuntimeError("no ctx")
    monkeypatch.setattr(cv, "copy_context", bad_copy)
    h = _mk()
    r = m.exec_tool_timed(h, "fs_read", {}, 5)
    assert r == {"ok": True, "out": "x"}


def test_hook_stats_not_touched_on_success():
    h = _mk()
    m.exec_tool_timed(h, "fs_read", {}, 5)
    assert h._HOOKS_STATS["post"] == 0 and h.hook_calls == []


def test_harness_wrapper_delegates_with_live_module(monkeypatch):
    seen = {}

    def fake(harness, name, args, tmo):
        seen.update(h=harness, n=name, a=args, t=tmo)
        return {"ok": True, "wrapped": 1}
    monkeypatch.setattr(g, "_exec_tool_timed_core", fake)
    r = g._exec_tool_timed("fs_read", {"a": 1}, 7)
    assert r == {"ok": True, "wrapped": 1}
    import sys
    assert seen["h"] is sys.modules[g.__name__]
    assert (seen["n"], seen["a"], seen["t"]) == ("fs_read", {"a": 1}, 7)


def test_harness_exposes_all_header_attrs():
    import inspect
    src = inspect.getsource(m.exec_tool_timed)
    import re
    names = set(re.findall(r"= h\.(\w+)", src))
    missing = [n for n in names if not hasattr(g, n)]
    assert missing == []
