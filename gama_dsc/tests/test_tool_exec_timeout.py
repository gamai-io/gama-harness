"""Offline tests for hard tool-execution wall timeout + process-group kill.

Covers the `run`/local-shell hang seen in benchmark parse_duration:
- local shell timeout returns promptly and kills the whole process group
- outer _exec_tool_timed timeout kills registered pgids, emits PostToolUse and UI tool_result
- worker finishing after timeout does not emit a duplicate PostToolUse
"""
import io
import os
import signal
import subprocess
import threading
import time

import pytest

import gama_harness as g


class _FakePipe(io.StringIO):
    def close(self):
        pass


class _FakeTimeoutPopen:
    calls = []

    def __init__(self, *args, **kwargs):
        _FakeTimeoutPopen.calls.append((args, kwargs))
        self.pid = 424242
        self.returncode = None
        self.stdout = _FakePipe("")
        self.stderr = _FakePipe("")
        self._wait_calls = 0

    def wait(self, timeout=None):
        self._wait_calls += 1
        if self._wait_calls == 1:
            raise subprocess.TimeoutExpired("cmd", timeout)
        if self._wait_calls == 2:
            raise subprocess.TimeoutExpired("cmd", timeout)
        self.returncode = -9
        return self.returncode

    def terminate(self):
        pass

    def kill(self):
        pass


def test_local_shell_raw_timeout_kills_process_group(monkeypatch):
    _FakeTimeoutPopen.calls = []
    monkeypatch.setattr(g, "_fastio_shell_cached", lambda *a, **k: None)
    monkeypatch.setattr(g, "_fastio_shell_store", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    monkeypatch.setattr(g, "_require_sandbox_enabled", lambda: False)
    monkeypatch.setattr(g, "_stash_note", lambda *a, **k: None)
    monkeypatch.setattr(g, "_work_keep_note", lambda *a, **k: None)
    monkeypatch.setattr(g, "_chat_shell_write_blocked", lambda cmd: {"blocked": False})
    monkeypatch.setattr(g, "_CUR_SID_V", g._CUR_SID_V)
    monkeypatch.setattr(g.subprocess, "Popen", _FakeTimeoutPopen)
    killed = []
    monkeypatch.setattr(g.os, "killpg", lambda pid, sig: killed.append((int(pid), sig)))
    monkeypatch.setattr(g, "_pgid_register", lambda *a, **k: None)
    monkeypatch.setattr(g, "_pgid_unregister", lambda *a, **k: None)

    t0 = time.monotonic()
    r = g._local_shell_raw("echo hang", timeout=0.2, cwd="/tmp")
    dt = time.monotonic() - t0

    assert r.get("ok") is False and r.get("timeout") is True
    assert "timeout" in str(r.get("err") or "")
    assert dt < 3.0
    assert (424242, signal.SIGTERM) in killed
    assert (424242, signal.SIGKILL) in killed
    # stdin is closed so a command waiting for input can never hang the harness
    assert _FakeTimeoutPopen.calls[0][1].get("stdin") is subprocess.DEVNULL


def test_local_shell_raw_real_blocking_process_returns_promptly():
    t0 = time.monotonic()
    r = g._local_shell_raw("sleep 30", timeout=0.3, cwd="/tmp")
    dt = time.monotonic() - t0

    assert r.get("ok") is False and r.get("timeout") is True
    assert dt < 3.0
    pid = int(r.get("killed_pgid") or 0)
    assert pid > 0
    deadline = time.time() + 1.0
    alive = True
    while time.time() < deadline:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            alive = False
            break
        except PermissionError:
            alive = True
            break
        time.sleep(0.05)
    assert alive is False


def test_exec_tool_timed_timeout_kills_pgid_and_emits_hooks(monkeypatch):
    release = threading.Event()

    def _blocking_exec(name, args):
        release.wait(10)
        return {"ok": True, "out": "late"}

    hooks = []
    ui_results = []
    monkeypatch.setattr(g, "exec_tool", _blocking_exec)
    monkeypatch.setattr(g, "_run_hooks", lambda event, payload, tool=None: hooks.append((event, dict(payload))) or {})
    monkeypatch.setattr(g, "_ui_tool_result", lambda name, ok, ms, result, sid=None:
                        ui_results.append((name, ok, result)))
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    killed = []
    monkeypatch.setattr(g.os, "killpg", lambda pid, sig: killed.append((int(pid), sig)))

    sid = "test-timeout-sid"
    tok = g._CUR_SID_V.set(sid)
    try:
        g._pgid_register(999999, sid)
        t0 = time.monotonic()
        r = g._exec_tool_timed("run", {"cmd": "sleep 30"}, 0.25)
        dt = time.monotonic() - t0
    finally:
        g._CUR_SID_V.reset(tok)
        release.set()
        try:
            g._pgid_unregister(999999, sid)
        except Exception:
            pass

    assert r.get("ok") is False and r.get("timeout") is True
    assert r.get("no_retry") is True
    assert dt < 3.0
    assert any(pid == 999999 and sig == signal.SIGTERM for pid, sig in killed)
    assert any(pid == 999999 and sig == signal.SIGKILL for pid, sig in killed)
    assert any(ev == "PostToolUse" and pl.get("timeout") and pl.get("tool") == "run" for ev, pl in hooks)
    assert len([1 for ev, _ in hooks if ev == "PostToolUse"]) == 1
    assert len(ui_results) == 1
    assert ui_results[0][0] == "run" and ui_results[0][1] is False


def test_exec_tool_timed_propagates_deadline_to_local_shell(monkeypatch):
    # Real local-shell path: outer deadline ContextVar must cap the inner shell timeout.
    seen = {}

    def _capture_exec(name, args):
        seen["deadline"] = g._TOOL_DEADLINE_V.get()
        seen["call_id"] = g._TOOL_CALL_ID_V.get()
        return {"ok": True, "out": "ok"}

    monkeypatch.setattr(g, "exec_tool", _capture_exec)
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    t0 = time.monotonic()
    g._exec_tool_timed("run", {"cmd": "x"}, 0.5)
    assert seen.get("deadline") and seen["deadline"] > t0
    assert seen.get("call_id")

    tok = g._TOOL_DEADLINE_V.set(time.monotonic() + 0.25)
    try:
        t1 = time.monotonic()
        r = g._local_shell_raw("sleep 30", timeout=600, cwd="/tmp")
        dt = time.monotonic() - t1
    finally:
        g._TOOL_DEADLINE_V.reset(tok)
    assert r.get("timeout") is True
    assert dt < 3.0
