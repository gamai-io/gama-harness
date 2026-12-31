"""Folder-interop hooks: Claude/Codex settings.json/hooks.json nested format.
All HOME/cwd/config dirs are temp; harmless python scripts only."""
import json
import os
import shlex
import sys
import types

import pytest

import gama_harness as g
import gama_hooks as hooks
import gama_hooks_norm as ghn


def _w(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return p


@pytest.fixture
def env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    proj = tmp_path / "proj"
    home.mkdir()
    proj.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("GAMA_HOOKS_FILES", raising=False)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    monkeypatch.setenv("GAMA_HOOKS_PROJECT_CONFIGS", "1")
    monkeypatch.chdir(proj)
    return types.SimpleNamespace(tmp=tmp_path, home=home, proj=proj)


def _paths():
    return [p for p, _s in hooks._custom_hook_paths()]


def _real(p):
    return os.path.realpath(str(p))


# ---------- 1) gama_hooks ----------

def test_custom_hook_paths_include_settings_and_codex(env):
    files = [
        env.proj / ".claude" / "settings.json",
        env.proj / ".claude" / "settings.local.json",
        env.proj / ".codex" / "hooks.json",
        env.home / ".claude" / "settings.json",
        env.home / ".claude" / "settings.local.json",
        env.home / ".codex" / "hooks.json",
    ]
    for f in files:
        _w(f, {})
    got = _paths()
    for f in files:
        assert _real(f) in got
    srcs = dict(hooks._custom_hook_paths())
    assert srcs[_real(files[0])] == "project" and srcs[_real(files[3])] == "user"


def test_custom_hook_paths_missing_files_skipped(env):
    assert _paths() == []


def test_project_settings_require_explicit_opt_in(env, monkeypatch):
    _w(env.proj / ".claude" / "settings.json", {})
    _w(env.proj / ".codex" / "hooks.json", {})
    _w(env.home / ".claude" / "settings.json", {})
    monkeypatch.delenv("GAMA_HOOKS_PROJECT_CONFIGS", raising=False)
    got = _paths()
    assert _real(env.proj / ".claude" / "settings.json") not in got
    assert _real(env.proj / ".codex" / "hooks.json") not in got
    assert _real(env.home / ".claude" / "settings.json") in got
    monkeypatch.setenv("GAMA_HOOKS_PROJECT_CONFIGS", "1")
    got2 = _paths()
    assert _real(env.proj / ".claude" / "settings.json") in got2
    assert _real(env.proj / ".codex" / "hooks.json") in got2


def test_custom_hook_paths_env_config_dirs(env, monkeypatch):
    cc = env.tmp / "cc"
    cx = env.tmp / "cx"
    _w(cc / "settings.json", {})
    _w(cc / "settings.local.json", {})
    _w(cx / "hooks.json", {})
    _w(env.home / ".claude" / "settings.json", {})  # default dir must be ignored
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(cc))
    monkeypatch.setenv("CODEX_HOME", str(cx))
    got = _paths()
    assert _real(cc / "settings.json") in got
    assert _real(cc / "settings.local.json") in got
    assert _real(cx / "hooks.json") in got
    assert _real(env.home / ".claude" / "settings.json") not in got


def test_load_nested_claude_flatten_matcher_args_timeout_onfailure(env):
    script = _w(env.proj / "hook.py", "import sys\nsys.stdout.write('{}')\n")
    _w(env.proj / ".claude" / "settings.json", {"hooks": {
        "PreToolUse": [{"matcher": "Bash|fs_.*", "hooks": [
            {"type": "command", "command": sys.executable, "args": [str(script), "--flag"],
             "timeout": 5, "onFailure": "BLOCK"},
            {"type": "command", "command": sys.executable, "args": [str(script)], "timeout": 999,
             "matcher": "own"},
        ]}],
        "PostToolUse": [{"hooks": [{"type": "command", "command": [sys.executable, str(script)]}]}],
    }})
    loaded = hooks.load_hooks()
    pre = loaded["before_tool"]
    assert len(pre) == 2
    a, b = pre
    assert a["matcher"] == "Bash|fs_.*"
    assert a["cmd"] == [sys.executable, str(script), "--flag"]
    assert a["timeout_s"] == 5.0
    assert a["on_failure"] == "block"
    assert a["source"] == "project"
    assert b["matcher"] == "own"
    assert b["timeout_s"] == hooks._clamp_timeout(999) <= 60.0
    post = loaded["after_tool"]
    assert len(post) == 1 and post[0]["matcher"] == "" and post[0]["on_failure"] == ""
    assert post[0]["timeout_s"] is None


