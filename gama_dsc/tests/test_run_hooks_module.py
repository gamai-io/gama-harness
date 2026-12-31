"""Offline characterization tests for gama_run_hooks.run_hooks and harness wrapper g._run_hooks."""
import json
import subprocess
import types

import gama_run_hooks as rh


class _PR:
    def __init__(self, rc=0, out="", err=""):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


def _ns(chain=None, match=True, run=None, http=None, load_exc=None, workdir="/wd"):
    logs, calls = [], {"run": [], "http": [], "env": []}
    stats = {"errors": 0}

    def _load():
        if load_exc:
            raise load_exc
        return chain or {}

    def _run(argv, **kw):
        calls["run"].append((argv, kw))
        if isinstance(run, BaseException):
            raise run
        return run if run is not None else _PR()

    def _http(h, payload):
        calls["http"].append((h, payload))
        if isinstance(http, BaseException):
            raise http
        return http if http is not None else (0, "", "")

    def _env(sid, tool):
        calls["env"].append((sid, tool))
        return {"SID": str(sid), "TOOL": str(tool)}

    sp = types.SimpleNamespace(run=_run, TimeoutExpired=subprocess.TimeoutExpired)
    ns = types.SimpleNamespace(
        WORKDIR=workdir, _HOOKS_STATS=stats, _hook_env=_env,
        _hook_match=(match if callable(match) else (lambda m, t: match)),
        _hooks_load=_load, _http_hook_call=_http, json=json,
        log=lambda m, lvl="info": logs.append((lvl, m)), subprocess=sp)
    return ns, logs, calls, stats


def _cmd(**kw):
    d = {"argv": ["echo", "x"], "timeout_s": 3.0, "matcher": None}
    d.update(kw)
    return d


def test_empty_hooks():
    ns, logs, calls, _ = _ns({})
    r = rh.run_hooks(ns, "PreToolUse", {}, tool="t")
    assert r == {"blocked": False, "args": None, "context": [], "reason": "", "ran": 0, "errors": []}
    assert calls["run"] == []


def test_load_error_pretooluse_fail_closed():
    ns, logs, _, _ = _ns(load_exc=RuntimeError("boom"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "hooks load error"
    assert r["errors"] == ["load: boom"]
    assert logs and logs[0][0] == "error"


def test_load_error_other_event_fail_open():
    ns, logs, _, _ = _ns(load_exc=RuntimeError("boom"))
    r = rh.run_hooks(ns, "PostToolUse", {})
    assert not r["blocked"] and r["errors"] == ["load: boom"] and logs == []


def test_matcher_filter_skips_for_tool_events_only():
    ns, _, calls, _ = _ns({"PreToolUse": [_cmd()], "Stop": [_cmd()]}, match=False)
    assert rh.run_hooks(ns, "PreToolUse", {}, tool="t")["ran"] == 0
    assert rh.run_hooks(ns, "Stop", {}, tool="t")["ran"] == 1
    assert len(calls["run"]) == 1


def test_event_filter():
    ns, _, calls, _ = _ns({"PostToolUse": [_cmd()]})
    assert rh.run_hooks(ns, "PreToolUse", {}, tool="t")["ran"] == 0
    assert calls["run"] == []


def test_command_success_payload_and_env():
    out = json.dumps({"args": {"a": 1}, "context": "ctx"})
    ns, _, calls, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(0, out + "\n"))
    payload = {"sid": "S1", "x": "č"}
    r = rh.run_hooks(ns, "PreToolUse", payload, tool="bash")
    assert r["ran"] == 1 and not r["blocked"]
    assert r["args"] == {"a": 1} and r["context"] == ["ctx"]
    argv, kw = calls["run"][0]
    assert argv == ["echo", "x"]
    assert json.loads(kw["input"]) == payload and "č" in kw["input"]
    assert kw["cwd"] == "/wd" and kw["timeout"] == 3.0 and kw["shell"] is False
    assert kw["capture_output"] and kw["text"]
    assert kw["env"] == {"SID": "S1", "TOOL": "bash"}
    assert calls["env"] == [("S1", "bash")]


def test_non_dict_payload_sid_none_and_context_truncated():
    out = json.dumps({"context": "x" * 2000})
    ns, _, calls, _ = _ns({"Stop": [_cmd()]}, run=_PR(0, out))
    r = rh.run_hooks(ns, "Stop", "str")
    assert calls["env"] == [(None, None)]
    assert len(r["context"][0]) == 1200


def test_last_line_json_fallback():
    ns, _, _, _ = _ns({"PostToolUse": [_cmd()]}, run=_PR(0, 'noise\n{"context": "c"}'))
    assert rh.run_hooks(ns, "PostToolUse", {})["context"] == ["c"]


def test_invalid_json_ignored():
    ns, _, _, _ = _ns({"PostToolUse": [_cmd()]}, run=_PR(0, "garbage"))
    r = rh.run_hooks(ns, "PostToolUse", {})
    assert r["ran"] == 1 and r["context"] == [] and r["args"] is None


def test_pretool_allow_false_and_deny_block():
    ns, _, _, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(0, '{"allow": false, "reason": "no"}'))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "no"
    ns, _, _, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(0, '{"deny": true}'))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "hook deny"


