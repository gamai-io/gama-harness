# -*- coding: utf-8 -*-
"""Behavioral characterization of slice-4 modules moved into gama_core packages.

Each module is imported via the root alias (gama_<name>) and the package path
(gama_core.<pkg>.<name>); both must be the same module object. No network, no real processes.
"""
import importlib
import json
import subprocess
import sys
import types
import urllib.request

import pytest

_MODS = {
    "persistent": ("gama_persistent", "gama_core.storage.persistent"),
    "token_budget": ("gama_token_budget", "gama_core.storage.token_budget"),
    "runtime_limits": ("gama_runtime_limits", "gama_core.runtime.runtime_limits"),
    "zero_metric": ("gama_zero_metric", "gama_core.runtime.zero_metric"),
    "sandbox_policy": ("gama_sandbox_policy", "gama_core.runtime.sandbox_policy"),
    "permission_modes": ("gama_permission_modes", "gama_core.runtime.permission_modes"),
    "multimedia": ("gama_multimedia", "gama_core.media.multimedia"),
    "partial_meta": ("gama_partial_meta", "gama_core.text.partial_meta"),
}


def _load(key):
    root, pkg = _MODS[key]
    return importlib.import_module(root), importlib.import_module(pkg)


@pytest.mark.parametrize("key", sorted(_MODS))
def test_root_alias_is_package_module(key):
    a, b = _load(key)
    assert a is b
    assert sys.modules[_MODS[key][0]] is b


# ---------------------------------------------------------------- persistent
def test_persistent_reminders_thresholds(monkeypatch):
    P, _ = _load("persistent")
    monkeypatch.delenv("GAMA_PERSISTENT", raising=False)
    assert P.reminders_due(10, 100) == []
    assert len(P.reminders_due(50, 100)) == 1
    assert len(P.reminders_due(75, 100)) == 2
    r = P.reminders_due(95, 100)
    assert len(r) == 3 and "90%" in r[-1]
    assert len(P.reminders_due(95, 100, sent_count=2)) == 1
    assert P.reminders_due(95, 100, sent_count=5) == []


def test_persistent_reminders_interval_and_errors(monkeypatch):
    P, _ = _load("persistent")
    monkeypatch.delenv("GAMA_PERSISTENT", raising=False)
    assert len(P.reminders_due(95, 1000, sent_count=1, every_s=30)) == 2
    assert P.reminders_due(10, 0) == []
    assert P.reminders_due(10, -5) == []
    assert P.reminders_due("x", 100) == []
    assert P.reminders_due(-50, 100) == []


@pytest.mark.parametrize("val", ["0", "false", "off", "no"])
def test_persistent_disabled_env(monkeypatch, val):
    P, _ = _load("persistent")
    monkeypatch.setenv("GAMA_PERSISTENT", val)
    assert P.reminders_due(99, 100) == []
    assert P.should_continue("failed", remaining_s=100) is False
    assert P.normalize_budget(10, 100) == {"max_steps": 10, "wall_s": 100.0}


def test_persistent_empty_env_means_enabled(monkeypatch):
    P, _ = _load("persistent")
    monkeypatch.setenv("GAMA_PERSISTENT", "")
    assert P._enabled() is True


def test_persistent_should_continue(monkeypatch):
    P, _ = _load("persistent")
    monkeypatch.delenv("GAMA_PERSISTENT", raising=False)
    assert P.should_continue("partial", remaining_s=10) is True
    assert P.should_continue(" VERIFIED ", remaining_s=10) is False
    assert P.should_continue("partial", gate="Blocked", remaining_s=10) is False
    assert P.should_continue("partial", remaining_s=0) is False
    assert P.should_continue("partial", remaining_s=10, continued=2) is False
    assert P.should_continue("partial", remaining_s=10, continued=1, max_continues=2) is True
    assert P.should_continue("partial", remaining_s="abc") is False


