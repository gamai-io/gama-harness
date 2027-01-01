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
    from gama_core.web import handler_paths
    src = pathlib.Path(g.__file__).read_text(encoding="utf-8", errors="replace")
    src += pathlib.Path(handler_paths.__file__).read_text(encoding="utf-8", errors="replace")
    for path in ('"/mcp/resources"', '"/mcp/resource"', '"/mcp/prompts"',
                 '"/mcp/prompt"', '"/mcp/skills"', '"/mcp/skill"'):
        assert path in src


def test_schedule_mcp_event_trigger(tmp_path, monkeypatch):
    sched = tmp_path / "_schedule.json"
    monkeypatch.setattr(g, "_NT3_SCHED", str(sched))
    monkeypatch.setattr(g, "_NT3_SCHED_STARTED", [True])
    calls = []

    def fake_exec(tool, args):
        calls.append((tool, args))
        return {"ok": True, "say": "event-ran"}

    monkeypatch.setattr(g, "exec_tool", fake_exec)

    class FakeMgr:
        def __init__(self):
            self.events = [{"method": "notifications/tools/list_changed", "server": "srv", "ts": time.time()}]
            self.drains = 0

        def drain_notifications(self):
            self.drains += 1
            ev = self.events
            self.events = []
            return ev

    fm = FakeMgr()
    monkeypatch.setattr(g, "_MCPM", [fm])
    r = g._nt3_schedule({"action": "add", "name": "ev1", "tool": "calc", "args": {"q": "ev"},
                         "event": "mcp:srv:notifications/tools/list_changed"})
    assert r.get("ok") and r["job"]["event"] == "mcp:srv:notifications/tools/list_changed"
    assert r["job"]["timer"] is False
    out = g._nt3_sched_tick()
    assert out is None or out.get("ok") is not False
    jobs = g._nt3_schedule({"action": "list"})["jobs"]
    assert jobs[0]["run_count"] == 1 and calls and calls[0][0] == "calc"
    # no new notifications -> event-only job must not run again
    g._nt3_sched_tick()
    jobs = g._nt3_schedule({"action": "list"})["jobs"]
    assert jobs[0]["run_count"] == 1 and len(calls) == 1 and fm.drains >= 2


def test_http_hook_synthetic_response(monkeypatch):
    import json as _json
    import gama_http_hooks as hh
    monkeypatch.setenv("GAMA_HTTP_HOOKS", "1")
    monkeypatch.setattr(hh, "dispatch", lambda *a, **k: {
        "handled": True, "errors": [],
        "response": {"status": 200, "headers": {"x-hook": "1"},
                     "body": {"choices": [{"message": {"content": "hooked"}}]}}})
    body = {"model": "m", "messages": [{"role": "user", "content": "hi"}]}
    r = g._llm_post("https://example.invalid/v1/chat/completions", body, {"Authorization": "Bearer x"}, 5)
    assert r.status_code == 200 and r.json()["choices"][0]["message"]["content"] == "hooked"
    assert r.headers.get("x-hook") == "1"
    assert any("hooked" in ln for ln in r.iter_lines(decode_unicode=True))
    r2 = g._llm_post_stream("https://example.invalid/v1/chat/completions", body, {}, 5)
    assert r2.status_code == 200 and r2.json()["choices"][0]["message"]["content"] == "hooked"


def test_harness_llm_post_media_recovery(monkeypatch):
    import json as _json
    calls = []

    class Resp:
        def __init__(self, code, text):
            self.status_code = code
            self.text = text
            self.headers = {}
            self.encoding = None

        def json(self):
            return _json.loads(self.text)

    def fake_post(url, json=None, headers=None, timeout=None, **kw):
        calls.append(json)
        if len(calls) == 1:
            return Resp(413, "payload too large")
        return Resp(200, '{"ok": true}')

    monkeypatch.setattr(g.requests, "post", fake_post)
    body = {"model": "m", "messages": [
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 200}}]},
        {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + "B" * 20}}]},
    ]}
    r = g._llm_post("https://example.invalid/v1/chat/completions", body, {}, 5)
    assert r.status_code == 200 and len(calls) == 2
    media = [p for m in calls[1]["messages"] if isinstance(m.get("content"), list)
             for p in m["content"] if p.get("type") == "image_url"]
    assert len(media) == 1


