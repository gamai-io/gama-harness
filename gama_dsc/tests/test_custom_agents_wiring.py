"""Custom subagent definitions (agents/*.md) wired into agent_types and tool_subagent."""
import pytest

import gama_harness as g


def _setup(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    home = tmp_path / "home"
    proj.mkdir()
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    (proj / ".gama" / "agents").mkdir(parents=True)
    (home / ".gamacode" / "agents").mkdir(parents=True)
    (proj / ".gama" / "agents" / "reviewer.md").write_text(
        "---\nname: reviewer\n"
        "description: Reviews code changes\n"
        "tools: fs_read, fs_grep, git\n"
        "model: deepseek-flash\n"
        "---\nYou review code carefully and report findings.\n", encoding="utf-8")
    (home / ".gamacode" / "agents" / "auditor.md").write_text(
        "---\ndescription: Audits security\n---\nAudit for security issues.\n", encoding="utf-8")
    return proj, home


def test_agent_types_all_includes_project_and_user_agents(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    types = g._agent_types_all()
    by = {t.get("type"): t for t in types}
    assert {"explore", "plan", "general", "verify", "reviewer", "auditor"} <= set(by)
    rv = by["reviewer"]
    assert rv.get("custom") is True
    assert rv.get("use") == "Reviews code changes"
    assert rv.get("tools") == ["fs_read", "fs_grep", "git"]
    assert rv.get("model") == "deepseek-flash"
    assert "You review code" in rv.get("prompt", "")
    assert by["auditor"].get("source") == "user"
    # agent_types tool returns combined list
    out = g.exec_tool_core("agent_types", {})
    names = {t.get("type") for t in out.get("types") or []}
    assert "reviewer" in names and "auditor" in names and "explore" in names
    assert out.get("count") == len(out.get("types") or [])


def test_tool_subagent_applies_custom_prompt_model_and_tools(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    captured = {}

    def fake_bounded(text, sid, max_steps, model=None, timeout=None):
        captured.update({"text": text, "sid": sid, "model": model, "max_steps": max_steps,
                         "spec": getattr(g._TOOLSPEC_TLS, "raw", None)})
        return {"ok": True, "say": "review done", "steps": 1, "engine": "fake", "trajectory": []}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_budget_precheck", lambda *a, **k: None)
    monkeypatch.setattr(g, "_grant_set", lambda *a, **k: True)
    r = g.tool_subagent("review app.py", agent="reviewer", max_steps=1)
    try:
        assert r.get("ok") is True, r
        assert captured["model"] == "deepseek-flash"
        assert "You review code carefully" in captured["text"]
        assert "[AGENT_PROFILE reviewer]" in captured["text"]
        assert r.get("tools_restricted") is True
        spec = str(captured.get("spec") or "")
        assert "fs_read" in spec and "fs_grep" in spec and "git" in spec
    finally:
        try:
            g._ACTIVE_SUBS.pop(r.get("sub_sid") or "", None)
        except Exception:
            pass


def test_unknown_agent_falls_back_to_general_without_custom_profile(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    captured = {}

    def fake_bounded(text, sid, max_steps, model=None, timeout=None):
        captured.update({"text": text, "model": model})
        return {"ok": True, "say": "ok", "steps": 1, "engine": "fake", "trajectory": []}

    monkeypatch.setattr(g, "_run_agent_bounded", fake_bounded)
    monkeypatch.setattr(g, "_budget_precheck", lambda *a, **k: None)
    monkeypatch.setattr(g, "_grant_set", lambda *a, **k: True)
    r = g.tool_subagent("hello", agent="does-not-exist", max_steps=1)
    try:
        assert r.get("ok") is True, r
        assert "[AGENT_PROFILE" not in captured["text"]
    finally:
        try:
            g._ACTIVE_SUBS.pop(r.get("sub_sid") or "", None)
        except Exception:
            pass
