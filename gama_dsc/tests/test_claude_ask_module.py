"""Offline characterization tests for gama_claude_ask.claude_ask and harness wrapper g.claude_ask."""
import json
import os
import subprocess
import time
import types

import pytest

import gama_claude_ask as mod
import gama_harness as g


class _SSH:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def exec(self, host, cmd, timeout=None):
        self.calls.append((host, cmd, timeout))
        if self.exc:
            raise self.exc
        return self.result if self.result is not None else {}


def _ns(ssh=None, limit_words=("session limit", "quota"), state=None):
    logs, fb_calls, marks = [], [], []
    state = state if state is not None else {"until": 0.0}

    def fallback(p, t):
        fb_calls.append((p, t))
        return {"ok": True, "answer": "FB", "engine": "qwen"}

    def hit(txt):
        t = str(txt or "").lower()
        return any(w in t for w in limit_words)

    def mark(txt, src):
        marks.append((txt, src))
        state["until"] = time.time() + 999

    ns = types.SimpleNamespace(
        SSH=ssh, _CLAUDE_LIMIT_STATE=state, _claude_fallback=fallback,
        _claude_limit_hit=hit, _claude_mark_limit=mark, json=json,
        log=lambda *a, **k: logs.append(a[0]), os=os, time=time)
    ns.logs, ns.fb_calls, ns.marks = logs, fb_calls, marks
    return ns


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("GAMA_CLAUDE_FORCE_LIMIT", "GAMA_CLAUDE_SAY_MAX", "GAMA_CLAUDE_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(os.path, "exists", lambda p: False)  # no local CLI by default


def _cli(monkeypatch, out="", err="", rc=0, exc=None):
    calls = []
    monkeypatch.setattr(os.path, "exists", lambda p: p == "/usr/bin/claude")

    def run(argv, **kw):
        calls.append((argv, kw))
        if exc:
            raise exc
        return types.SimpleNamespace(stdout=out, stderr=err, returncode=rc)

    monkeypatch.setattr(subprocess, "run", run)
    return calls


def test_cli_success(monkeypatch):
    ns = _ns()
    calls = _cli(monkeypatch, out="  hello  ")
    r = mod.claude_ask(ns, "hi")
    assert r == {"ok": True, "answer": "hello", "via": "claude-cli-local"}
    argv, kw = calls[0]
    assert argv[:2] == ["claude", "-p"] and argv[-1] == "hi"
    assert argv[argv.index("--model") + 1] == "sonnet"
    assert kw["timeout"] == 200 and kw["cwd"] == "/tmp"
    assert not ns.fb_calls


def test_cli_custom_model_and_timeout_floor(monkeypatch):
    monkeypatch.setenv("GAMA_CLAUDE_MODEL", "opus")
    calls = _cli(monkeypatch, out="ok!!")
    mod.claude_ask(_ns(), "x", timeout=10)
    argv, kw = calls[0]
    assert argv[argv.index("--model") + 1] == "opus"
    assert kw["timeout"] == 40
    calls.clear()
    mod.claude_ask(_ns(), "x", timeout=500)
    assert calls[0][1]["timeout"] == 500


def test_cli_success_clears_limit_state(monkeypatch):
    ns = _ns(state={"until": time.time() - 5})
    _cli(monkeypatch, out="fine")
    mod.claude_ask(ns, "q")
    assert ns._CLAUDE_LIMIT_STATE["until"] == 0.0


def test_cli_answer_truncated_by_say_max(monkeypatch):
    monkeypatch.setenv("GAMA_CLAUDE_SAY_MAX", "5")
    _cli(monkeypatch, out="abcdefghij")
    assert mod.claude_ask(_ns(), "q")["answer"] == "abcde"


def test_cli_nonzero_rc_logs_and_falls_to_fallback(monkeypatch):
    ns = _ns()
    _cli(monkeypatch, out="", err="boom", rc=2)
    r = mod.claude_ask(ns, "q")
    assert any("CLAUDE_CLI_RC_V1 rc=2" in l for l in ns.logs)
    assert r["answer"] == "FB" and r["primary_engine"] == "claude" and "ms" in r


@pytest.mark.parametrize("out", ["Not logged in", "please run /login now", "ab"])
def test_cli_rejected_outputs_fall_through(monkeypatch, out):
    ns = _ns()
    _cli(monkeypatch, out=out)
    r = mod.claude_ask(ns, "q")
    assert r["answer"] == "FB" and len(ns.fb_calls) == 1


def test_cli_missing_goes_to_fallback():
    ns = _ns()
    r = mod.claude_ask(ns, "q")
    assert r["answer"] == "FB" and r["primary_engine"] == "claude"
    assert isinstance(r["ms"], int)


def test_cli_timeout_swallowed(monkeypatch):
    ns = _ns()
    _cli(monkeypatch, exc=subprocess.TimeoutExpired("claude", 40))
    assert mod.claude_ask(ns, "q")["answer"] == "FB"


def test_cli_limit_in_stdout_marks_and_falls_back(monkeypatch):
    ns = _ns()
    _cli(monkeypatch, out="You hit your session limit")
    r = mod.claude_ask(ns, "q")
    assert ns.marks == [("You hit your session limit", "cli")]
    assert ns._CLAUDE_LIMIT_STATE["until"] > time.time()
    assert r["answer"] == "FB" and r["primary_engine"] == "claude"


def test_breaker_active_skips_primary(monkeypatch):
    ns = _ns(ssh=_SSH({"stdout": "x"}), state={"until": time.time() + 100})
    calls = _cli(monkeypatch, out="never")
    r = mod.claude_ask(ns, "q", timeout=77)
    assert not calls
    assert ns.SSH.calls == []
    assert r["limit_cached"] is True and r["skipped_primary"] == "claude"
    assert r["primary_engine"] == "claude"
    assert ns.fb_calls == [("q", 77)]
    assert any("session_limit(breaker)" in l for l in ns.logs)


def test_breaker_expired_not_used(monkeypatch):
    ns = _ns(state={"until": time.time() - 1})
    _cli(monkeypatch, out="answer!")
    assert mod.claude_ask(ns, "q")["via"] == "claude-cli-local"


@pytest.mark.parametrize("v", ["1", "true", "ON", " yes "])
def test_force_limit_drill(monkeypatch, v):
    monkeypatch.setenv("GAMA_CLAUDE_FORCE_LIMIT", v)
    ns = _ns()
    calls = _cli(monkeypatch, out="never")
    r = mod.claude_ask(ns, "q")
    assert not calls
    assert r["forced_drill"] is True and r["fallback_reason"] == "session_limit(drill)"
    assert r["fallback_from"] == "claude" and r["primary_engine"] == "claude"
    assert any("session_limit(drill) -> qwen" in l for l in ns.logs)


def test_force_limit_off_values(monkeypatch):
    monkeypatch.setenv("GAMA_CLAUDE_FORCE_LIMIT", "0")
    _cli(monkeypatch, out="real")
    assert mod.claude_ask(_ns(), "q")["via"] == "claude-cli-local"


def test_remote_success_result_key():
    ssh = _SSH({"stdout": json.dumps({"result": "R", "ok": True})})
    r = mod.claude_ask(_ns(ssh=ssh), "it's", timeout=200)
    assert r == {"ok": True, "answer": "R", "via": "claude-remote1"}
    host, cmd, to = ssh.calls[0]
    assert host == "remote1" and to == 200
    assert "127.0.0.1:8066/ask" in cmd and "-m 180" in cmd
    assert "'\\''" in cmd  # single quote escaped


@pytest.mark.parametrize("key", ["answer", "reply"])
def test_remote_alt_keys(key):
    ssh = _SSH({"stdout": json.dumps({key: "A"})})
    assert mod.claude_ask(_ns(ssh=ssh), "q")["answer"] == "A"


def test_remote_ok_false_propagates():
    ssh = _SSH({"stdout": json.dumps({"result": "R", "ok": False})})
    assert mod.claude_ask(_ns(ssh=ssh), "q")["ok"] is False


def test_remote_timeout_floor_in_curl():
    ssh = _SSH({"stdout": json.dumps({"result": "R"})})
    mod.claude_ask(_ns(ssh=ssh), "q", timeout=30)
    assert "-m 30 " in ssh.calls[0][1]


def test_remote_plain_text_non_json():
    ssh = _SSH({"stdout": " plain text "})
    r = mod.claude_ask(_ns(ssh=ssh), "q")
    assert r == {"ok": True, "answer": "plain text", "via": "claude-remote1"}


def test_remote_json_without_known_keys_returns_raw():
    raw = json.dumps({"foo": 1})
    r = mod.claude_ask(_ns(ssh=_SSH({"stdout": raw})), "q")
    assert r["answer"] == raw


def test_remote_limit_in_json_marks_and_falls_back():
    ns = _ns(ssh=_SSH({"stdout": json.dumps({"result": "quota exceeded"})}))
    r = mod.claude_ask(ns, "q")
    assert ns.marks == [("quota exceeded", "remote1")]
    assert r["answer"] == "FB" and r["primary_engine"] == "claude"


def test_remote_limit_in_plain_text_marks_and_falls_back():
    ns = _ns(ssh=_SSH({"stdout": "session limit reached"}))
    r = mod.claude_ask(ns, "q")
    assert ns.marks == [("session limit reached", "remote1")]
    assert r["answer"] == "FB"


def test_remote_success_clears_state():
    ns = _ns(ssh=_SSH({"stdout": json.dumps({"result": "R"})}), state={"until": time.time() - 1})
    mod.claude_ask(ns, "q")
    assert ns._CLAUDE_LIMIT_STATE["until"] == 0.0


def test_remote_empty_stdout_falls_back():
    ns = _ns(ssh=_SSH({"stdout": ""}))
    assert mod.claude_ask(ns, "q")["answer"] == "FB"


def test_remote_exception_falls_back():
    ns = _ns(ssh=_SSH(exc=RuntimeError("ssh down")))
    assert mod.claude_ask(ns, "q")["answer"] == "FB"


def test_ssh_none_skips_remote():
    assert mod.claude_ask(_ns(ssh=None), "q")["answer"] == "FB"


def test_cli_failure_then_remote_success(monkeypatch):
    _cli(monkeypatch, out="", err="x", rc=1)
    ssh = _SSH({"stdout": json.dumps({"result": "R"})})
    assert mod.claude_ask(_ns(ssh=ssh), "q")["via"] == "claude-remote1"


def test_fallback_result_passthrough_failure():
    ns = _ns()
    ns._claude_fallback = lambda p, t: {"ok": False, "err": "all failed"}
    r = mod.claude_ask(ns, "q")
    assert r["ok"] is False and r["err"] == "all failed"
    assert r["primary_engine"] == "claude" and "ms" in r


def test_prompt_empty_and_none():
    ns = _ns()
    mod.claude_ask(ns, "")
    mod.claude_ask(ns, None)
    assert ns.fb_calls == [("", 200), ("None", 200)]


def test_prompt_truncated_to_6000(monkeypatch):
    ns = _ns()
    calls = _cli(monkeypatch, out="fine")
    mod.claude_ask(ns, "a" * 10000)
    assert len(calls[0][0][-1]) == 6000
    ns2 = _ns()
    monkeypatch.setattr(os.path, "exists", lambda p: False)
    mod.claude_ask(ns2, "b" * 7000, timeout=5)
    assert len(ns2.fb_calls[0][0]) == 6000 and ns2.fb_calls[0][1] == 5


def test_default_timeout_passed_to_fallback():
    ns = _ns()
    mod.claude_ask(ns, "q")
    assert ns.fb_calls[0][1] == 200


def test_wrapper_defaults_and_forwarding(monkeypatch):
    seen = []
    monkeypatch.setattr(
        g, "claude_ask_core",
        lambda h, p, timeout=None: seen.append((h, p, timeout)) or {"ok": 1})
    assert g.claude_ask("hey") == {"ok": 1}
    assert g.claude_ask("hey", timeout=9) == {"ok": 1}
    assert g.claude_ask("hey", 7) == {"ok": 1}
    assert seen == [(g, "hey", 200), (g, "hey", 9), (g, "hey", 7)]


def test_wrapper_signature_defaults():
    import inspect
    assert inspect.signature(g.claude_ask).parameters["timeout"].default == 200
    assert inspect.signature(mod.claude_ask).parameters["timeout"].default == 200