def test_allow_false_ignored_for_post_event():
    ns, _, _, _ = _ns({"PostToolUse": [_cmd()]}, run=_PR(0, '{"allow": false}'))
    assert not rh.run_hooks(ns, "PostToolUse", {})["blocked"]


def test_stop_decision_block():
    for ev in ("Stop", "AgentStop"):
        ns, _, _, _ = _ns({ev: [_cmd()]}, run=_PR(0, '{"decision": "BLOCK", "reason": "r"}'))
        r = rh.run_hooks(ns, ev, {})
        assert r["blocked"] and r["reason"] == "r"
    ns, _, _, _ = _ns({"Stop": [_cmd()]}, run=_PR(0, '{"decision": "block"}'))
    assert rh.run_hooks(ns, "Stop", {})["reason"] == "nije gotovo"


def test_exit2_blocks_pretool_with_reason_from_json_or_stderr():
    ns, logs, _, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(2, '{"reason": "jr"}', "se"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "jr" and r["ran"] == 1
    assert any("exit2" in m for _, m in logs)
    ns, _, _, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(2, "", "stderr msg"))
    assert rh.run_hooks(ns, "PreToolUse", {})["reason"] == "stderr msg"
    ns, _, _, _ = _ns({"PreToolUse": [_cmd()]}, run=_PR(2))
    assert rh.run_hooks(ns, "PreToolUse", {})["reason"] == "hook"


def test_exit2_does_not_block_other_events():
    ns, _, _, _ = _ns({"PostToolUse": [_cmd()]}, run=_PR(2))
    assert not rh.run_hooks(ns, "PostToolUse", {})["blocked"]


