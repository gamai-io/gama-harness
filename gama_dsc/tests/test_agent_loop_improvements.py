# -*- coding: utf-8 -*-
"""Tests for PARALLEL_READONLY_P2_V1, history retention and cache-health telemetry."""
import os
import threading
import time

from gama_agent.loop import run
from gama_agent.types import LoopBudget
from gama_cache_health import CacheHealthTracker


def _llm_with_calls(calls):
    state = {"n": 0}

    def llm(messages, tools):
        state["n"] += 1
        if state["n"] == 1:
            return {"content": "", "tool_calls": calls}
        return {"content": "done", "tool_calls": []}

    return llm


def test_parallel_readonly_p2_speed_and_order(monkeypatch):
    monkeypatch.setenv("GAMA_PARALLEL_READONLY", "1")
    active = [0]
    peak = [0]
    lock = threading.Lock()

    def tool(name, args):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.25)
        with lock:
            active[0] -= 1
        return {"ok": True, "output": str(args.get("path") or "")}

    calls = [{"name": "fs_read", "args": {"path": "/tmp/p%d" % i}, "id": "c%d" % i} for i in range(4)]
    t = time.time()
    res = run("read", _llm_with_calls(calls), tool,
              budget=LoopBudget(max_steps=3, wall_s=10, tool_timeout_s=5), read_task=True)
    elapsed = time.time() - t
    assert res.tool_calls == 4
    assert peak[0] >= 2
    assert elapsed < 1.0
    assert [x["args"]["path"] for x in res.trajectory] == ["/tmp/p%d" % i for i in range(4)]


def test_mixed_read_write_stays_sequential(monkeypatch):
    monkeypatch.setenv("GAMA_PARALLEL_READONLY", "1")
    active = [0]
    peak = [0]
    lock = threading.Lock()

    def tool(name, args):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.15)
        with lock:
            active[0] -= 1
        return {"ok": True, "output": "ok"}

    calls = [{"name": "fs_read", "args": {"path": "/tmp/x"}, "id": "a"},
             {"name": "fs_write", "args": {"path": "/tmp/y", "content": "x"}, "id": "b"},
             {"name": "fs_read", "args": {"path": "/tmp/z"}, "id": "c"}]
    res = run("mixed", _llm_with_calls(calls), tool,
              budget=LoopBudget(max_steps=3, wall_s=10, tool_timeout_s=5))
    assert res.tool_calls == 3
    assert peak[0] == 1


def test_history_keeps_compaction_summary(monkeypatch):
    monkeypatch.setenv("GAMA_P2_HIST_KEEP", "32")
    seen = {}

    def llm(messages, tools):
        seen["messages"] = list(messages)
        return {"content": "ok", "tool_calls": []}

    hist = [{"role": "system", "content": "SAZETAK (auto-compact): earlier work"},
            {"role": "user", "content": "old"},
            {"role": "assistant", "content": "old answer"},
            {"role": "user", "content": "recent"}]
    res = run("continue", llm, lambda n, a: {"ok": True}, history=hist,
              budget=LoopBudget(max_steps=2, wall_s=5))
    assert res.status in ("verified", "unverified")
    contents = [m["content"] for m in seen["messages"] if m.get("role") == "system"]
    assert any(c.startswith("SAZETAK") for c in contents)


def test_cache_health_detects_sharp_drop():
    tr = CacheHealthTracker()
    assert tr.update({"prompt_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 800}}) is None
    ev = tr.update({"prompt_tokens": 1000, "prompt_tokens_details": {"cached_tokens": 100}})
    assert ev and ev["prev_hit_rate"] == 0.8 and ev["hit_rate"] == 0.1
    assert len(tr.events) == 1
