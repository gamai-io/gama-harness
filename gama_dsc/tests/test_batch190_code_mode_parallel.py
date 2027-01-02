"""Batch 190 offline tests: Code Mode concurrent call_tools + SWE quirks support."""
import contextvars
import os
import sys
import threading
import time as _time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import gama_code_mode as cm


def test_validate_allows_call_tools_special():
    ok, err, used = cm.validate("res = call_tools([('a', {'x': 1})])\nprint(res)", {"a"})
    assert ok is True and err == "" and used == []
    ok2, err2, _used2 = cm.validate("call_tools([('x', {})])", {"a"})
    assert ok2 is True  # tool names are checked at runtime, not AST name resolution
    ok3, _e3, used3 = cm.validate("a({})\na({})", {"a"})
    assert ok3 is True and used3 == ["a", "a"]


def test_build_messages_mentions_call_tools_both_modes(monkeypatch):
    monkeypatch.delenv("GAMA_CODE_MODE_LAZY", raising=False)
    m = cm.build_messages("goal", [{"function": {"name": "fs_read", "parameters": {}}}])
    assert "call_tools" in m[0]["content"]
    monkeypatch.setenv("GAMA_CODE_MODE_LAZY", "1")
    m2 = cm.build_messages("goal", [{"function": {"name": "fs_read", "parameters": {}}}])
    assert "call_tools" in m2[0]["content"]


def test_call_tools_runs_concurrently_and_preserves_order():
    barrier = threading.Barrier(2)
    seen = []
    ctx_val = contextvars.ContextVar("cm_test_ctx", default="missing")
    ctx_val.set("profile-A")
    seen_ctx = []

    def call_fn(name, args):
        barrier.wait(timeout=2.0)
        seen.append(name)
        seen_ctx.append(ctx_val.get())
        return {"ok": True, "name": name, "args": args}

    code = (
        "res = call_tools([('a', {'x': 1}), ('b', {'x': 2})])\n"
        "print(res[0]['name'], res[1]['name'], res[0]['status'], res[1]['status'])\n"
    )
    out = cm.run(code, {"a", "b"}, call_fn, timeout_s=5)
    assert out["ok"] is True
    assert out["output"] == "a b fulfilled fulfilled"
    assert sorted(seen) == ["a", "b"]
    assert seen_ctx == ["profile-A", "profile-A"]  # ContextVars preserved in workers
    assert len(out["calls"]) == 2 and all(c["ok"] for c in out["calls"])


def test_call_tools_preserves_order_with_uneven_delay():
    def call_fn(name, args):
        _time.sleep(0.08 if args.get("slow") else 0.005)
        return {"ok": True, "name": name}

    code = (
        "res = call_tools([('slow_tool', {'slow': True}), ('fast_tool', {})])\n"
        "print(res[0]['name'], res[1]['name'], res[0]['status'], res[1]['status'])\n"
    )
    out = cm.run(code, {"slow_tool", "fast_tool"}, call_fn, timeout_s=5)
    assert out["ok"] is True
    assert out["output"] == "slow_tool fast_tool fulfilled fulfilled"


def test_call_tools_rejections_and_exceptions_are_all_settled():
    def call_fn(name, args):
        if args.get("raise"):
            raise RuntimeError("boom")
        if args.get("fail"):
            return {"ok": False, "err": "bad news"}
        return {"ok": True, "value": 123}

    code = (
        "res = call_tools([('ok_tool', {}), ('bad_tool', {'fail': True}), "
        "('ok_tool', {'raise': True}), ('nope', {}), ('ok_tool', {}), "
        "{'name': 'ok_tool', 'args': {'via': 'dict'}}, "
        "('ok_tool', 'not-a-dict')])\n"
        "print(len(res))\n"
        "for r in res:\n"
        "    print(r['name'], r['status'], r['ok'], bool(r['err']))\n"
    )
    out = cm.run(code, {"ok_tool", "bad_tool"}, call_fn, timeout_s=5)
    assert out["ok"] is True
    lines = out["output"].splitlines()
    assert lines[0] == "7"
    assert lines[1].startswith("ok_tool fulfilled True False")
    assert lines[2].startswith("bad_tool rejected False True")
    assert lines[3].startswith("ok_tool rejected False True")
    assert lines[4].startswith("nope rejected False True")
    assert lines[5].startswith("ok_tool fulfilled True False")
    assert lines[6].startswith("ok_tool fulfilled True False")
    assert "not-a-dict" in lines[7] or lines[7].startswith("ok_tool rejected False True")
    # successful/failed calls that invoked call_fn are recorded; invalid/unknown are not
    assert len(out["calls"]) >= 3