def test_nonzero_rc_on_error_block_vs_open():
    ns, logs, _, stats = _ns({"PreToolUse": [_cmd(on_error="block")]}, run=_PR(1))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "hook error rc=1" and r["errors"] == ["rc=1"]
    assert stats["errors"] == 1
    ns, logs, _, stats = _ns({"PreToolUse": [_cmd(on_error="allow")]}, run=_PR(3, "", "bad\nline"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert not r["blocked"] and r["errors"] == ["rc=3"] and stats["errors"] == 1
    assert any("HOOK_CRASH_SAFE_V1" in m and "bad line" in m for _, m in logs)


def test_timeout_command_blocks_when_on_error_block():
    exc = subprocess.TimeoutExpired(["echo"], 3)
    ns, logs, _, stats = _ns({"PreToolUse": [_cmd(on_error="block")]}, run=exc)
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "hook timeout (3.0s)"
    assert r["errors"] == ["timeout:PreToolUse"] and r["ran"] == 0
    assert stats["errors"] == 1 and logs[0][0] == "warn" and "echo x" in logs[0][1]


def test_timeout_command_open_and_other_event():
    exc = subprocess.TimeoutExpired(["echo"], 3)
    ns, _, _, _ = _ns({"PreToolUse": [_cmd()]}, run=exc)
    assert not rh.run_hooks(ns, "PreToolUse", {})["blocked"]
    ns, _, _, _ = _ns({"Stop": [_cmd(on_error="block")]}, run=exc)
    assert not rh.run_hooks(ns, "Stop", {})["blocked"]


def test_exec_exception_paths():
    ns, logs, _, stats = _ns({"PreToolUse": [_cmd(on_error="block")]}, run=OSError("nope"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert r["blocked"] and r["reason"] == "hook exec error: nope"
    assert r["errors"] == ["exec:nope"] and stats["errors"] == 1
    ns, logs, _, _ = _ns({"PreToolUse": [_cmd()]}, run=OSError("nope"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert not r["blocked"] and any("HOOK_CRASH_SAFE_V1" in m for _, m in logs)


def test_http_hook_response_context_args_and_block():
    h = {"http": {"url": "http://x"}, "matcher": None}
    resp = (0, json.dumps({"allow": False, "reason": "http no", "args": {"k": 2}, "context": "hc"}), "")
    ns, _, calls, _ = _ns({"PreToolUse": [h]}, http=resp)
    r = rh.run_hooks(ns, "PreToolUse", {"sid": "s"}, tool="t")
    assert r["blocked"] and r["reason"] == "http no"
    assert r["args"] == {"k": 2} and r["context"] == ["hc"] and r["ran"] == 1
    assert calls["http"] == [(h, {"sid": "s"})] and calls["run"] == []


def test_http_errors_always_fail_open():
    h = {"http": {"url": "http://x"}, "timeout_s": 2.0, "on_error": "block"}
    ns, logs, _, stats = _ns({"PreToolUse": [h]}, http=subprocess.TimeoutExpired("u", 2))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert not r["blocked"] and r["errors"] == ["timeout:PreToolUse"]
    assert "http://x" in logs[0][1] and logs[0][1].endswith(" http)")
    ns, logs, _, stats = _ns({"PreToolUse": [h]}, http=RuntimeError("down"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert not r["blocked"] and r["errors"] == ["exec:down"] and stats["errors"] == 1
    assert "http, fail-open" in logs[-1][1]
    ns, _, _, stats = _ns({"PreToolUse": [h]}, http=(5, "", "e"))
    r = rh.run_hooks(ns, "PreToolUse", {})
    assert not r["blocked"] and r["errors"] == ["rc=5"] and stats["errors"] == 1


def test_multiple_hooks_accumulate():
    chain = {"PostToolUse": [_cmd(), _cmd(), _cmd()]}
    outs = iter([_PR(0, '{"context": "a"}'), _PR(0, '{"args": {"z": 1}}'), _PR(0, '{"context": "b"}')])
    ns, _, calls, _ = _ns(chain)
    ns.subprocess.run = lambda argv, **kw: next(outs)
    r = rh.run_hooks(ns, "PostToolUse", {})
    assert r["ran"] == 3 and r["context"] == ["a", "b"] and r["args"] == {"z": 1}


def test_non_dict_args_ignored():
    ns, _, _, _ = _ns({"PostToolUse": [_cmd()]}, run=_PR(0, '{"args": [1]}'))
    assert rh.run_hooks(ns, "PostToolUse", {})["args"] is None


def test_harness_wrapper_forwards_tool_kwarg(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(harness, event, payload, tool=None):
        seen.update(harness=harness, event=event, payload=payload, tool=tool)
        return "R"

    monkeypatch.setattr(g, "_run_hooks_core", fake)
    assert g._run_hooks("Stop", {"a": 1}, tool="bash") == "R"
    assert seen["harness"] is g and seen["event"] == "Stop"
    assert seen["payload"] == {"a": 1} and seen["tool"] == "bash"
    g._run_hooks("Stop", {})
    assert seen["tool"] is None


def test_harness_wrapper_live_empty(monkeypatch):
    import gama_harness as g
    monkeypatch.setattr(g, "_hooks_load", lambda: {})
    r = g._run_hooks("PreToolUse", {}, tool="t")
    assert r["ran"] == 0 and not r["blocked"]