def test_on_failure_invalid_becomes_empty(env):
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": [sys.executable, "x.py"], "onFailure": "explode"}]}]}})
    h = hooks.load_hooks()["before_tool"]
    assert len(h) == 1 and h[0]["on_failure"] == ""


def test_user_prompt_event_aliases(env):
    _w(env.proj / ".claude" / "settings.json", {"hooks": {
        "UserPromptSubmit": [{"hooks": [{"type": "command", "command": [sys.executable, "a.py"]}]}],
        "UserPromptExpansion": [{"hooks": [{"type": "command", "command": [sys.executable, "b.py"]}]}],
    }})
    up = hooks.load_hooks()["user_prompt"]
    assert [h["cmd"][-1] for h in up] == ["a.py"]
    assert hooks._norm_hook_event("UserPromptSubmit") == "user_prompt"
    assert hooks._norm_hook_event("UserPromptExpansion") == ""


def test_prompt_agent_types_skipped(env):
    _w(env.proj / ".codex" / "hooks.json", {"hooks": {"PreToolUse": [{"matcher": "x", "hooks": [
        {"type": "prompt", "prompt": "hi", "command": [sys.executable, "a.py"]},
        {"type": "agent", "command": [sys.executable, "a.py"]},
        {"type": "command", "command": [sys.executable, "ok.py"]},
    ]}]}})
    h = hooks.load_hooks()["before_tool"]
    assert len(h) == 1 and h[0]["cmd"][-1] == "ok.py" and h[0]["matcher"] == "x"


def test_codex_user_hooks_via_codex_home(env, monkeypatch):
    cx = env.tmp / "cx"
    _w(cx / "hooks.json", {"hooks": {"PostToolUse": [{"hooks": [
        {"type": "command", "command": sys.executable, "args": ["z.py"]}]}]}})
    monkeypatch.setenv("CODEX_HOME", str(cx))
    h = hooks.load_hooks()["after_tool"]
    assert len(h) == 1 and h[0]["source"] == "user" and h[0]["cmd"] == [sys.executable, "z.py"]


@pytest.mark.parametrize("cmd", [
    "/bin/sh", "/bin/bash", ["/bin/sh", "-c", "true"], "bash -c true", ["bash", "-c", "true"],
])
def test_shell_interpreters_rejected_even_absolute(env, cmd):
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": cmd}]}]}})
    assert hooks.load_hooks()["before_tool"] == []


def test_shell_interpreter_via_args_rejected(env):
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "/bin/sh", "args": ["-c", "true"]}]}]}})
    assert hooks.load_hooks()["before_tool"] == []


def test_absolute_nonexistent_or_nonexec_rejected(env):
    plain = _w(env.proj / "plain.txt", "x")
    os.chmod(plain, 0o644)
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": "/nonexistent/prog"},
        {"type": "command", "command": str(plain)},
    ]}]}})
    assert hooks.load_hooks()["before_tool"] == []


def test_absolute_not_allowed_without_allow_abs():
    assert hooks._validate_hook_cmd(sys.executable) is False
    assert hooks._validate_hook_cmd([sys.executable, "a.py"]) is False
    assert hooks._validate_hook_cmd(sys.executable, allow_abs=True) is True
    assert hooks._validate_hook_cmd((sys.executable, "a.py"), allow_abs=True) is True
    assert hooks._validate_hook_cmd(["python3", "a.py"]) is True
    assert hooks._validate_hook_cmd("python3 a.py") is True
    assert hooks._validate_hook_cmd("sh -c x") is False


