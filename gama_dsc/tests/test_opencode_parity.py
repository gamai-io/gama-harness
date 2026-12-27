# -*- coding: utf-8 -*-
import json
import time

import gama_harness as g


def test_subagent_default_depth_two_and_guard(monkeypatch):
    assert g._SUBAGENT_MAX_DEPTH >= 2
    monkeypatch.setattr(g, "_SUBAGENT_MAX_DEPTH", 2)
    monkeypatch.setattr(g, "_external_profile", lambda: True)
    old = getattr(g._SUB_DEPTH, "d", 0)
    g._SUB_DEPTH.d = 2
    try:
        r = g.tool_subagent("x")
        assert r.get("guard") == "recursion"
        rb = g.tool_subagent_batch({"tasks": ["x"]})
        assert rb.get("guard") == "recursion"
    finally:
        g._SUB_DEPTH.d = old


def test_schedule_edit_run_now_and_timeout(tmp_path, monkeypatch):
    sched = tmp_path / "_schedule.json"
    monkeypatch.setattr(g, "_NT3_SCHED", str(sched))
    monkeypatch.setattr(g, "_NT3_SCHED_STARTED", [True])
    seen = []

    def fake_exec(tool, args):
        seen.append((tool, args))
        return {"ok": True, "say": "ran:" + str(args.get("q"))}

    monkeypatch.setattr(g, "exec_tool", fake_exec)
    r = g._nt3_schedule({"action": "add", "name": "t1", "tool": "calc",
                         "args": {"q": "a"}, "every_s": 3600, "timeout_s": 30})
    assert r.get("ok") and not r.get("dedup")
    next_ts = r["job"]["next_ts"]
    assert r["job"]["timeout_s"] == 30 and r["job"]["history"] == []

    r2 = g._nt3_schedule({"action": "run_now", "name": "t1"})
    assert r2.get("ok") and r2.get("started")
    end = time.time() + 5
    jobs = []
    while time.time() < end:
        jobs = g._nt3_schedule({"action": "list"})["jobs"]
        if jobs and jobs[0].get("run_count") == 1:
            break
        time.sleep(0.05)
    assert len(jobs) == 1
    j = jobs[0]
    assert j["run_count"] == 1 and j["last_ok"] is True
    assert j["last_out"].startswith("ran:")
    assert j["history"] and j["history"][-1]["manual"] is True
    assert abs(float(j["next_ts"]) - float(next_ts)) < 1e-6
    created = j["created"]

    r3 = g._nt3_schedule({"action": "edit", "name": "t1", "text": "new task",
                          "tool": "", "timeout_s": 10})
    assert r3.get("ok") and r3["job"]["text"] == "new task" and r3["job"]["tool"] == ""
    j2 = g._nt3_schedule({"action": "list"})["jobs"][0]
    assert j2["created"] == created and j2["run_count"] == 1 and len(j2["history"]) == 1
    assert abs(float(j2["next_ts"]) - float(next_ts)) < 1e-6
    assert j2["timeout_s"] == 10


def test_monolith_compaction_official_thresholds(monkeypatch):
    monkeypatch.delenv("GAMA_COMPACT_PCT", raising=False)
    monkeypatch.delenv("GAMA_COMPACT_TOKENS", raising=False)
    assert g._context_window("gpt-6.1-sol") == 500000
    assert g._context_window("gpt-6.2-terra") == 500000
    assert g._compact_threshold("claude-sonnet-5") == 367000
    monkeypatch.setenv("GAMA_COMPACT_PCT", "0.5")
    assert g._compact_threshold("claude-sonnet-5") == 500000


def test_mcp_http_endpoints_registered():
    import pathlib
    src = pathlib.Path(g.__file__).read_text(encoding="utf-8", errors="replace")
    for path in ('"/mcp/resources"', '"/mcp/resource"', '"/mcp/prompts"',
                 '"/mcp/prompt"', '"/mcp/skills"', '"/mcp/skill"'):
        assert path in src