def test_agent_loop_media_recovery_and_persistent(monkeypatch):
    from gama_agent import loop as loop_mod
    from gama_agent.types import LoopBudget
    monkeypatch.delenv("GAMA_PERSISTENT", raising=False)

    # media recovery: 413 from llm_fn, older inline image trimmed on retry
    calls_media = []

    def llm_media(messages, tools):
        calls_media.append(1)
        if len(calls_media) == 1:
            messages.append({"role": "user", "content": [
                {"type": "text", "text": "old"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 1000}}]})
            messages.append({"role": "user", "content": [
                {"type": "text", "text": "new"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "B" * 100}}]})
            raise RuntimeError("Error code: 413 - Payload too large")
        found = [p for m in messages if isinstance(m.get("content"), list)
                 for p in m["content"] if p.get("type") == "image_url"]
        assert len(found) == 1
        return {"content": "recovered"}

    events = []
    res = loop_mod.run("check media", llm_media, lambda n, a: {"ok": True},
                       budget=LoopBudget(max_steps=3, wall_s=30), emit=lambda e, d: events.append((e, d)))
    assert len(calls_media) >= 2 and "recovered" in res.answer
    assert any(e == "media_recovery" for e, _ in events)

    # persistent mode continues after an unverified answer, non-persistent stops
    calls_p = []

    def llm_plain(messages, tools):
        calls_p.append(messages[-1].get("content") if messages else "")
        return {"content": "draft answer without proof"}

    r1 = loop_mod.run("task", llm_plain, lambda n, a: {"ok": True},
                      budget=LoopBudget(max_steps=3, wall_s=60, persistent=False),
                      code_task=True, write_intent=True)
    assert len(calls_p) == 1
    calls_p.clear()
    ev2 = []
    r2 = loop_mod.run("task", llm_plain, lambda n, a: {"ok": True},
                      budget=LoopBudget(max_steps=3, wall_s=60, persistent=True),
                      code_task=True, write_intent=True, emit=lambda e, d: ev2.append((e, d)))
    assert len(calls_p) >= 2
    assert any(e == "persistent_continue" for e, _ in ev2)


def test_new_modules_listed_in_pyproject():
    import pathlib
    src = pathlib.Path(g.__file__).with_name("pyproject.toml").read_text(encoding="utf-8")
    for mod in ("gama_media_recovery", "gama_http_hooks", "gama_persistent"):
        assert '"%s"' % mod in src


def test_code_mode_output_cap_and_media_token_budget(monkeypatch):
    import time as _t
    monkeypatch.delenv("GAMA_CODE_MODE_OUTPUT_MAX", raising=False)
    big = "x" * 1200000
    r = g._nt3_code_pack(big, "", 0, "/tmp", [], _t.time(), 60)
    assert r.get("stdout_truncated") is True
    assert len(r.get("stdout") or "") <= 1048576 + 100
    assert "truncated" in (r.get("stdout") or "")[:120]
    small = "ok\n" * 1000
    r2 = g._nt3_code_pack(small, "", 0, "/tmp", [], _t.time(), 60)
    assert r2.get("stdout_truncated") is False and r2.get("stdout") == small
    # dedicated media token budget: huge inline image must not count as megabytes of tokens
    import gama_compaction as gc
    img = [{"role": "user", "content": [
        {"type": "text", "text": "describe"},
        {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 800000}}]}]
    tk = gc.estimate_tokens(img)
    assert 1000 <= tk <= 1100
    txt = gc.estimate_tokens([{"role": "user", "content": "x" * 4000}])
    assert txt >= 1000


def test_subagent_spend_snapshot(monkeypatch):
    monkeypatch.setattr(g, "_SUBAGENT_SPEND", {"calls": 0, "prompt_tokens": 0,
                                               "completion_tokens": 0, "cache_hit_tokens": 0,
                                               "cost_usd": 0.0, "top_cost_usd": 0.0})
    g._subagent_spend_add({"prompt_tokens": 100, "completion_tokens": 50,
                           "cache_hit_tokens": 40, "cost_usd": 0.012})
    s = g._subagent_spend_snapshot()
    assert s["calls"] == 1 and s["tokens"] == 150 and s["cache_hit_rate"] == 0.4
    assert abs(s["cost_usd"] - 0.012) < 1e-9