def test_flat_gama_format_unchanged(env):
    _w(env.proj / ".gama" / "hooks.json", {"hooks": {"PreToolUse": [
        {"matcher": "^shell$", "cmd": ["python3", "a.py"], "timeout_s": 3, "on_failure": "warn"}]}})
    h = hooks.load_hooks()["before_tool"]
    assert len(h) == 1
    assert h[0]["cmd"] == ["python3", "a.py"] and h[0]["matcher"] == "^shell$"
    assert h[0]["timeout_s"] == 3.0 and h[0]["on_failure"] == "warn"


def test_relative_cmd_still_rejects_traversal(env):
    _w(env.proj / ".gama" / "hooks.json", {"PreToolUse": [
        {"cmd": ["../evil.py"]}, {"cmd": "../evil.py"}]})
    assert hooks.load_hooks()["before_tool"] == []


def test_plugin_hooks_unchanged_and_isolated_root(env, tmp_path):
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"hooks": [
        {"type": "command", "command": [sys.executable, "a.py"]}]}]}})
    empty = tmp_path / "plugins_empty"
    empty.mkdir()
    assert hooks.load_hooks(plugins_root=str(empty)) == {ev: [] for ev in hooks.EVENTS}


def test_emit_runs_nested_hook_with_abs_python_and_args(env):
    script = _w(env.proj / "deny.py",
                "import sys,json\np=json.loads(sys.stdin.read())\n"
                "print(json.dumps({'permissionDecision':'deny','permissionDecisionReason':'nested '+sys.argv[1]+' '+str(p.get('tool'))}))\n")
    _w(env.proj / ".claude" / "settings.json", {"hooks": {"PreToolUse": [{"matcher": "^shell$", "hooks": [
        {"type": "command", "command": sys.executable, "args": [str(script), "ARG"],
         "timeout": 5, "onFailure": "block"}]}]}})
    rep_skip = hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1"})
    assert rep_skip["ran"] == [] and rep_skip["blocked"] is False
    rep = hooks.emit("before_tool", {"tool": "shell", "sid": "s1"})
    assert rep["blocked"] is True
    assert "nested ARG shell" in (rep["reason"] or "")


def test_emit_user_prompt_submit(env):
    script = _w(env.proj / "up.py", "import sys\nsys.stdin.read()\nsys.stdout.write('{}')\n")
    _w(env.proj / ".claude" / "settings.local.json", {"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": sys.executable, "args": [str(script)]}]}]}})
    rep = hooks.emit("user_prompt", {"prompt": "hi", "sid": "s1"})
    assert len(rep["ran"]) == 1 and rep["ran"][0]["rc"] == 0


# ---------- 2) gama_hooks_norm ----------

def _ns(**over):
    d = dict(
        _HOOK_ALIASES={"PreToolUse": ("pre_tool",), "Stop": ("session_end", "stop")},
        _HOOK_DEFAULT_TIMEOUT=2.0,
        _HOOK_EVENTS=("PreToolUse", "PostToolUse", "Stop", "UserPromptSubmit"),
        _HOOK_HTTP_MAX_TIMEOUT=5.0,
        _HOOK_HTTP_TIMEOUT=2.0,
        _shlex=shlex,
    )
    d.update(over)
    return types.SimpleNamespace(**d)


def norm(data, source="workspace", **over):
    return ghn.hooks_norm(_ns(**over), data, source=source)


def test_norm_nested_flatten_and_matcher_inherit():
    r = norm({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "echo a"},
        {"type": "command", "command": "echo b", "matcher": "Edit"}]}]}})
    c = r["PreToolUse"]
    assert [x["argv"] for x in c] == [["echo", "a"], ["echo", "b"]]
    assert [x["matcher"] for x in c] == ["Bash", "Edit"]


def test_norm_deeply_nested_group_and_no_matcher():
    r = norm({"PostToolUse": [{"hooks": [{"type": "hooks", "matcher": "M", "hooks": [
        {"command": ["x", "1"]}]}]}]})
    assert r["PostToolUse"][0]["argv"] == ["x", "1"]
    assert r["PostToolUse"][0]["matcher"] == "M"


def test_norm_args_appended_str_and_list():
    r = norm({"PostToolUse": [
        {"command": "prog --a", "args": ["b", 2]},
        {"command": ["prog", "x"], "args": ["y"]},
        {"command": "prog", "args": "notalist"},
    ]})
    assert [x["argv"] for x in r["PostToolUse"]] == [
        ["prog", "--a", "b", "2"], ["prog", "x", "y"], ["prog"]]


