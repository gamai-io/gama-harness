# -*- coding: utf-8 -*-
"""Regression tests for the P0 agent-feature batch (prompt snapshot, safe mode,
plugin strict/details, hooks on_failure/agent_id, headless flags, doctor)."""
import json
import os
import stat
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

import gama_cli_run as cli
import gama_doctor
import gama_hooks
import gama_plugin_cli as pcli
import gama_plugin_sdk as sdk
import gama_prompt_prefix as pp
import gama_safemode as sfm


# ---------------------------------------------------------------------------
# 1. prompt snapshot

def _msgs(sys_text="SYS-A"):
    return [{"role": "system", "content": sys_text},
            {"role": "user", "content": "hello"}]


def _tools(name="t1", desc="d1"):
    return [{"type": "function", "function": {
        "name": name, "description": desc, "parameters": {"type": "object"}}}]


def test_prompt_snapshot_create_restore_and_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT_DIR", str(tmp_path / "snaps"))
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "1")
    sid = "../evil/sid"
    out, info = pp.apply_snapshot(sid, _msgs("SYS-A"), _tools(), context_key="m|lean|code")
    assert info["action"] == "created" and out == _msgs("SYS-A")
    p = Path(pp.snapshot_path(sid))
    assert p.parent == tmp_path / "snaps"  # sid is hashed, no traversal
    assert p.is_file()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600

    out2, info2 = pp.apply_snapshot(sid, _msgs("SYS-A"), _tools(), context_key="m|lean|code")
    assert info2["action"] == "unchanged" and out2 == _msgs("SYS-A")

    # dynamic system prompt drift is replaced by the stored prefix
    out3, info3 = pp.apply_snapshot(sid, _msgs("SYS-B dynamic"), _tools(), context_key="m|lean|code")
    assert info3["action"] == "restored"
    assert out3[0]["content"] == "SYS-A"
    assert out3[1]["content"] == "hello"

    # tool change invalidates snapshot (never restores stale tool permissions)
    out4, info4 = pp.apply_snapshot(sid, _msgs("SYS-B"), _tools("t2"), context_key="m|lean|code")
    assert info4["action"] == "reset_tools"
    assert out4[0]["content"] == "SYS-B"
    out5, info5 = pp.apply_snapshot(sid, _msgs("SYS-B"), _tools("t2"), context_key="m|lean|code")
    assert info5["action"] == "unchanged"

    # context key change (model/mode/profile/safe mode) invalidates
    out6, info6 = pp.apply_snapshot(sid, _msgs("SYS-C"), _tools("t2"), context_key="other")
    assert info6["action"] == "reset_context" and out6[0]["content"] == "SYS-C"


def test_prompt_snapshot_compaction_optout_corrupt_and_clear(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT_DIR", str(tmp_path / "snaps"))
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "1")
    sid = "s-compact"
    pp.apply_snapshot(sid, _msgs("OLD"), _tools(), context_key="c")
    comp = [{"role": "system", "content": "SAZETAK (auto-compact, 4 poruka):\n..."},
            {"role": "user", "content": "go"}]
    out, info = pp.apply_snapshot(sid, comp, _tools(), context_key="c")
    assert info["action"] == "reset_compaction" and out[0]["content"].startswith("SAZETAK")

    # corrupt JSON is treated as missing and overwritten
    p = Path(pp.snapshot_path(sid))
    p.write_text("{not-json", encoding="utf-8")
    out, info = pp.apply_snapshot(sid, _msgs("NEW"), _tools(), context_key="c")
    assert info["action"] == "created"
    assert json.loads(p.read_text(encoding="utf-8"))["prefix"][0]["content"] == "NEW"

    # opt-out leaves messages untouched and writes nothing new
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "off")
    sid2 = "s-off"
    out, info = pp.apply_snapshot(sid2, _msgs("X"), _tools(), context_key="c")
    assert info["action"] == "disabled" and out[0]["content"] == "X"
    assert not Path(pp.snapshot_path(sid2)).exists()

    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "1")
    assert pp.clear_snapshot(sid) is True
    assert not p.exists()


# ---------------------------------------------------------------------------
# 2. safe mode

