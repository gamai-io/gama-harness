"""GAMA_REQUIRE_SANDBOX=1 fail-closed shell execution tests (offline, no real shell)."""
import io
import os
import shutil

import pytest

import gama_harness as g


class _FakePipe(io.StringIO):
    def close(self):  # harness closes pipes in reader threads
        pass


class _FakePopen:
    calls = []

    def __init__(self, *args, **kwargs):
        _FakePopen.calls.append((args, kwargs))
        self.pid = 999999
        self.returncode = 0
        self.stdout = _FakePipe("")
        self.stderr = _FakePipe("")

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass


@pytest.fixture
def fake_proc(monkeypatch):
    _FakePopen.calls = []
    monkeypatch.setattr(g, "_fastio_shell_cached", lambda *a, **k: None)
    monkeypatch.setattr(g, "_fastio_shell_store", lambda *a, **k: None)
    import subprocess as sp
    monkeypatch.setattr(sp, "Popen", _FakePopen)
    return _FakePopen


def _clean_env(monkeypatch):
    for k in ("GAMA_REQUIRE_SANDBOX", "GAMA_SANDBOX_BYPASS", "GAMA_SANDBOX_EXEC",
              "GAMA_SANDBOX_NET", "GAMA_SANDBOX"):
        monkeypatch.delenv(k, raising=False)


def test_default_env_unset_behaves_as_before(monkeypatch, fake_proc):
    _clean_env(monkeypatch)
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is True
    assert r.get("sandboxed") is False
    assert not r.get("blocked")
    assert len(fake_proc.calls) == 1
    _args, kwargs = fake_proc.calls[0]
    assert kwargs.get("shell") is True


def test_require_sandbox_no_wrapper_blocks_without_spawning(monkeypatch, fake_proc):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False
    assert r.get("blocked") == "sandbox_required"
    assert "GAMA_REQUIRE_SANDBOX" in str(r.get("err") or "")
    assert fake_proc.calls == []


def test_require_sandbox_bg_blocks_without_spawning(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    spawned = []
    monkeypatch.setattr(g, "_nt_spawn", lambda **kw: spawned.append(kw) or {"ok": True})
    r = g._local_shell_raw("echo bg", timeout=5, cwd="/tmp", bg=True)
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert spawned == []


def test_local_shell_wrapper_blocks_when_require_sandbox(monkeypatch, fake_proc):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    monkeypatch.setattr(g, "_ct_shell_begin", lambda *a, **k: None)
    monkeypatch.setattr(g, "_ct_shell_finish", lambda *a, **k: None)
    r = g._local_shell("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert fake_proc.calls == []


def test_require_sandbox_with_fake_bwrap_runs_sandboxed(monkeypatch, fake_proc):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    fake_argv = ["/usr/bin/bwrap", "--", "/bin/bash", "-lc", "echo hi"]
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: list(fake_argv))
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is True
    assert r.get("sandboxed") is True
    assert len(fake_proc.calls) == 1
    args, kwargs = fake_proc.calls[0]
    assert args[0] == fake_argv
    assert kwargs.get("shell") is False


@pytest.mark.parametrize("env", [
    {"GAMA_SANDBOX_EXEC": "0"},
    {"GAMA_SANDBOX_EXEC": "off"},
    {"GAMA_SANDBOX_EXEC": "workspace", "GAMA_SANDBOX_BYPASS": "1"},
    {"GAMA_SANDBOX_EXEC": "auto", "GAMA_SANDBOX_BYPASS": "true"},
])
def test_require_sandbox_blocks_bypass_or_disabled(monkeypatch, fake_proc, env):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    # real _sandbox_cmd_list, but neutralize owner/superadmin and pretend bwrap exists
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    monkeypatch.setattr(g, "_superadmin", lambda *a, **k: False)
    monkeypatch.setattr(g, "_mem_scope", lambda: (False, "", "user"))
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    assert g._sandbox_cmd_list("echo hi", "/tmp") is None
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert fake_proc.calls == []


def test_require_sandbox_blocks_superadmin_no_limit(monkeypatch, fake_proc):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", "workspace")
    monkeypatch.setattr(g, "_superadmin", lambda *a, **k: True)
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    assert g._sandbox_cmd_list("echo hi", "/tmp") is None
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert fake_proc.calls == []


def test_sandbox_shell_fail_closed_without_bwrap_or_srt(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    monkeypatch.setattr(g.shutil, "which", lambda name: None)
    called = []
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: called.append((a, k)))
    r = g._sandbox_shell({"cmd": "echo hi", "cwd": "/tmp"})
    assert r.get("ok") is False
    assert r.get("blocked") == "sandbox_required"
    assert "bwrap" in str(r.get("err") or "") and "srt" in str(r.get("err") or "")
    assert called == []


def test_sandbox_shell_uses_bwrap_when_available(monkeypatch):
    _clean_env(monkeypatch)
    monkeypatch.setattr(g.shutil, "which",
                        lambda name: "/usr/bin/bwrap" if name == "bwrap" else None)
    seen = {}

    class _R:
        returncode = 0
        stdout = "hi\n"
        stderr = ""

    def _fake_run(argv, **kwargs):
        seen["argv"] = argv
        return _R()

    monkeypatch.setattr(g.subprocess, "run", _fake_run)
    r = g._sandbox_shell({"cmd": "echo hi", "cwd": "/tmp"})
    assert r.get("ok") is True and r.get("engine") == "bwrap"
    assert seen["argv"][0] == "/usr/bin/bwrap"
    assert seen["argv"][-3:] == ["/bin/bash", "-lc", "echo hi"]