def test_norm_timeout_and_onfailure_fallback():
    r = norm({"PreToolUse": [
        {"command": "a", "timeout": 7, "onFailure": "Allow"},
        {"command": "b", "timeout_s": 3, "timeout": 9, "on_error": "block", "onFailure": "allow"},
        {"command": "c", "timeout": 500},
        {"command": "d"},
    ]})
    a, b, c, d = r["PreToolUse"]
    assert a["timeout_s"] == 7.0 and a["on_error"] == "allow"
    assert b["timeout_s"] == 3.0 and b["on_error"] == "block"
    assert c["timeout_s"] == 60.0
    assert d["timeout_s"] == 2.0 and d["on_error"] == "block"  # PreToolUse default


def test_norm_flat_format_unchanged():
    flat = norm({"PostToolUse": [{"command": "echo hi", "matcher": "x", "timeout_s": 4}]})
    assert flat["PostToolUse"][0]["argv"] == ["echo", "hi"]
    assert flat["PostToolUse"][0]["matcher"] == "x"
    assert flat["PostToolUse"][0]["timeout_s"] == 4.0
    assert flat["PostToolUse"][0]["on_error"] == "allow"
    assert norm({"hooks": {"PostToolUse": [{"command": "echo hi", "matcher": "x", "timeout_s": 4}]}}) == flat


def test_norm_group_without_commands_yields_nothing():
    assert norm({"PostToolUse": [{"matcher": "x", "hooks": []}, {"hooks": [1, None]}]})["PostToolUse"] == []


# ---------- 3) harness _hooks_paths / _hooks_load ----------

def test_harness_hooks_paths_do_not_duplicate_external_configs(env, monkeypatch):
    monkeypatch.setattr(g, "HOOKS_FILE", str(env.tmp / "ws_hooks.json"))
    paths = g._hooks_paths()
    ap = [p for p, _s, _c in paths]
    cwd = os.getcwd()
    home = str(env.home)
    for rel in (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json"):
        assert os.path.join(cwd, rel) not in ap
        assert os.path.join(home, rel) not in ap


def test_harness_hooks_paths_env_dirs(env, monkeypatch):
    monkeypatch.setattr(g, "HOOKS_FILE", str(env.tmp / "ws_hooks.json"))
    extra = env.tmp / "custom_hooks.json"
    monkeypatch.setenv("GAMA_HOOKS_FILES", str(extra))
    ap = [p for p, _s, _c in g._hooks_paths()]
    assert str(extra) in ap


def test_harness_hooks_load_nested_settings(env, monkeypatch):
    monkeypatch.setattr(g, "HOOKS_FILE", str(env.tmp / "ws_hooks.json"))
    monkeypatch.setitem(g._HOOKS_CACHE, "mtime", None)
    monkeypatch.setitem(g._HOOKS_CACHE, "data", {})
    monkeypatch.setattr(g, "_safe_mode_on", lambda: False)
    pre_f = _w(env.tmp / "claude_settings.json", {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "echo hi", "args": ["there"], "timeout": 4, "onFailure": "warn"}]}]}})
    post_f = _w(env.tmp / "codex_hooks.json", {"hooks": {"PostToolUse": [{"hooks": [
        {"type": "command", "command": ["echo", "codex"]}]}]}})
    monkeypatch.setenv("GAMA_HOOKS_FILES", str(pre_f) + os.pathsep + str(post_f))
    d = g._hooks_load(force=True)
    pre = d["PreToolUse"]
    assert len(pre) == 1
    assert pre[0]["argv"] == ["echo", "hi", "there"] and pre[0]["matcher"] == "Bash"
    assert pre[0]["timeout_s"] == 4.0 and pre[0]["source"] == "env"
    assert d["PostToolUse"][0]["argv"] == ["echo", "codex"]
    assert d["PostToolUse"][0]["source"] == "env"
    assert g._HOOKS_CACHE["error"] == ""
    assert str(pre_f) in g._HOOKS_CACHE["paths"]