def test_safemode_table_and_env_parsing():
    d = {"GAMA_SAFE_MODE": "0"}
    assert sfm.safe_mode_enabled(d) is False
    for bad in ("0", "off", "false", "no", "maybe", ""):
        assert sfm.safe_mode_enabled({"GAMA_SAFE_MODE": bad}) is False
    for good in ("1", "true", "ON", "Yes"):
        assert sfm.safe_mode_enabled({"GAMA_SAFE_MODE": good}) is True
    applied = sfm.apply_safe_mode(d)
    assert d["GAMA_SAFE_MODE"] == "1"
    assert d["GAMA_EXTRA_MCP"] == "0" and d["GAMA_EXT_MCP"] == "0"
    assert d["GAMA_HTTP_HOOKS"] == "0" and d["GAMA_SKILL_AUTO"] == "0"
    assert d["GAMA_CONV_MEMORY"] == "0" and d["GAMA_PLUGIN_HOT_RELOAD"] == "0"
    assert applied == sfm.SAFE_MODE_ENV
    rep = sfm.safe_mode_report(d)
    assert rep["safe_mode"] is True and "hooks" in rep["disabled"]


def test_safemode_disables_hooks_and_harness_loaders(tmp_path, monkeypatch):
    plug = tmp_path / "p1"
    plug.mkdir()
    (plug / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": "h.py"}]}), encoding="utf-8")
    (plug / "h.py").write_text("print('{}')\n", encoding="utf-8")
    monkeypatch.setenv("GAMA_SAFE_MODE", "1")
    assert gama_hooks.load_hooks(plugins_root=str(tmp_path)) == {e: [] for e in gama_hooks.EVENTS}
    rep = gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(tmp_path))
    assert rep["ran"] == [] and not rep["blocked"]
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    assert gama_hooks.load_hooks(plugins_root=str(tmp_path))["before_tool"]

    # harness loaders honor safe mode without touching real ~/.gamacode
    code = (
        "import os, json, gama_harness as g; "
        "print(json.dumps({'hooks': g._hooks_load(), "
        "'rules': g._rules_load(), 'proj': g._project_rules_for('x'), "
        "'interop': g._interop({}).get('ok'), 'safe': g._safe_mode_on()}))"
    )
    env = dict(os.environ)
    env["GAMA_SAFE_MODE"] = "1"
    env["GAMA_HOOKS_FILE"] = str(tmp_path / "hooks.json")
    (tmp_path / "hooks.json").write_text(json.dumps({"PreToolUse": [{"matcher": "*", "command": ["true"]}]}), encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", code], cwd=str(Path(__file__).resolve().parents[2]),
                       env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout.strip().splitlines()[-1])
    assert d["safe"] is True
    assert d["hooks"] == {} and d["rules"] == {"items": [], "text": ""}
    assert d["proj"] == ["", ""] and d["interop"] is False

    # plugin scan is cleared under safe mode at import time
    env2 = dict(os.environ)
    env2["GAMA_SAFE_MODE"] = "1"
    env2["GAMA_PLUGIN_DIR"] = str(tmp_path)
    code2 = ("import json, gama_harness as g; g._plugin_scan(verbose=False); "
             "print(json.dumps({'tools': len(g.PLUGIN_TOOLS), 'plugins': len(g.PLUGINS)}))")
    r2 = subprocess.run([sys.executable, "-c", code2], cwd=str(Path(__file__).resolve().parents[2]),
                        env=env2, capture_output=True, text=True, timeout=30)
    assert r2.returncode == 0, r2.stderr
    assert json.loads(r2.stdout.strip().splitlines()[-1]) == {"tools": 0, "plugins": 0}


# ---------------------------------------------------------------------------
# 3. plugin strict / details

