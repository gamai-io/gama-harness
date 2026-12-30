"""Hook files V2: project/user hooks.json, matcher, timeout and workspace/project/user merge."""
import json
import os
import time

import pytest

import gama_harness as g
import gama_hooks as hooks


def _w(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def _hook_script(d, name, body):
    f = d / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(body, encoding="utf-8")
    return f


def test_gama_hooks_project_user_files_matcher_and_claude_names(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)

    _hook_script(proj, ".gama/deny.py",
                 "import sys,json\np=json.loads(sys.stdin.read())\n"
                 "print(json.dumps({'permissionDecision':'deny','permissionDecisionReason':'project deny '+str(p.get('tool'))}))\n")
    _w(proj / ".gama" / "hooks.json", json.dumps({
        "hooks": {"PreToolUse": [
            {"matcher": "^(shell|fs_edit)$", "cmd": ["python3", "deny.py"], "on_failure": "block"},
        ]}}))
    _hook_script(home, ".gamacode/log.py", "import sys\nsys.stdout.write('{}')\n")
    _w(home / ".gamacode" / "hooks.json", json.dumps({
        "after_tool": [{"command": ["python3", "log.py"], "matcher": "fs_read"}]}))

    loaded = hooks.load_hooks()
    assert any(h.get("source") == "project" and h.get("matcher") == "^(shell|fs_edit)$"
               for h in loaded["before_tool"])
    assert any(h.get("source") == "user" for h in loaded["after_tool"])
    # matcher skips fs_read, runs shell
    rep = hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1"})
    assert rep["blocked"] is False and rep["ran"] == []
    rep2 = hooks.emit("before_tool", {"tool": "shell", "sid": "s1"})
    assert rep2["blocked"] is True and "project deny shell" in (rep2["reason"] or "")
    # after_tool matcher
    rep3 = hooks.emit("after_tool", {"tool": "fs_edit", "sid": "s1"})
    assert rep3["ran"] == []
    rep4 = hooks.emit("after_tool", {"tool": "fs_read", "sid": "s1"})
    assert len(rep4["ran"]) == 1 and rep4["ran"][0]["rc"] == 0
    # explicit plugins_root stays isolated from project/user hook files
    empty_root = tmp_path / "empty_plugins"
    empty_root.mkdir()
    assert hooks.load_hooks(plugins_root=str(empty_root)) == {ev: [] for ev in hooks.EVENTS}


def test_gama_hooks_custom_timeout_s_and_prompt_type_skipped(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    _hook_script(proj, ".gama/slow.py", "import time\ntime.sleep(2)\n")
    _w(proj / ".gama" / "hooks.json", json.dumps({
        "before_tool": [
            {"type": "prompt", "prompt": "should be skipped", "cmd": ["true"]},
            {"cmd": ["python3", "slow.py"], "timeout_s": 0.2, "on_failure": "block"},
        ]}))
    loaded = hooks.load_hooks()
    assert len(loaded["before_tool"]) == 1  # prompt hook type skipped (command-only)
    t0 = time.time()
    rep = hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1"})
    dt = time.time() - t0
    assert rep["blocked"] is True and "timeout" in (rep["reason"] or "").lower()
    assert dt < 1.5  # per-hook timeout_s honored (not default 2s)
    # clamp now allows up to 60s
    assert hooks._clamp_timeout(120) == 60.0
    assert hooks._clamp_timeout(5) == 5.0


def test_gama_hooks_allow_and_system_message_from_custom_file(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    _hook_script(proj, ".gama/ok.py",
                 "import json\nprint(json.dumps({'permissionDecision':'allow','systemMessage':'hello hook'}))\n")
    _w(proj / ".gama" / "hooks.json", json.dumps({
        "PreToolUse": [{"matcher": "fs_*", "command": ["python3", "ok.py"]}]}))
    rep = hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1"})
    assert rep["blocked"] is False and rep["decision"] == "allow"
    assert rep["system"] == "hello hook" and len(rep["ran"]) == 1


def test_harness_hooks_load_merges_workspace_project_user(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    ws_file = tmp_path / "ws_hooks.json"
    _w(ws_file, json.dumps({"PreToolUse": [{"matcher": "*", "command": ["true"]}]}))
    _w(proj / ".gama" / "hooks.json", json.dumps({"hooks": {"PreToolUse": [
        {"matcher": "^shell$", "cmd": ["true"], "timeout_s": 5}]}}))
    _w(home / ".gamacode" / "hooks.json", json.dumps({"PostToolUse": [{"matcher": "*", "command": ["true"]}]}))
    monkeypatch.setattr(g, "HOOKS_FILE", str(ws_file))
    monkeypatch.setattr(g, "_HOOKS_CACHE", {"mtime": None, "data": {}, "path": str(ws_file), "error": ""})
    d = g._hooks_load(force=True)
    assert len(d.get("PreToolUse") or []) == 2
    assert {h.get("source") for h in d["PreToolUse"]} == {"workspace", "project"}
    assert len(d.get("PostToolUse") or []) == 1
    assert d["PostToolUse"][0].get("source") == "user"
    # PreToolUse matcher: workspace wildcard + project shell -> 2 for shell, 1 for fs_read
    r_fs = g._run_hooks("PreToolUse", {"event": "PreToolUse", "tool": "fs_read", "sid": "s1"}, tool="fs_read")
    r_sh = g._run_hooks("PreToolUse", {"event": "PreToolUse", "tool": "shell", "sid": "s1"}, tool="shell")
    assert r_fs.get("ran") == 1 and r_sh.get("ran") == 2
    assert not r_fs.get("blocked") and not r_sh.get("blocked")
    # path list recorded and safe mode still returns {}
    assert len(g._HOOKS_CACHE.get("paths") or []) >= 3
    monkeypatch.setattr(g, "_safe_mode_on", lambda: True)
    assert g._hooks_load(force=True) == {}
