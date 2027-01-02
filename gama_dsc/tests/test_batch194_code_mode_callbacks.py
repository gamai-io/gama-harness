"""Batch 194 offline tests: opt-in Code Mode agent()/llm() callbacks."""
import contextvars
import threading
import time
import types
from pathlib import Path

import pytest

import gama_code_mode as cm
from gama_core.agent import code_mode_callbacks as cbc


def test_defaults_unchanged_and_callbacks_require_optin(monkeypatch):
    monkeypatch.delenv("GAMA_CODE_MODE_LAZY", raising=False)
    tools = [{"type": "function", "function": {"name": "fs_read", "description": "r"}}]
    sysmsg = cm.build_messages("goal", tools)[0]["content"]
    assert "agent(" not in sysmsg and "llm(" not in sysmsg
    ok, err, used = cm.validate("agent('x')", {"fs_read"})
    assert not ok and "callback nije omogucen" in err and used == []
    ok2, err2, _ = cm.validate("llm('x')", {"fs_read"})
    assert not ok2 and "llm()" in err2
    r = cm.run("agent('x')", {"fs_read"}, lambda n, a: {"ok": True})
    assert r["ok"] is False and "nije dostupna" in r["err"]
    # enabled subset
    def cb(**kw):
        return {"ok": True}
    ok3, err3, used3 = cm.validate("agent('x')", {"fs_read"}, callbacks={"agent": cb})
    assert ok3 and err3 == "" and used3 == []
    ok4, err4, _ = cm.validate("llm('x')", {"fs_read"}, callbacks={"agent": cb})
    assert not ok4 and "llm()" in err4
    # prompt mentions only enabled helpers in both small and large modes
    p_small = cm.build_messages("goal", tools, callbacks={"agent": cb})[0]["content"]
    assert "agent(" in p_small and "llm(" not in p_small and "search_tools" not in p_small
    big = [{"type": "function", "function": {"name": "t%d" % i, "description": "d"}} for i in range(30)]
    p_big = cm.build_messages("goal", big, callbacks={"agent": cb, "llm": cb})[0]["content"]
    assert "agent(" in p_big and "llm(" in p_big and "Pinned tools" in p_big
    # unknown callback key fails closed
    rbad = cm.run("print(1)", set(), lambda n, a: {}, callbacks={"bogus": cb})
    assert rbad["ok"] is False and "nepoznat" in rbad["err"]


def test_callbacks_execute_record_calls_and_share_thread():
    seen = []
    def llm(prompt, system=None, model=None, timeout_s=None):
        seen.append(("llm", prompt, system, model, timeout_s, threading.get_ident(), contextvars.copy_context().get(var)))
        return {"ok": True, "text": "hello-" + prompt}
    def agent(task, agent=None, model=None, max_steps=None, timeout_s=None):
        seen.append(("agent", task, agent, model, max_steps, timeout_s))
        return {"ok": True, "say": "did " + task, "sub_sid": "sub-1", "steps": 2}
    var = contextvars.ContextVar("v", default="none")
    tok = var.set("ctx-ok")
    try:
        code = ("r = llm('hi', system='s', model='m')\n"
                "print(r['text'])\n"
                "a = agent('do it', agent='explore', max_steps=3)\n"
                "print(a['say'])")
        out = cm.run(code, set(), lambda n, a: {"ok": True}, callbacks={"llm": llm, "agent": agent})
    finally:
        var.reset(tok)
    assert out["ok"], out
    assert "hello-hi" in out["output"] and "did do it" in out["output"]
    assert [c["name"] for c in out["calls"]] == ["llm", "agent"]
    assert all(c.get("callback") is True and c["ok"] for c in out["calls"])
    assert out["tools_used"] == ["agent", "llm"]
    assert seen[0][1:5] == ("hi", "s", "m", seen[0][4]) or seen[0][1:4] == ("hi", "s", "m")
    assert seen[0][5] == threading.get_ident() and seen[0][6] == "ctx-ok"
    assert seen[0][4] > 0
    assert seen[1][1:5] == ("do it", "explore", None, 3)
    # agent timeout_s present
    assert len(seen[1]) == 6 and seen[1][5] > 0


def test_callback_errors_invalid_args_and_non_dict_result():
    def boom(**kw):
        raise RuntimeError("kaput")
    def plain(**kw):
        return "plain-value"
    out = cm.run("r = llm()\nprint(r['err'])", set(), lambda n, a: {}, callbacks={"llm": boom})
    assert out["ok"] and "callback llm" in out["output"] and "kaput" in out["output"]
    assert out["calls"] and out["calls"][0]["ok"] is False
    out2 = cm.run("r = llm('x')\nprint(r['ok'])", set(), lambda n, a: {}, callbacks={"llm": plain})
    assert out2["ok"] and out2["output"].strip() == "True"
    assert out2["calls"][0]["ok"] is True
    out3 = cm.run("r = llm('x', bogus=1)\nprint(r['err'])", set(), lambda n, a: {},
                  callbacks={"llm": plain})
    assert out3["ok"] and "nepoznat argument" in out3["output"]
    # callbacks are not allowed inside call_tools
    out4 = cm.run("print(call_tools([('llm', {'prompt': 'x'})]))", set(), lambda n, a: {},
                  callbacks={"llm": plain})
    assert out4["ok"] and "callback nije dozvoljen" in out4["output"]