def test_mcp_oauth_invalidate_action_registered():
    src = __import__("pathlib").Path(g.__file__).read_text(encoding="utf-8", errors="replace") + "\n" + (
        __import__("pathlib").Path(g.__file__).resolve().parent / "gama_core" / "tools" / "tool_catalog.py"
    ).read_text(encoding="utf-8", errors="replace")
    assert "status|start|complete|refresh|invalidate" in src
    import gama_mcp_oauth as mo
    assert callable(getattr(mo, "invalidate", None))
    assert callable(getattr(mo, "access_token", None))


def test_loop_condenser_prefix_guard_and_permission_profile(monkeypatch):
    from gama_agent import loop as loop_mod
    from gama_agent.types import LoopBudget
    import gama_permission_modes as pm
    monkeypatch.setenv("GAMA_CONDENSER", "1")
    monkeypatch.setenv("GAMA_CONDENSER_STRATEGY", "recent_n")
    hist = []
    for i in range(6):
        hist.append({"role": "user", "content": "old user %d " % i + "x" * 120})
        hist.append({"role": "assistant", "content": "old assistant %d " % i + "y" * 120})
    ev = []
    res = loop_mod.run("task", lambda msgs, tools: {"content": "done"},
                       lambda n, a: {"ok": True}, budget=LoopBudget(max_steps=2, wall_s=30,
                                                                    max_ctx_chars=100, keep_recent=2),
                       hint="stable system prompt", history=hist, emit=lambda e, d: ev.append((e, d)))
    assert any(e == "condenser" for e, _ in ev)

    calls = [0]
    ev2 = []

    def llm_mut(messages, tools):
        calls[0] += 1
        if calls[0] == 1:
            messages[0]["content"] = str(messages[0].get("content") or "") + " MUTATED"
            return {"content": "", "tool_calls": [{"id": "c1", "name": "fs_read", "args": {"path": "/x"}}]}
        return {"content": "done"}

    res2 = loop_mod.run("task", llm_mut, lambda n, a: {"ok": True, "output": "x"},
                        budget=LoopBudget(max_steps=3, wall_s=30), hint="stable prefix",
                        emit=lambda e, d: ev2.append((e, d)))
    assert calls[0] >= 2 and any(e == "cache_prefix_changed" for e, _ in ev2)

    prof = pm.resolve_profile("plan")
    assert prof.get("ok") and prof["network"] is False and prof["write"] is False
    child = pm.resolve_child_profile(prof, kind="plugin")
    assert child.get("ok") and child["network"] is False and child["write"] is False


def test_loop_llm_summary_condenser_wiring(monkeypatch):
    from gama_agent import loop as loop_mod
    from gama_agent.types import LoopBudget
    monkeypatch.setenv("GAMA_CONDENSER", "1")
    monkeypatch.setenv("GAMA_CONDENSER_STRATEGY", "llm_summary")
    monkeypatch.setenv("GAMA_CONDENSER_LLM", "1")
    hist = []
    for i in range(6):
        hist.append({"role": "user", "content": "old user %d " % i + "x" * 120})
        hist.append({"role": "assistant", "content": "old assistant %d " % i + "y" * 120})
    calls = []
    ev = []

    def fake_llm(messages, tools):
        first = str((messages[0] if messages else {}).get("content") or "")
        if first.startswith("Summarize the conversation segment"):
            calls.append("sum")
            return {"content": "bounded summary", "usage": {"total_tokens": 7}}
        calls.append("main")
        return {"content": "done"}

    res = loop_mod.run("task", fake_llm, lambda n, a: {"ok": True},
                       budget=LoopBudget(max_steps=2, wall_s=30, max_ctx_chars=100, keep_recent=2),
                       history=hist, emit=lambda e, d: ev.append((e, d)))
    assert "sum" in calls and "main" in calls
    assert any(e == "condenser" and d.get("strategy") == "llm_summary" for e, d in ev)