def _write_plugin(root: Path, name: str, manifest: dict):
    d = root / name
    d.mkdir(parents=True)
    (d / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    return d


def test_plugin_details_and_strict_cli(tmp_path, capsys):
    _write_plugin(tmp_path, "legacyplugin", {
        "name": "legacyplugin", "version": "0.1.0",
        "hooks": [{"event": "before_tool", "cmd": "hook.py"}]})
    _write_plugin(tmp_path, "canon", {
        "apiVersion": "1", "name": "canon", "version": "1.0.0",
        "description": "canonical test plugin",
        "tools": [{"name": "echo", "description": "Echo text",
                   "parameters": {"type": "object", "properties": {}},
                   "command": ["python3", "tool.py"], "side_effect": "read", "timeout_s": 10}],
        "hooks": [{"event": "session_start", "cmd": "hook.py", "on_failure": "block",
                   "description": "start"}]})

    det = sdk.plugin_details(str(tmp_path / "canon"))
    assert det["ok"] and det["valid"]
    assert det["tool_count"] == 1 and det["hook_count"] == 1
    assert det["estimated_tokens"] == sum(det["breakdown"].values())
    assert det["estimated_tokens"] > 0
    assert det["hooks"][0]["on_failure"] == "block"
    assert sdk.plugin_details(str(tmp_path / "canon"))["estimated_tokens"] == det["estimated_tokens"]

    # non-strict: legacy warning is still valid -> rc 0
    rc = pcli.main(["validate", "--root", str(tmp_path), "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["ok"] is True and out["strict"] is False
    # strict: warnings become errors -> rc 1
    rc2 = pcli.main(["check", "--strict", "--root", str(tmp_path), "--json"])
    out2 = json.loads(capsys.readouterr().out)
    assert rc2 == 1 and out2["ok"] is False and out2["strict"] is True
    leg = [p for p in out2["plugins"] if p["name"] == "legacyplugin"][0]
    assert leg["valid"] is False and leg["warnings_as_errors"]
    assert any("strict warning" in e for e in leg["errors"])

    rc3 = pcli.main(["details", str(tmp_path / "canon"), "--json"])
    out3 = json.loads(capsys.readouterr().out)
    assert rc3 == 0 and out3["command"] == "details"
    assert out3["estimated_tokens"] == det["estimated_tokens"]

    # on_failure validation: bad value rejected, bad canonical check exit 1
    bad = _write_plugin(tmp_path, "bad", {
        "apiVersion": "1", "name": "bad", "version": "1.0.0", "description": "d",
        "tools": [{"name": "t", "description": "d", "parameters": {"type": "object"},
                   "command": ["python3", "t.py"]}],
        "hooks": [{"event": "before_tool", "cmd": "h.py", "on_failure": "explode"}]})
    rep = sdk.check_plugin(str(bad))
    assert not rep["valid"] and any("on_failure" in e for e in rep["errors"])


# ---------------------------------------------------------------------------
# 4. hooks on_failure:block + agent_id

def test_hooks_on_failure_block_and_default_behavior(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_SAFE_MODE", "0")
    root = tmp_path / "plugins"
    (root / "p1").mkdir(parents=True)
    (root / "p1" / "fail.py").write_text("import sys\nsys.stderr.write('boom')\nsys.exit(7)\n", encoding="utf-8")
    (root / "p1" / "ok.py").write_text("print('{}')\n", encoding="utf-8")
    # before_tool is fail-closed by default now (security hardening 2.14.0)
    (root / "p1" / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": ["python3", "fail.py"]}]}), encoding="utf-8")
    rep = gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(root))
    assert rep["blocked"] is True and rep["ok"] is False and not rep["ran"][0]["rc"] == 0

    # on_failure:block -> fail-closed on rc != 0
    (root / "p1" / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": ["python3", "fail.py"],
                                 "on_failure": "block"}]}), encoding="utf-8")
    rep = gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(root))
    assert rep["blocked"] is True and "boom" in (rep["reason"] or "")
    assert rep["decision"] == "deny"

    # onFailure camelCase + timeout block
    (root / "p1" / "slow.py").write_text("import time\ntime.sleep(2)\n", encoding="utf-8")
    (root / "p1" / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": ["python3", "slow.py"],
                                 "onFailure": "block"}]}), encoding="utf-8")
    rep = gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(root), timeout=0.1)
    assert rep["blocked"] is True and "timeout" in (rep["reason"] or "")

    # success path not blocked
    (root / "p1" / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": ["python3", "ok.py"],
                                 "on_failure": "block"}]}), encoding="utf-8")
    rep = gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(root))
    assert rep["blocked"] is False and rep["ok"] is True


def test_hooks_agent_id_payload(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    monkeypatch.delenv("GAMA_AGENT_ID", raising=False)
    root = tmp_path / "plugins"
    (root / "p1").mkdir(parents=True)
    (root / "p1" / "cap.py").write_text(
        "import sys\nopen(sys.argv[1], 'w', encoding='utf-8').write(sys.stdin.read())\nprint('{}')\n",
        encoding="utf-8")
    (root / "p1" / "plugin.json").write_text(json.dumps({
        "name": "p1", "hooks": [{"event": "before_tool", "cmd": ["python3", "cap.py", "out.json"]}]}),
        encoding="utf-8")
    gama_hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1", "sub_sid": "sub-9"},
                    plugins_root=str(root))
    d = json.loads((root / "p1" / "out.json").read_text(encoding="utf-8"))
    assert d["agent_id"] == "subagent:sub-9"
    gama_hooks.emit("before_tool", {"tool": "fs_read", "sid": "s1"}, plugins_root=str(root))
    d2 = json.loads((root / "p1" / "out.json").read_text(encoding="utf-8"))
    assert d2["agent_id"] == "s1"
    monkeypatch.setenv("GAMA_AGENT_ID", "main-env")
    gama_hooks.emit("before_tool", {"tool": "fs_read"}, plugins_root=str(root))
    d3 = json.loads((root / "p1" / "out.json").read_text(encoding="utf-8"))
    assert d3["agent_id"] == "main-env"