def test_callback_quota_and_validation():
    calls = []
    def llm(prompt, system=None, model=None, timeout_s=None):
        calls.append(prompt)
        return {"ok": True, "text": "ok"}
    code = "for i in range(11):\n    llm('x')"
    out = cm.run(code, set(), lambda n, a: {"ok": True}, callbacks={"llm": llm})
    assert out["ok"] is False and "previse poziva" in out["err"]
    assert len(calls) == cm.MAX_TOOL_CALLS
    # malformed callbacks fail closed
    bad = cm.run("print(1)", set(), lambda n, a: {}, callbacks=["not", "dict"])
    assert bad["ok"] is False and "dict" in bad["err"]
    bad2 = cm.run("print(1)", set(), lambda n, a: {}, callbacks={"llm": "nope"})
    assert bad2["ok"] is False and "pozivljiv" in bad2["err"]


def _fake_h():
    seen = {}
    def llm_chat(msgs, **kw):
        seen["llm"] = (msgs, kw)
        return {"ok": True, "message": {"content": "odgovor"}, "model": "m1", "usage": {"prompt_tokens": 3}}
    def exec_tool(name, args):
        seen["sub"] = (name, dict(args))
        return {"ok": True, "say": "summary-text", "steps": 2, "sub_sid": "sub-x",
                "status": "done", "usage": {"prompt_tokens": 5, "cost_usd": 0.01}}
    return types.SimpleNamespace(
        _external_profile=lambda: False,
        _toolset_allowed=lambda n: True,
        llm_chat=llm_chat,
        exec_tool=exec_tool,
    ), seen


def test_host_callbacks_llm_and_agent(monkeypatch):
    h, seen = _fake_h()
    monkeypatch.delenv("GAMA_CODE_MODE_CALLBACKS", raising=False)
    assert cbc.callbacks_for_harness(h) is None
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "llm")
    cbs = cbc.callbacks_for_harness(h)
    assert set(cbs) == {"llm"}
    r = cbs["llm"]("pitanje", system="sys", model="m", timeout_s=10.5)
    assert r["ok"] and r["text"] == "odgovor"
    msgs, kw = seen["llm"]
    assert msgs[-1] == {"role": "user", "content": "pitanje"}
    assert msgs[0]["role"] == "system"
    assert kw == {"tools": None, "timeout": 10.5, "temperature": 0.0, "model": "m"}
    monkeypatch.setenv("GAMA_CODE_MODE_CALLBACKS", "all")
    cbs2 = cbc.callbacks_for_harness(h)
    assert set(cbs2) == {"llm", "agent"}
    ra = cbs2["agent"]("zadatak", agent="explore", max_steps=99, timeout_s=5.0)
    assert ra["ok"] and ra["say"] == "summary-text" and ra["sub_sid"] == "sub-x"
    assert ra["usage"]["prompt_tokens"] == 5
    tool_name, kw2 = seen["sub"]
    assert tool_name == "subagent" and kw2["task"] == "zadatak" and kw2["agent"] == "explore"
    assert kw2["max_steps"] == 20 and kw2["_deadline_ts"] > time.time()
    # tiny timeout is not extended to 1s; gate errors fail closed
    cbs2["llm"]("x", timeout_s=0.05)
    assert seen["llm"][1]["timeout"] == 0.05
    h._external_profile = lambda: True
    assert cbc.callbacks_for_harness(h) is None
    h._external_profile = lambda: (_ for _ in ()).throw(RuntimeError("gate"))
    assert cbc.callbacks_for_harness(h) is None
    h._external_profile = lambda: False
    h.llm_chat = lambda *a, **k: {"ok": False, "budget_precheck": True}
    assert cbs2["llm"]("x") == {"ok": False, "err": "budget_precheck", "budget_precheck": True}
    h._toolset_allowed = lambda n: False
    assert cbs2["agent"]("x")["ok"] is False and "nije dozvoljen" in cbs2["agent"]("x")["err"]
    h._toolset_allowed = lambda n: (_ for _ in ()).throw(RuntimeError("boom"))
    assert cbs2["agent"]("x")["ok"] is False and "nije dostupna" in cbs2["agent"]("x")["err"]
    # wiring marker + subprocess surface unchanged
    src = (Path(__file__).resolve().parents[2] / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8")
    assert "CODE_MODE_CALLBACKS_V1" in src and "callbacks=_cm_callbacks" in src
    from gama_core.runtime import harness_state
    assert "agent" not in harness_state._NT3_CODE_ALLOW and "llm" not in harness_state._NT3_CODE_ALLOW