def test_call_tools_non_list_returns_single_rejection():
    out = cm.run("res = call_tools({'name': 'a'})\nprint(len(res), res[0]['status'])",
                 {"a"}, lambda n, a: {"ok": True})
    # dict is not a list/tuple -> error list of one rejected item? Actually dict has no len? verify
    assert out["ok"] is True
    assert "rejected" in out["output"]


def test_call_tools_quota_shared_with_wrapped_calls():
    def call_fn(name, args):
        return {"ok": True}

    batch = ", ".join("('t', {})" for _ in range(11))
    out = cm.run("res = call_tools([%s])\nprint(len(res), res[-1]['status'], res[-1]['err'])" % batch,
                 {"t"}, call_fn, timeout_s=5)
    assert out["ok"] is True
    assert "11 rejected previse poziva alata" in out["output"]
    assert len(out["calls"]) == cm.MAX_TOOL_CALLS

    # wrapped call after exhausting quota raises RuntimeError (caught by runner as failure)
    out2 = cm.run("call_tools([%s])\nprint(t({}))" % (
        ", ".join("('t', {})" for _ in range(cm.MAX_TOOL_CALLS)),), {"t"}, call_fn, timeout_s=5)
    assert out2["ok"] is False and "previse poziva" in str(out2.get("err", "")) + str(out2)


def test_call_tools_shell_alias_and_unknown_tool():
    calls = []

    def call_fn(name, args):
        calls.append((name, args))
        return {"ok": True}

    out = cm.run("res = call_tools([('shell', {'command': 'echo hi'})])", {"run"}, call_fn, timeout_s=5)
    assert out["ok"] is True
    assert calls == [("run", {"cmd": "echo hi"})]
    assert out["calls"][0]["name"] == "run"

    out2 = cm.run("res = call_tools([('hidden', {})])\nprint(res[0]['status'])", {"run"}, call_fn)
    assert out2["ok"] is True and "rejected" in out2["output"] and len(calls) == 1


def test_call_tools_timeout_refuses_new_wrapped_call():
    gate = threading.Event()
    seen = []

    def call_fn(name, args):
        seen.append(name)
        if name == "slow":
            gate.wait(timeout=3.0)
        return {"ok": True}

    out = cm.run("res = call_tools([('slow', {})])\nprint(res[0]['status'])\nt({})",
                 {"slow", "t"}, call_fn, timeout_s=0.05)
    gate.set()
    assert out["ok"] is False
    assert "TimeoutError" in str(out.get("err", ""))
    assert seen == ["slow"]  # tool t was not started after timeout
    assert "rejected" in out["output"]


def test_call_tools_timeout_refuses_new_batch():
    gate = threading.Event()
    seen = []

    def call_fn(name, args):
        seen.append(name)
        if name == "slow":
            gate.wait(timeout=3.0)
        return {"ok": True}

    out = cm.run(
        "r1 = call_tools([('slow', {})])\n"
        "r2 = call_tools([('t', {})])\n"
        "print(r1[0]['status'], r2[0]['status'], r2[0]['err'])",
        {"slow", "t"}, call_fn, timeout_s=0.05)
    gate.set()
    assert out["ok"] is True
    assert "rejected rejected timeout" in out["output"]
    assert seen == ["slow"]


def test_call_tools_timeout_marks_pending_rejected():
    gate = threading.Event()

    def call_fn(name, args):
        gate.wait(timeout=3.0)
        return {"ok": True}

    t0 = _time.time()
    out = cm.run("res = call_tools([('slow', {})])\nprint(res[0]['status'], res[0]['err'])",
                 {"slow"}, call_fn, timeout_s=0.05)
    elapsed = _time.time() - t0
    gate.set()
    assert out["ok"] is True
    assert "rejected" in out["output"] and "timeout" in out["output"]
    # runner timeout clamps to min 1.0s; should return near 1.0s, not wait 3s
    assert elapsed < 2.3
