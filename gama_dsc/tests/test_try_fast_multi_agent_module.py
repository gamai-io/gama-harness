"""Offline characterization tests for gama_try_fast_multi_agent and the harness wrapper."""
import hashlib
import os
import re
import threading
import time
import types

import pytest

import gama_try_fast_multi_agent as m
import gama_harness as g

TRIGGER = "orkestriraj brief za sigurnost (analiza A, analiza B, analiza C) sa podagentima i sestre"


def _key(t):
    return hashlib.sha256(t.strip().encode("utf-8")).hexdigest()[:16]


def _ns(batch=None, llm=None, sister=None, **kw):
    calls = {"batch": [], "llm": [], "sister": [], "log": []}

    def tool_subagent_batch(args):
        calls["batch"].append(args)
        if isinstance(batch, Exception):
            raise batch
        if batch is None:
            return {"results": [{"ok": True, "say": "nalaz %d" % i, "steps": 2, "task": "t%d" % i}
                                for i in range(3)]}
        return batch

    def llm_chat(msgs, **k):
        calls["llm"].append((msgs, k))
        if isinstance(llm, Exception):
            raise llm
        if llm is None:
            return {"message": {"content": "  SINTEZA  "}}
        return llm

    def sister_agent(prompt, prefer=None, kind=None):
        calls["sister"].append((prompt, prefer, kind))
        if isinstance(sister, Exception):
            raise sister
        if sister is None:
            return {"ok": True, "out": "out-" + prefer}
        return sister

    h = types.SimpleNamespace(
        _MA_CACHE={}, _MA_INFLIGHT={}, _re=re, _sane_model=lambda x: x,
        _threading=threading, hashlib=hashlib, llm_chat=llm_chat,
        log=lambda *a, **k: calls["log"].append(a), os=os, sister_agent=sister_agent,
        time=time, tool_subagent_batch=tool_subagent_batch)
    for k, v in kw.items():
        setattr(h, k, v)
    return h, calls


def test_non_matching_and_empty_return_none():
    h, c = _ns()
    assert m.try_fast_multi_agent(h, "") is None
    assert m.try_fast_multi_agent(h, None) is None
    assert m.try_fast_multi_agent(h, "kolika je 2+2") is None
    assert m.try_fast_multi_agent(h, "orkestriraj nesto") is None  # no podagent/sestr keyword
    assert m.try_fast_multi_agent(h, "multi-agent podagent ali nemoj") is None
    assert c["batch"] == []


def test_happy_path_shape_and_cache_store():
    h, c = _ns()
    out = m.try_fast_multi_agent(h, TRIGGER)
    assert out["ok"] is True and out["say"] == "SINTEZA"
    assert out["steps"] == 1 and out["engine"] == "multi_agent" and out["fastpath"] == "multi_agent"
    assert out["fallbacks"] == 0
    assert out["sisters"] == ["SESTRA claude", "SESTRA codex"]
    assert [s["task"] for s in out["subagents"]] == ["t0", "t1", "t2"]
    assert h._MA_CACHE[_key(TRIGGER)][1] is out
    assert h._MA_INFLIGHT == {}
    tasks = c["batch"][0]["tasks"]
    assert len(tasks) == 3 and c["batch"][0]["max_steps"] == 6
    assert all(t["max_steps"] == 4 and t["isolation"] in ("none", "worktree") for t in tasks)
    assert "analiza A" in tasks[0]["task"]
    assert {s[1] for s in c["sister"]} == {"claude", "codex"}
    assert all(s[2] == "review" for s in c["sister"])


def test_default_tasks_when_no_parentheses_and_worktree_isolation():
    h, c = _ns()
    m.try_fast_multi_agent(h, "orkestriraj multi-agent podagent brief")
    tasks = c["batch"][0]["tasks"]
    assert len(tasks) == 3
    assert "izvora" in tasks[0]["task"]
    h2, c2 = _ns()
    m.try_fast_multi_agent(h2, "orkestriraj podagent (popravi kod u repo, napisi file patch, nesto drugo)")
    assert [t["isolation"] for t in c2["batch"][0]["tasks"]] == ["worktree", "worktree", "none"]