# ---------------------------------------------------------------------------
# 5. headless CLI flags

class _MockHandler(BaseHTTPRequestHandler):
    calls = []
    tools = ["fs_write", "fs_read", "web_search"]
    fail_tools = False

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.__class__.calls.append(("GET", self.path, None))
        if self.path != "/mcp/tools" or self.__class__.fail_tools:
            self.send_response(500)
            self.end_headers()
            return
        body = json.dumps({"ok": True, "native": list(self.__class__.tools),
                           "remote1": [], "stdio": []}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}
        self.__class__.calls.append(("POST", self.path, data))
        body = json.dumps({"ok": True, "say": "done", "sid": data.get("sid")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _mock_server():
    _MockHandler.calls = []
    _MockHandler.fail_tools = False
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def test_cli_run_headless_flags(capsys):
    srv, base = _mock_server()
    try:
        rc = cli.cli_run(["--list-tools", "--json", "--url", base, "--token", "tok"])
        out = json.loads(capsys.readouterr().out)
        assert rc == 0 and out["tools"] == ["fs_read", "fs_write", "web_search"]
        assert [c[0] for c in _MockHandler.calls] == ["GET"]

        _MockHandler.calls = []
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--max-budget-usd", "0.25", "--fallback-model", "deepseek/deepseek-pro",
                          "--disabled-tools", "fs_write"])
        assert rc == 0
        post = [c for c in _MockHandler.calls if c[0] == "POST"][0][2]
        assert post["max_cost_usd"] == 0.25
        assert post["fallback_model"] == "deepseek/deepseek-pro"
        assert post["tools"] == ["fs_read", "web_search"]

        # unknown disabled tool fails closed (no POST)
        _MockHandler.calls = []
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--disabled-tools", "nope_tool"])
        assert rc == 2 and not [c for c in _MockHandler.calls if c[0] == "POST"]
        assert "nepoznat alat" in capsys.readouterr().err

        # invalid budget
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--max-budget-usd", "-1"])
        assert rc == 2

        # /mcp/tools unavailable -> disabled-tools/list-tools fail closed
        _MockHandler.fail_tools = True
        capsys.readouterr()
        rc = cli.cli_run(["--list-tools", "--url", base, "--token", "tok"])
        assert rc == 2
        rc = cli.cli_run(["hello", "--url", base, "--token", "tok", "--no-stream",
                          "--disabled-tools", "fs_write"])
        assert rc == 2
    finally:
        srv.shutdown()
        srv.server_close()


def test_harness_request_fallback_model(monkeypatch):
    import gama_harness as g
    monkeypatch.delenv("GAMA_FALLBACK_MODEL", raising=False)
    tok = g._REQ_FALLBACK_MODEL_V.set("custom/fallback")
    try:
        assert g._model_fallback_default() == "custom/fallback"
    finally:
        g._REQ_FALLBACK_MODEL_V.reset(tok)
    assert g._model_fallback_default() == "deepseek/deepseek-flash"
    g._req_fallback_set({"fallback_model": "my/model"})
    assert g._model_fallback_default() == "my/model"
    g._req_fallback_set({})
    assert g._model_fallback_default() == "deepseek/deepseek-flash"
    g._req_fallback_set({"fallback_model": "bad\nmodel"})
    assert g._model_fallback_default() == "deepseek/deepseek-flash"


# ---------------------------------------------------------------------------
# 6. unified doctor