def test_persistent_normalize_budget(monkeypatch):
    P, _ = _load("persistent")
    monkeypatch.delenv("GAMA_PERSISTENT", raising=False)
    assert P.normalize_budget() == {"max_steps": 40, "wall_s": 900.0}
    once = P.normalize_budget(30, 600)
    assert P.normalize_budget(**once) == once  # idempotent
    assert P.normalize_budget(100, 100) == {"max_steps": 100, "wall_s": 150.0}
    assert P.normalize_budget("bad", "bad") == {"max_steps": 40, "wall_s": 900.0}


# -------------------------------------------------------------- token_budget
def test_budget_for_precedence():
    T, _ = _load("token_budget")
    b = T.budget_for("read")
    assert (b["tier"], b["max_tokens"], b["rule"]) == ("READ", 768, "tier")
    assert T.budget_for("irreversible")["max_tokens"] == 256
    assert T.budget_for("SEND", engine="code")["rule"] == "tier"
    e = T.budget_for(None, engine="kod")
    assert (e["max_tokens"], e["rule"], e["engine"]) == (2048, "engine", "KOD")
    d = T.budget_for("unknown", engine="zzz")
    assert (d["max_tokens"], d["rule"]) == (512, "default")
    assert T.budget_for(None)["tier"] is None


def test_budget_for_stop_is_fresh_copy():
    T, _ = _load("token_budget")
    b = T.budget_for("READ")
    b["stop"].append("X")
    assert "X" not in T.budget_for("READ")["stop"]