def test_cache_hit_ttl_and_miss():
    h, c = _ns()
    k = _key(TRIGGER)
    sentinel = {"cached": 1}
    h._MA_CACHE[k] = (time.time() - 10, sentinel)
    assert m.try_fast_multi_agent(h, TRIGGER) is sentinel
    assert c["batch"] == []
    h._MA_CACHE[k] = (time.time() - 901, sentinel)  # expired -> recompute
    out = m.try_fast_multi_agent(h, TRIGGER)
    assert out is not sentinel and out["ok"] is True
    assert len(c["batch"]) == 1


def test_cache_eviction_over_32():
    h, _ = _ns()
    for i in range(33):
        h._MA_CACHE["k%d" % i] = (time.time(), {})
    m.try_fast_multi_agent(h, TRIGGER)
    assert len(h._MA_CACHE) <= 17
    assert _key(TRIGGER) in h._MA_CACHE


def test_inflight_waiter_gets_result_or_none():
    h, c = _ns()
    k = _key(TRIGGER)
    ev = threading.Event()
    h._MA_INFLIGHT[k] = ev
    res = {"x": 1}

    def finish():
        time.sleep(0.05)
        h._MA_CACHE[k] = (time.time(), res)
        ev.set()
    threading.Thread(target=finish).start()
    assert m.try_fast_multi_agent(h, TRIGGER) is res
    assert c["batch"] == []
    ev2 = threading.Event()
    ev2.set()
    h2, _ = _ns()
    h2._MA_INFLIGHT[k] = ev2
    assert m.try_fast_multi_agent(h2, TRIGGER) is None


def test_batch_failures_use_llm_fallback():
    batch = {"results": [{"ok": False, "task": "a1", "err": "x"},
                         {"ok": True, "say": "  ", "task": "a2"},
                         {"ok": True, "say": "dobro", "task": "a3", "steps": 1}]}
    h, c = _ns(batch=batch, sister={"ok": False})
    out = m.try_fast_multi_agent(h, TRIGGER)
    assert out["fallbacks"] == 2 and out["sisters"] == []
    # 2 fallback calls + 1 synth
    assert len(c["llm"]) == 3
    body = c["llm"][-1][0][1]["content"]
    assert "LLM fallback" in body and "PODAGENT [a3]" in body
    assert c["llm"][-1][1]["timeout"] == 45


def test_llm_fallback_error_recorded_then_synth():
    h, c = _ns(batch={"results": [{"ok": False, "task": "z"}]}, llm=RuntimeError("boom"))
    assert m.try_fast_multi_agent(h, TRIGGER) is None  # synth raises -> None
    assert h._MA_INFLIGHT == {}


def test_empty_everything_returns_none_and_releases_inflight_on_error():
    h, _ = _ns(batch={"results": []}, sister={"ok": False})
    assert m.try_fast_multi_agent(h, TRIGGER) is None
    h2, _ = _ns(batch=RuntimeError("x"))
    assert m.try_fast_multi_agent(h2, TRIGGER) is None
    assert h2._MA_INFLIGHT == {}


def test_empty_synthesis_returns_none():
    h, _ = _ns(llm={"message": {"content": "   "}})
    assert m.try_fast_multi_agent(h, TRIGGER) is None


def test_sister_exception_is_tolerated():
    h, _ = _ns(sister=RuntimeError("down"))
    out = m.try_fast_multi_agent(h, TRIGGER)
    assert out["ok"] is True and out["sisters"] == []


def test_say_truncated():
    h, _ = _ns(llm={"message": {"content": "x" * 20000}})
    assert len(m.try_fast_multi_agent(h, TRIGGER)["say"]) == 14000


def test_harness_wrapper_delegates(monkeypatch):
    if getattr(g.try_fast_multi_agent, "__name__", "") != "try_fast_multi_agent":
        pytest.skip("external profile overrides try_fast_multi_agent")
    seen = {}

    def fake(harness, text):
        seen["a"] = (harness, text)
        return {"ok": "sentinel"}
    monkeypatch.setattr(g, "try_fast_multi_agent_core", fake)
    assert g.try_fast_multi_agent("abc") == {"ok": "sentinel"}
    assert seen["a"][0] is g and seen["a"][1] == "abc"


def test_harness_wrapper_nonmatching_none():
    assert g.try_fast_multi_agent("obicno pitanje o vremenu") is None