def test_doctor_checks_redaction_and_cli(tmp_path, capsys, monkeypatch):
    envf = tmp_path / "harness.env"
    secret = "SUPER_SECRET_DOCTOR_VALUE_123"
    envf.write_text("GAMA_PROFILE=general\nGAMA_HOST=127.0.0.1\nGAMA_PORT=7125\n"
                    "GAMA_HARNESS_TOKEN=%s\nGAMA_API_KEY=%s\n" % (secret, secret), encoding="utf-8")
    monkeypatch.setenv("HOME", str(tmp_path))
    checks = gama_doctor.run_checks(str(envf))
    assert isinstance(checks, list) and checks
    labels = {c["label"] for c in checks}
    assert {"settings", "version", "python", "safe mode", "data dir", "plugins", "hooks",
            "sessions", "prompt snapshots"}.issubset(labels)
    assert all(c.get("level") in ("OK", "WARN", "FAIL") for c in checks)
    assert secret not in json.dumps(checks, ensure_ascii=False)

    rc = gama_doctor.main(["--env", str(envf), "--json"])
    out = capsys.readouterr().out
    assert rc in (0, 1)
    assert secret not in out
    parsed = json.loads(out)
    assert isinstance(parsed, list) and parsed

    rc_cfg = gama_doctor.main(["doctor", "--env", str(envf), "--config-only", "--json"])
    out_cfg = capsys.readouterr().out
    assert rc_cfg in (0, 1)
    cfg = json.loads(out_cfg)
    assert cfg and all("level" in c for c in cfg)

def test_prompt_snapshot_preserves_block_content_and_compaction_stable(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT_DIR", str(tmp_path / "snaps"))
    monkeypatch.setenv("GAMA_PROMPT_SNAPSHOT", "1")
    sid = "s-block"
    block = [{"type": "text", "text": "SYS-BLOCK"}]
    msgs = [{"role": "system", "content": block, "cache_control": {"type": "ephemeral"}},
            {"role": "user", "content": "hi"}]
    out, info = pp.apply_snapshot(sid, msgs, _tools(), context_key="c")
    assert info["action"] == "created"
    out2, info2 = pp.apply_snapshot(sid, msgs, _tools(), context_key="c")
    assert info2["action"] == "unchanged"
    drift = [{"role": "system", "content": [{"type": "text", "text": "OTHER"}]},
             {"role": "user", "content": "hi"}]
    out3, info3 = pp.apply_snapshot(sid, drift, _tools(), context_key="c")
    assert info3["action"] == "restored"
    assert out3[0]["content"] == block
    assert out3[0]["cache_control"] == {"type": "ephemeral"}

    comp = [{"role": "system", "content": [{"type": "text", "text": "SAZETAK (auto-compact): x"}]},
            {"role": "user", "content": "go"}]
    o1, i1 = pp.apply_snapshot(sid, comp, _tools(), context_key="c")
    assert i1["action"] == "reset_compaction"
    o2, i2 = pp.apply_snapshot(sid, comp, _tools(), context_key="c")
    assert i2["action"] == "unchanged" and o2 == comp


def test_harness_safe_mode_only_leading_flag_and_ts_thread_context(monkeypatch):
    import gama_harness as g
    import gama_cli_run as cli_mod
    captured = {}
    monkeypatch.setattr(cli_mod, "cli_run", lambda argv: captured.setdefault("argv", list(argv)) and 0)
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    g.main(["run", "hello --safe-mode"])
    assert captured["argv"] == ["hello --safe-mode"]
    assert g._safe_mode_on() is False

    tok = g._REQ_FALLBACK_MODEL_V.set("thread/model")
    try:
        g._budget_override(0.0123, 456)
        box = {}
        def _worker():
            box["fb"] = g._REQ_FALLBACK_MODEL_V.get()
            box["bud"] = g._budget_limits()
        t = g._ts_thread(_worker)
        t.join(timeout=5)
        assert not t.is_alive()
        assert box["fb"] == "thread/model"
        assert box["bud"] == (0.0123, 456.0)
    finally:
        g._REQ_FALLBACK_MODEL_V.reset(tok)
        g._budget_override(None, None)


def test_doctor_uses_configured_plugin_root_for_plugins_and_hooks(tmp_path, capsys, monkeypatch):
    root = tmp_path / "plugins"
    _write_plugin(root, "docplug", {
        "apiVersion": "1", "name": "docplug", "version": "1.0.0", "description": "d",
        "tools": [{"name": "t", "description": "d", "parameters": {"type": "object"},
                   "command": ["python3", "t.py"]}],
        "hooks": [{"event": "before_tool", "cmd": "h.py", "on_failure": "block"}]})
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GAMA_PLUGIN_DIR", str(root))
    monkeypatch.delenv("GAMA_SAFE_MODE", raising=False)
    checks = gama_doctor.run_checks(str(tmp_path / "missing.env"))
    by = {c["label"]: c for c in checks}
    assert by["plugins"]["detail"] == "1 valid"
    assert by["hooks"]["detail"] == "1 configured"