@pytest.fixture
def cache_db(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_EXACT_CACHE_DB", str(tmp_path / "cache.db"))
    return _load("token_budget")[0]


def test_prompt_hash_stable_types():
    T, _ = _load("token_budget")
    assert T.prompt_hash("abc") == T.prompt_hash(b"abc")
    assert T.prompt_hash({"a": 1, "b": 2}) == T.prompt_hash({"b": 2, "a": 1})
    assert len(T.prompt_hash([1, 2])) == 64
    assert T.prompt_hash("a") != T.prompt_hash("b")


def test_cache_roundtrip_and_info(cache_db):
    T = cache_db
    h = T.prompt_hash("p")
    assert T.get_cached(h) is None
    assert T.put_cached(h, {"message": {"content": "hello"}}) is True
    assert T.get_cached(h) == {"message": {"content": "hello"}}
    info = T.cache_info()
    assert info["entries"] == 1 and info["hits"] == 1 and info["expired"] == 0
    assert T.clear_cache() == 1
    assert T.get_cached(h) is None


def test_cache_empty_key_and_expiry(cache_db):
    T = cache_db
    assert T.get_cached("") is None
    assert T.put_cached("", {"a": 1}) is False
    assert T.put_cached("k", {"a": 1}, ttl=-1) is True
    assert T.cache_info()["expired"] == 1
    assert T.get_cached("k") is None
    assert T.cache_info()["entries"] == 0


def test_cache_sanitizes_tool_markup(cache_db):
    T = cache_db
    assert T.put_cached("m", {"message": {"content": "<tool_call>x</tool_call>"}}) is False
    assert T.put_cached("m2", {"message": {"content": "ok <tool_use>bad</tool_use>"}}) is True
    assert T.get_cached("m2")["message"]["content"] == "ok"
    assert T.put_cached("m3", {"message": {"content": "", "tool_calls": [1]}}) is True


def test_cache_creates_missing_db_parents(tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_EXACT_CACHE_DB", str(tmp_path / "no" / "dir" / "c.db"))
    T, _ = _load("token_budget")
    assert T.get_cached("x") is None
    assert T.put_cached("x", {"a": 1}) is True
    assert T.get_cached("x") == {"a": 1}
    assert (tmp_path / "no" / "dir" / "c.db").exists()


def test_estimate_bytes_and_slim_core():
    T, _ = _load("token_budget")
    assert T.estimate_bytes([]) == 2
    assert T.estimate_bytes([{"a": 1}]) == len('[{"a":1}]')
    assert T.estimate_bytes(None) == 0
    tools = [{"type": "function", "function": {"name": "t", "description": "d " * 200,
                                               "parameters": {"type": "object", "properties": {}}}}]
    snap = json.dumps(tools)
    out, stats = T.slim_core_schemas(tools)
    assert json.dumps(tools) == snap  # input not mutated
    assert len(out) == 1
    assert stats["after_bytes"] <= stats["before_bytes"]
    assert stats["saved_bytes"] == stats["before_bytes"] - stats["after_bytes"]


# ------------------------------------------------------------ runtime_limits
def test_runtime_limits_defaults(monkeypatch):
    R, _ = _load("runtime_limits")
    for k in ("GAMA_CHAT_TIMEOUT", "GAMA_AGENT_BUDGET", "GAMA_SANDBOX_LEVEL", "GAMA_SID_CAP_USD"):
        monkeypatch.delenv(k, raising=False)
    s = R.snapshot(env={})
    assert s["chat_timeout"] == 600 and s["agent_budget"] == 180
    assert s["sandbox_level"] == "workspace" and s["sid_cap_usd"] == 0.0
    assert "subagent_timeout" not in s


def test_runtime_limits_env_and_errors():
    R, _ = _load("runtime_limits")
    s = R.snapshot(env={"GAMA_CHAT_TIMEOUT": "12.9", "GAMA_AGENT_BUDGET": "junk",
                        "GAMA_SID_CAP_USD": "1.5", "GAMA_SANDBOX_LEVEL": "full"},
                   subagent_timeout=7)
    assert s["chat_timeout"] == 12
    assert s["agent_budget"] == 180
    assert s["sid_cap_usd"] == 1.5 and s["sandbox_level"] == "full"
    assert s["subagent_timeout"] == 7
    assert R.snapshot(env={"GAMA_SID_CAP_USD": "x"})["sid_cap_usd"] == 0.0
    assert R.snapshot(env={}, sandbox_level="read_only")["sandbox_level"] == "read_only"


def test_runtime_limits_uses_os_environ_and_json(monkeypatch):
    R, _ = _load("runtime_limits")
    monkeypatch.setenv("GAMA_MCP_TIMEOUT", "11")
    assert R.snapshot()["mcp_timeout"] == 11
    j = R.snapshot_json(env={})
    assert json.loads(j) == R.snapshot(env={})
    assert j == json.dumps(json.loads(j), sort_keys=True)


# --------------------------------------------------------------- zero_metric
def _fake_sh(files, heads):
    def sh(cmd, cwd, timeout=90):
        if cmd[:3] == ["git", "diff", "--name-only"]:
            return types.SimpleNamespace(stdout="\n".join(files), returncode=0)
        if cmd[:2] == ["git", "show"]:
            f = cmd[2].split(":", 1)[1]
            if f in heads:
                return types.SimpleNamespace(stdout=heads[f], returncode=0)
            return types.SimpleNamespace(stdout="", returncode=128)
        raise AssertionError(cmd)
    return sh


def test_zero_metric_no_changes(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")
    monkeypatch.setattr(Z, "_sh", _fake_sh([], {}))
    r = Z.check(str(tmp_path))
    assert r["zero"] is True and r["changed"] == []
    assert "nema" in r["err"]
    assert Z.summary(r).startswith("ZERO")


def test_zero_metric_real_empty_whitespace(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")
    (tmp_path / "a.py").write_text("x = 2\n")
    (tmp_path / "b.py").write_text("   \n\n")
    (tmp_path / "c.py").write_text("x  =  1\n")
    monkeypatch.setattr(Z, "_sh", _fake_sh(["a.py", "b.py", "c.py", "README.md"],
                                           {"a.py": "x = 1\n", "b.py": "y=1", "c.py": "x = 1"}))
    r = Z.check(str(tmp_path))
    assert r["zero"] is False
    assert r["changed"] == ["a.py", "b.py", "c.py"]
    assert r["empty"] == ["b.py"] and r["whitespace_only"] == ["c.py"]
    assert Z.summary(r) == "changed=3"


def test_zero_metric_only_whitespace_is_zero(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")
    (tmp_path / "c.py").write_text("x  =  1\n")
    monkeypatch.setattr(Z, "_sh", _fake_sh(["c.py"], {"c.py": "x = 1"}))
    r = Z.check(str(tmp_path))
    assert r["zero"] is True and r["whitespace_only"] == ["c.py"]
    assert "c.py" in Z.summary(r)


def test_zero_metric_new_file_counts_as_real(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")
    (tmp_path / "new.py").write_text("print(1)\n")
    monkeypatch.setattr(Z, "_sh", _fake_sh(["new.py"], {}))
    assert Z.check(str(tmp_path))["zero"] is False


def test_zero_metric_test_only_and_include_tests(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")
    (tmp_path / "test_a.py").write_text("def test(): pass\n")
    monkeypatch.setattr(Z, "_sh", _fake_sh(["test_a.py", "tests/x.py"], {}))
    r = Z.check(str(tmp_path))
    assert r["zero"] is False and r["test_only"] == ["test_a.py", "tests/x.py"]
    r2 = Z.check(str(tmp_path), include_tests=True)
    assert r2["changed"] == ["test_a.py", "tests/x.py"]


def test_zero_metric_git_failure_reported(tmp_path, monkeypatch):
    Z, _ = _load("zero_metric")

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("git", 1)
    monkeypatch.setattr(Z, "_sh", boom)
    r = Z.check(str(tmp_path))
    assert r["zero"] is True and r["err"]


def test_zero_metric_summary_edge():
    Z, _ = _load("zero_metric")
    assert Z.summary(None) == "zero=?"
    assert Z.summary({"zero": True}) == "ZERO (nista izmijenjeno)"
    assert Z.summary({"zero": True, "empty": ["e.py"]}) == "ZERO (e.py)"
    assert Z.summary({"zero": False, "changed": ["a"]}) == "changed=1"


# ------------------------------------------------------------ sandbox_policy
@pytest.fixture
def SP(monkeypatch):
    for k in ("GAMA_SANDBOX_LEVEL", "GAMA_SHELL_POLICY", "GAMA_SHELL_POLICY_DISABLE",
              "GAMA_ALLOW_DESTRUCTIVE", "GAMA_ALLOW_ROOT_SCAN", "GAMA_SWE_BASE"):
        monkeypatch.delenv(k, raising=False)
    return _load("sandbox_policy")[0]


def test_sandbox_resolve_level(SP, monkeypatch):
    assert SP.resolve_level({}) == "workspace"
    assert SP.resolve_level({"GAMA_SANDBOX_LEVEL": " READ_ONLY "}) == "read_only"
    assert SP.resolve_level({"GAMA_SANDBOX_LEVEL": "bogus"}) == "workspace"
    monkeypatch.setenv("GAMA_SANDBOX_LEVEL", "full")
    assert SP.resolve_level() == "full"


def test_shell_policy_allows_benign(SP):
    assert SP.shell_policy("ls -la") is None
    assert SP.shell_policy("") is None
    assert SP.shell_policy(None) is None
    assert SP.shell_policy("rm -rf /tmp/gama_work/x") is None
    assert SP.shell_policy("echo hi 2>/dev/null") is None


def test_shell_policy_blocks_destructive(SP):
    for cmd in ("rm -rf /etc/foo", "rm -rf /", "rm -rf ~", "rm -rf /*", "mkfs.ext4 /dev/sda1",
                "dd if=/dev/zero of=/dev/sda", "shutdown now", "echo x > /etc/passwd"):
        r = SP.shell_policy(cmd)
        assert r and r["ok"] is False and r["blocked"] == "shell_policy", cmd
    assert SP.shell_policy("rm -rf ../x")["blocked"] == "shell_policy"
    assert SP.shell_policy("rm -rf /tmp/../etc")["blocked"] == "shell_policy"


def test_shell_policy_root_scan(SP):
    assert SP.shell_policy("find / -name x")["blocked"] == "root_scan"
    assert SP.shell_policy("find / -maxdepth 2 -name x") is None
    assert SP.shell_policy("find /tmp -name x") is None
    assert SP.shell_policy("find / -name x", env={"GAMA_ALLOW_ROOT_SCAN": "1"}) is None


def test_shell_policy_overrides(SP):
    cmd = "rm -rf /etc/foo"
    assert SP.shell_policy(cmd, level="full") is None
    assert SP.shell_policy(cmd, env={"GAMA_ALLOW_DESTRUCTIVE": "yes"}) is None
    assert SP.shell_policy(cmd, env={"GAMA_SHELL_POLICY_DISABLE": "1"}) is None
    assert SP.shell_policy(cmd, env={"GAMA_SHELL_POLICY": "0"}) is None
    assert SP.shell_policy(cmd, env={"GAMA_SANDBOX_LEVEL": "full"}) is None


def test_shell_policy_extra_roots_and_swe_base(SP, tmp_path, monkeypatch):
    cmd = "rm -rf %s/build" % tmp_path
    assert SP.shell_policy(cmd, allow_roots=("/nonexistent_root",))["blocked"] == "shell_policy"
    assert SP.shell_policy(cmd, allow_roots=(str(tmp_path),)) is None
    base = tmp_path / "swe"
    monkeypatch.setenv("GAMA_SWE_BASE", str(base))
    assert SP.shell_policy("rm -rf %s/x" % base, allow_roots=("/nonexistent_root",)) is None


def test_shell_policy_fail_closed(SP, monkeypatch):
    def boom(extra=None):
        raise RuntimeError("boom")
    monkeypatch.setattr(SP, "_roots", boom)
    r = SP.shell_policy("rm -rf /tmp/x")
    assert r["blocked"] == "shell_policy_error" and "boom" in r["err"]


def test_level_gate(SP):
    assert SP.level_gate("fs_write", "full", mutating=("fs_write",)) is None
    r = SP.level_gate("fs_write", "read_only", mutating=("fs_write",))
    assert r["blocked"] == "sandbox_level" and r["tool"] == "fs_write"
    assert SP.level_gate("fs_read", "read_only", mutating=("fs_write",)) is None
    assert SP.level_gate("fs_write", "workspace", mutating=("fs_write",)) is None
    r = SP.level_gate("shell", "workspace", mutating_shell=("shell",), cmd="rm -rf /etc/x")
    assert r["blocked"] == "shell_policy"
    assert SP.level_gate("shell", "workspace", mutating_shell=("shell",), cmd="ls") is None
    r = SP.level_gate("shell", "read_only", mutating_shell=("shell",), cmd="ls")
    assert r["blocked"] == "sandbox_level"
    assert SP.level_gate("fs_write", None, mutating=("fs_write",),
                         env={"GAMA_SANDBOX_LEVEL": "read_only"})["blocked"] == "sandbox_level"


# ---------------------------------------------------------- permission_modes
@pytest.fixture
def PM(monkeypatch):
    m = _load("permission_modes")[0]
    for k in ("GAMA_PERMISSION_MODE", "GAMA_PRODUCT_STRICT", "GAMA_PROFILE", "GAMA_PUBLIC",
              "GAMA_DEFAULT_PERMISSION_MODE", "GAMA_PROFILE_ENFORCE_FS_ROOTS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(m, "_MODES_BY_SID", {})
    return m


def test_pm_normalize(PM):
    assert PM.normalize("yolo") == "yolo"
    assert PM.normalize("accept_edits") == "acceptEdits"
    assert PM.normalize("ACCEPT-EDITS") == "acceptEdits"
    assert PM.normalize("PLAN") == "plan"
    assert PM.normalize("garbage") == "default"
    assert PM.normalize(None) == "default"


def test_pm_set_get_clear(PM):
    assert PM.set_mode("", "plan")["ok"] is False
    assert PM.set_mode("s1", "edits") == {"ok": True, "sid": "s1", "mode": "acceptEdits"}
    assert PM.get_mode("s1") == "acceptEdits"
    assert PM.current_mode("s1") == "acceptEdits"
    PM.clear_mode("s1")
    assert PM.get_mode("s1") == ""
    PM.clear_mode("never-set")


def test_pm_set_mode_overflow_clears(PM):
    for i in range(2001):
        PM._MODES_BY_SID[str(i)] = "plan"
    PM.set_mode("new", "ask")
    assert list(PM._MODES_BY_SID) == ["new"]


def test_pm_current_mode_precedence(PM, monkeypatch):
    assert PM.current_mode() == "acceptEdits"
    monkeypatch.setenv("GAMA_DEFAULT_PERMISSION_MODE", "yolo")
    assert PM.current_mode() == "yolo"
    monkeypatch.setenv("GAMA_PRODUCT_STRICT", "1")
    assert PM.current_mode() == "default"
    monkeypatch.setenv("GAMA_PERMISSION_MODE", "plan")
    assert PM.current_mode() == "plan"
    PM.set_mode("sid", "ask")
    assert PM.current_mode("sid") == "ask"
    assert PM.current_mode("other") == "plan"


def test_pm_current_mode_internal_profile_is_default(PM, monkeypatch):
    monkeypatch.setenv("GAMA_PROFILE", "internal")
    assert PM.current_mode() == "default"
    monkeypatch.setenv("GAMA_PUBLIC", "1")
    assert PM.current_mode() == "acceptEdits"


def _base(eff="allow"):
    return {"effect": eff, "action": "tool", "resource": "", "rule": None}


def test_pm_apply_mode_matrix(PM):
    assert PM.apply_mode("default", "shell", {}, _base())["effect"] == "allow"
    d = PM.apply_mode("plan", "shell", {}, _base())
    assert d["effect"] == "deny" and "plan" in d["err"] and d["mode"] == "plan"
    assert PM.apply_mode("plan", "fs_read", {}, _base())["effect"] == "allow"
    assert PM.apply_mode("ask", "fs_write", {}, _base())["effect"] == "ask"
    assert PM.apply_mode("ask", "fs_read", {}, _base())["effect"] == "allow"
    assert PM.apply_mode("acceptEdits", "fs_write", {}, _base("ask"))["effect"] == "allow"
    assert PM.apply_mode("acceptEdits", "shell", {}, _base("allow"))["effect"] == "ask"
    assert PM.apply_mode("acceptEdits", "shell", {}, _base("ask"))["effect"] == "ask"
    assert PM.apply_mode("acceptEdits", "mail", {}, _base("allow"))["effect"] == "ask"
    assert PM.apply_mode("yolo", "shell", {}, _base("ask"))["effect"] == "allow"


@pytest.mark.parametrize("mode", ["default", "plan", "ask", "acceptEdits", "yolo"])
def test_pm_deny_never_loosened(PM, mode):
    b = _base("deny")
    assert PM.apply_mode(mode, "fs_write", {}, b) == b


def test_pm_apply_mode_none_base_and_no_mutation(PM):
    d = PM.apply_mode("ask", "shell", {}, None)
    assert d["effect"] == "ask"
    b = _base()
    PM.apply_mode("plan", "shell", {}, b)
    assert b["effect"] == "allow"


def test_pm_tool_name_case_insensitive(PM):
    assert PM.apply_mode("plan", " SHELL ", {}, _base())["effect"] == "deny"


def test_pm_profile_helpers_fail_soft(PM, monkeypatch):
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", None)
    assert PM.resolve_profile("plan")["ok"] is False
    assert PM.resolve_profile("plan")["permission_mode"] == "plan"
    assert PM.resolve_child_profile({})["ok"] is False
    assert PM.current_profile() is None
    assert PM.apply_profile_gate("s", "shell")["effect"] == "deny"
    assert PM.child_profile_for_sid("s") is None


def test_pm_apply_profile_gate_with_fake_profiles(PM, monkeypatch):
    fake = types.SimpleNamespace(
        get_active_profile=lambda: None,
        get_profile=lambda m, overrides=None: {"mode": m},
        check_tool=lambda prof, tool, args: {"effect": "deny", "reason": "path_outside_fs_roots"},
        child_profile=lambda p, kind="subagent", overrides=None: dict(p, kind=kind),
    )
    monkeypatch.setitem(sys.modules, "gama_permission_profiles", fake)
    assert PM.current_profile() == {"mode": "acceptEdits"}
    assert PM.apply_profile_gate("s", "fs_write") == {
        "effect": "allow", "reason": "fs_roots_deferred_to_harness"}
    monkeypatch.setenv("GAMA_PROFILE_ENFORCE_FS_ROOTS", "1")
    assert PM.apply_profile_gate("s", "fs_write")["effect"] == "deny"
    assert PM.child_profile_for_sid("s", parent_profile={"ok": True, "a": 1}, kind="plugin") == {
        "a": 1, "kind": "plugin"}
    assert PM.resolve_profile("plan") == {"ok": True, "mode": "plan"}


# ---------------------------------------------------------------- multimedia
def test_multimedia_missing_files():
    M, _ = _load("multimedia")
    assert "ne postoji" in M.transcribe("/nonexistent/a.wav")
    assert "ne postoji" in M.transcribe("")
    assert "ne postoji" in M.analyze_image(None)
    assert "ne postoji" in M.analyze_image("/nonexistent/i.png")


class _Resp:
    def __init__(self, payload):
        self._b = json.dumps(payload).encode()

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_multimedia_transcribe_mocked(tmp_path, monkeypatch):
    M, _ = _load("multimedia")
    f = tmp_path / "a.wav"
    f.write_bytes(b"RIFFdata")
    seen = {}

    def fake_open(req, timeout=None):
        seen["req"] = req
        seen["timeout"] = timeout
        return _Resp({"text": "  zdravo  "})
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    assert M.transcribe(str(f), timeout=3) == "zdravo"
    assert seen["timeout"] == 3
    assert seen["req"].get_method() == "POST"
    assert b"RIFFdata" in seen["req"].data and b'filename="a.wav"' in seen["req"].data
    assert seen["req"].get_header("Content-type").startswith("multipart/form-data; boundary=")


def test_multimedia_transcribe_error_is_string(tmp_path, monkeypatch):
    M, _ = _load("multimedia")
    f = tmp_path / "a.wav"
    f.write_bytes(b"x")

    def boom(*a, **k):
        raise OSError("down")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    assert M.transcribe(str(f)).startswith("[Transkripcija nije uspjela: OSError")


def test_multimedia_analyze_image_mocked(tmp_path, monkeypatch):
    M, _ = _load("multimedia")
    f = tmp_path / "i.png"
    f.write_bytes(b"\x89PNG")
    seen = {}

    def fake_open(req, timeout=None):
        seen["body"] = json.loads(req.data)
        return _Resp({"choices": [{"message": {"content": " opis "}}]})
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    assert M.analyze_image(str(f), prompt="sta?") == "opis"
    content = seen["body"]["messages"][1]["content"]
    assert content[0]["text"] == "sta?"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Resp({"choices": []}))
    assert "prazan odgovor" in M.analyze_image(str(f))

    def boom(*a, **k):
        raise ValueError("x")
    monkeypatch.setattr(urllib.request, "urlopen", boom)
    assert M.analyze_image(str(f)).startswith("[Analiza slike nije uspjela: ValueError")


# -------------------------------------------------------------- partial_meta
def test_partial_meta_empty():
    PM, _ = _load("partial_meta")
    m = PM.build_partial_meta(None)
    assert m["partial"] is True and m["timeout"] is True and m["status"] == "partial"
    assert m["progress_available"] is False and m["steps"] == 0
    assert m["trajectory_tail"] == [] and m["jobs"] == []
    assert "timeout_s" not in m and "elapsed_ms" not in m
    assert PM.build_partial_meta("not-a-dict")["progress_available"] is False
    assert PM.build_partial_meta({})["progress_available"] is False


def test_partial_meta_full_progress():
    PM, _ = _load("partial_meta")
    prog = {"steps": "5", "tool_calls": 7, "phase": "run", "current_tool": "shell",
            "last_content": "x" * 900, "tokens": "100", "cost_usd": 0.12345678,
            "started_ts": 10.5, "llm_started_ts": 0,
            "trajectory": [{"name": "fs_read", "ok": 1, "path": "a"},
                           "junk",
                           {"tool": "shell", "cmd": "ls", "rc": ["x"], "err": "e" * 500}],
            "jobs": [{"job_id": "j1", "pid": 5, "status": "running"}, {"job_id": "j1"}, {"x": 1},
                     {"pid": 9, "log": "l", "tool": "t"}]}
    m = PM.build_partial_meta(prog, timeout_s=30, elapsed_ms=31000, reason="r")
    assert m["steps"] == 5 and m["tokens"] == 100 and m["cost_usd"] == 0.123457
    assert len(m["last_content"]) == 500
    assert m["last_tool"] == "shell"
    assert m["reason"] == "r" and m["timeout_s"] == 30 and m["elapsed_ms"] == 31000
    assert m["started_ts"] == 10.5 and "llm_started_ts" not in m
    t = m["trajectory_tail"]
    assert t[0] == {"tool": "fs_read", "ok": True, "path": "a"}
    assert t[1]["rc"] == "['x']" and len(t[1]["err"]) == 160 and t[1]["cmd"] == "ls"
    assert [j["job_id"] for j in m["jobs"]] == ["j1", "9"]
    json.dumps(m)


def test_partial_meta_caps_and_bad_values():
    PM, _ = _load("partial_meta")
    traj = [{"tool": "t%d" % i, "ok": True} for i in range(30)]
    jobs = [{"job_id": "j%d" % i} for i in range(20)]
    m = PM.build_partial_meta({"trajectory_tail": traj, "jobs": jobs, "steps": "bad",
                               "cost_usd": float("nan"), "started_ts": "bad"}, reason="")
    assert len(m["trajectory_tail"]) == PM.MAX_TRAJ and m["trajectory_tail"][-1]["tool"] == "t29"
    assert [j["job_id"] for j in m["jobs"]] == ["j%d" % i for i in range(12, 20)]
    assert m["steps"] == 0 and m["cost_usd"] == 0.0 and "started_ts" not in m
    assert m["reason"] == "envelope_timeout"


def test_partial_meta_format_summary():
    PM, _ = _load("partial_meta")
    assert PM.format_partial_summary(None) == ""
    assert PM.format_partial_summary({}) == ""
    assert "Nema" in PM.format_partial_summary({"progress_available": False, "x": 1})
    s = PM.format_partial_summary(PM.build_partial_meta(
        {"steps": 2, "tool_calls": 3, "phase": "p", "last_tool": "lt",
         "jobs": [{"job_id": "a"}, {"job_id": "b"}]}))
    assert s == "Djelimicni napredak prije isteka: steps=2 tool_calls=3 phase=p last_tool=lt jobs=a,b."
    assert PM.format_partial_summary({"progress_available": True, "jobs": [1]}) == ""
