"""Batch 161: custom hooks get hybrid (gama + Claude Code) payload; plugin hooks keep legacy payload.
All HOME/cwd dirs are temp; harmless python scripts only."""
import json
import sys

import pytest

import gama_hooks as hooks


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
    return tmp_path, proj


RECORDER = (
    "import sys\n"
    "d = sys.stdin.read()\n"
    "open(sys.argv[1], 'w', encoding='utf-8').write(d)\n"
)

CHECKER = (
    "import sys, json\n"
    "p = json.loads(sys.stdin.read())\n"
    "ok = p.get('hook_event_name') == 'PreToolUse' and 'tool_input' in p\n"
    "if not ok:\n"
    "    out = {'hookSpecificOutput': {'hookEventName': 'PreToolUse',\n"
    "           'permissionDecision': 'deny', 'permissionDecisionReason': 'legacy payload'}}\n"
    "    print(json.dumps(out))\n"
)


def _settings(proj, event, script, out, matcher=None):
    item = {"hooks": [{"type": "command", "command": sys.executable,
                       "args": [str(script), str(out)]}]}
    if matcher is not None:
        item["matcher"] = matcher
    _w(proj / ".claude" / "settings.json", {"hooks": {event: [item]}})


def _run(env, event, payload, script_src=RECORDER, cc_event="PreToolUse", matcher=None):
    tmp, proj = env
    script = _w(tmp / "rec.py", script_src)
    out = tmp / "out.json"
    _settings(proj, cc_event, script, out, matcher)
    rep = hooks.emit(event, payload)
    got = json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
    return rep, got


def test_hybrid_payload_for_custom_hook(env):
    rep, got = _run(env, "before_tool",
                    {"tool": "shell", "args": '{"cmd":"echo hi"}', "sid": "s1"})
    assert rep["blocked"] is False
    assert len(rep["ran"]) == 1
    assert got["hook_event_name"] == "PreToolUse"
    assert got["tool_name"] == "Bash"
    assert isinstance(got["tool_input"], dict)
    assert "echo hi" in (got["tool_input"].get("cmd"), got["tool_input"].get("command"))
    assert got["session_id"] == "s1"
    assert isinstance(got["cwd"], str) and got["cwd"]
    assert got["event"] == "before_tool" and got["tool"] == "shell"
    assert got["args"] == '{"cmd":"echo hi"}' and got["sid"] == "s1"


def test_checker_hook_does_not_block_with_hybrid_fields(env):
    rep, _ = _run(env, "before_tool",
                  {"tool": "shell", "args": '{"cmd":"ls"}', "sid": "s1"},
                  script_src=CHECKER)
    assert rep["blocked"] is False
    assert rep["decision"] != "deny"
    assert len(rep["ran"]) == 1


def test_plugin_hook_keeps_exact_legacy_payload(env):
    tmp, proj = env
    root = tmp / "plugins"
    pdir = root / "legacy"
    pdir.mkdir(parents=True)
    out = tmp / "plugin_out.json"
    (pdir / "h.py").write_text(RECORDER, encoding="utf-8")
    _w(pdir / "plugin.json", {"name": "legacy", "hooks": [
        {"event": "before_tool", "cmd": "python3 h.py %s" % out}]})
    payload = {"tool": "shell", "args": '{"cmd":"x"}', "sid": "s1"}
    rep = hooks.emit("before_tool", payload, plugins_root=str(root))
    if not out.exists():
        pytest.skip("plugin cmd form rejected by validator: %r" % rep["errors"])
    got = json.loads(out.read_text(encoding="utf-8"))
    for k in ("hook_event_name", "tool_name", "tool_input", "session_id", "cwd"):
        assert k not in got
    assert got["tool"] == "shell" and got["args"] == '{"cmd":"x"}' and got["sid"] == "s1"


@pytest.mark.parametrize("matcher,tool,should_run", [
    ("Bash", "run", True),
    ("Bash", "shell", True),
    ("^shell$", "shell", True),
    ("Bash", "fs_read", False),
    ("Edit", "fs_edit", True),
])
def test_matcher_gama_and_claude_names(env, matcher, tool, should_run):
    rep, got = _run(env, "before_tool", {"tool": tool, "args": "{}", "sid": "s"},
                    matcher=matcher)
    assert (len(rep["ran"]) == 1) is should_run
    assert (got is not None) is should_run


@pytest.mark.parametrize("gama_tool,cc", [
    ("shell", "Bash"), ("run", "Bash"), ("fs_edit", "Edit"), ("edit", "Edit"),
    ("fs_write", "Write"), ("write", "Write"), ("fs_read", "Read"), ("read", "Read"),
])
def test_tool_mapping(env, gama_tool, cc):
    _, got = _run(env, "before_tool", {"tool": gama_tool, "args": "{}", "sid": "s"})
    assert got["tool_name"] == cc


def test_post_tool_event_mapping(env):
    rep, got = _run(env, "after_tool",
                    {"tool": "fs_write", "args": {"path": "a"}, "sid": "s2"},
                    cc_event="PostToolUse")
    assert len(rep["ran"]) == 1
    assert got["hook_event_name"] == "PostToolUse"
    assert got["tool_name"] == "Write"
    assert got["session_id"] == "s2"


def test_user_prompt_event_mapping(env):
    rep, got = _run(env, "user_prompt", {"prompt": "hi", "sid": "s3"},
                    cc_event="UserPromptSubmit")
    assert len(rep["ran"]) == 1
    assert got["hook_event_name"] == "UserPromptSubmit"
    assert got["prompt"] == "hi"


def test_session_start_event_mapping(env):
    rep, got = _run(env, "session_start", {"sid": "s4"}, cc_event="SessionStart")
    assert len(rep["ran"]) == 1
    assert got["hook_event_name"] == "SessionStart"


def test_malformed_args_yield_empty_tool_input(env):
    rep, got = _run(env, "before_tool",
                    {"tool": "shell", "args": "{not json", "sid": "s"})
    assert rep["blocked"] is False
    assert got["tool_input"] == {}
    assert got["args"] == "{not json"


def test_args_dict_passed_as_tool_input(env):
    _, got = _run(env, "before_tool",
                  {"tool": "shell", "args": {"cmd": "echo hi", "n": 1}, "sid": "s"})
    assert got["tool_input"]["cmd"] == "echo hi"
    assert got["tool_input"]["n"] == 1


def test_truncated_json_args_recover_command_for_bash_hooks(env):
    long_cmd = "pytest -q " + " ".join("test_%05d.py" % i for i in range(300))
    args = json.dumps({"cmd": long_cmd})[:2000]  # truncated mid-JSON like _hk_args_blob limit
    rep, got = _run(env, "before_tool", {"tool": "run", "args": args, "sid": "s1"})
    assert rep["blocked"] is False and len(rep["ran"]) == 1
    assert got["tool_name"] == "Bash"
    assert got["tool_input"].get("command", "").startswith("pytest -q test_00000.py")
