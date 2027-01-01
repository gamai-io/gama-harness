"""Batch 161 (P0-3b): GAMA_SANDBOX_EXEC=strict|all fail-closed all-caller sandbox. Offline."""
import contextvars
import io
import os
import shutil
import subprocess
import types

import pytest

import gama_harness as g
from gama_core.security import sandbox_cmd_list as scl
from gama_core.security import sandbox_status as ss
from gama_core.security.require_sandbox_enabled import _require_sandbox_enabled

KEYS = {"engine", "available", "required", "exec_mode", "bypassed", "scope", "status", "warning"}
ENVS = ("GAMA_REQUIRE_SANDBOX", "GAMA_SANDBOX_BYPASS", "GAMA_SANDBOX_EXEC",
        "GAMA_SANDBOX_NET", "GAMA_SANDBOX")
STRICT = ["strict", "all"]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for k in ENVS:
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


@pytest.fixture
def fake_bwrap(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda n, *a, **k: "/fake/bwrap" if n == "bwrap" else None)


def _h(tmp_path, owner=False, no_limit=False, superadmin=False, mem_raises=False):
    calls = dict(mem=0, masks=0)

    def mem_scope():
        calls["mem"] += 1
        if mem_raises:
            raise RuntimeError("no ctx")
        return (owner, "", "owner" if owner else "user")

    def masks():
        calls["masks"] += 1
        return ["--tmpfs", "/secret"]

    sid = contextvars.ContextVar("b161_sid", default="")
    return types.SimpleNamespace(
        _CUR_SID_V=sid, _GAMA_OUT_DIR=str(tmp_path / "out"), _GAMA_REPOS_DIR=str(tmp_path / "repos"),
        _mem_scope=mem_scope, _no_limit=lambda: no_limit, _sandbox_wrap_mask_args=masks,
        _superadmin=lambda s: superadmin, calls=calls)


def _run(h, tmp_path, cmd="echo hi"):
    return scl.sandbox_cmd_list(h, cmd, str(tmp_path))


# ---------- (1) sandbox_cmd_list ----------

@pytest.mark.parametrize("mode", STRICT)
@pytest.mark.parametrize("kw", [dict(owner=True), dict(no_limit=True), dict(superadmin=True),
                                dict(mem_raises=True), dict()])
def test_strict_sandboxes_everyone(tmp_path, fake_bwrap, monkeypatch, mode, kw):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    h = _h(tmp_path, **kw)
    got = _run(h, tmp_path)
    assert got and got[0] == "/fake/bwrap"
    assert got[-3:] == ["/bin/bash", "-lc", "echo hi"]
    assert h.calls["masks"] == 1


@pytest.mark.parametrize("mode", STRICT)
def test_strict_owner_does_not_consult_mem_scope(tmp_path, fake_bwrap, monkeypatch, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    h = _h(tmp_path, owner=True)
    assert _run(h, tmp_path)[0] == "/fake/bwrap"
    assert h.calls["mem"] == 0


@pytest.mark.parametrize("mode", [" Strict ", "ALL"])
def test_strict_case_space(tmp_path, fake_bwrap, monkeypatch, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    assert _run(_h(tmp_path, owner=True), tmp_path)[0] == "/fake/bwrap"


@pytest.mark.parametrize("mode", STRICT)
@pytest.mark.parametrize("v", ["1", "true", "on", "yes"])
def test_strict_ignores_bypass(tmp_path, fake_bwrap, monkeypatch, mode, v):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", v)
    assert _run(_h(tmp_path, owner=True, superadmin=True), tmp_path)[0] == "/fake/bwrap"


@pytest.mark.parametrize("mode", ["0", "false", "off", "no", "never"])
@pytest.mark.parametrize("kw", [dict(), dict(owner=True)])
def test_off_modes_none(tmp_path, fake_bwrap, monkeypatch, mode, kw):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    assert _run(_h(tmp_path, **kw), tmp_path) is None


@pytest.mark.parametrize("mode", STRICT)
def test_strict_missing_bwrap_none(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    assert _run(_h(tmp_path), tmp_path) is None


@pytest.mark.parametrize("mode", STRICT)
def test_strict_network_isolation(tmp_path, fake_bwrap, monkeypatch, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    assert "--unshare-net" in _run(_h(tmp_path, owner=True), tmp_path)
    monkeypatch.setenv("GAMA_SANDBOX_NET", "1")
    assert "--unshare-net" not in _run(_h(tmp_path, owner=True), tmp_path)


def test_auto_unchanged(tmp_path, fake_bwrap):
    assert _run(_h(tmp_path, owner=True), tmp_path) is None
    assert _run(_h(tmp_path, no_limit=True), tmp_path) is None
    assert _run(_h(tmp_path, superadmin=True), tmp_path) is None
    assert _run(_h(tmp_path, mem_raises=True), tmp_path) is None
    assert _run(_h(tmp_path), tmp_path)[0] == "/fake/bwrap"


def test_workspace_unchanged(tmp_path, fake_bwrap, monkeypatch):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", "workspace")
    assert _run(_h(tmp_path, no_limit=True), tmp_path) is None
    assert _run(_h(tmp_path, superadmin=True), tmp_path) is None
    assert _run(_h(tmp_path, owner=True), tmp_path)[0] == "/fake/bwrap"


# ---------- (2) require_sandbox_enabled + local_shell ----------

def _req():
    return _require_sandbox_enabled(types.SimpleNamespace(os=os))


@pytest.mark.parametrize("v", ["strict", "all", " STRICT ", "All"])
def test_require_true_for_strict(monkeypatch, v):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", v)
    assert _req() is True


def test_require_true_with_env(monkeypatch):
    monkeypatch.setenv("GAMA_REQUIRE_SANDBOX", "1")
    assert _req() is True


@pytest.mark.parametrize("v", ["auto", "workspace", "off", "0", ""])
def test_require_false_otherwise(monkeypatch, v):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", v)
    assert _req() is False


def test_require_false_unset():
    assert _req() is False


@pytest.fixture
def fake_proc(monkeypatch):
    calls = []

    class Pipe(io.StringIO):
        def close(self):
            pass

    class P:
        def __init__(self, *a, **k):
            calls.append((a, k))
            self.pid, self.returncode = 999999, 0
            self.stdout, self.stderr = Pipe(""), Pipe("")

        def wait(self, timeout=None):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(g, "_fastio_shell_cached", lambda *a, **k: None)
    monkeypatch.setattr(g, "_fastio_shell_store", lambda *a, **k: None)
    monkeypatch.setattr(subprocess, "Popen", P)
    return calls


@pytest.mark.parametrize("mode", STRICT)
def test_strict_missing_bwrap_blocks(monkeypatch, fake_proc, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: None)
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert fake_proc == []


@pytest.mark.parametrize("mode", STRICT)
def test_strict_fake_bwrap_runs_sandboxed(monkeypatch, fake_proc, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    argv = ["/fake/bwrap", "--", "/bin/bash", "-lc", "echo hi"]
    monkeypatch.setattr(g, "_sandbox_cmd_list", lambda cmd, cwd: list(argv))
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is True and r.get("sandboxed") is True
    args, kwargs = fake_proc[0]
    assert args[0] == argv and kwargs.get("shell") is False


def _owner_everything(monkeypatch):
    monkeypatch.setattr(g, "_no_limit", lambda: True)
    monkeypatch.setattr(g, "_superadmin", lambda *a, **k: True)
    monkeypatch.setattr(g, "_mem_scope", lambda: (True, "", "owner"))


@pytest.mark.parametrize("mode", STRICT)
def test_strict_bypass_still_blocked_without_bwrap(monkeypatch, fake_proc, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", "1")
    monkeypatch.setattr(shutil, "which", lambda *a, **k: None)
    _owner_everything(monkeypatch)
    assert g._sandbox_cmd_list("echo hi", "/tmp") is None
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is False and r.get("blocked") == "sandbox_required"
    assert fake_proc == []


@pytest.mark.parametrize("mode", STRICT)
def test_strict_bypass_with_bwrap_runs_sandboxed(monkeypatch, fake_proc, mode):
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", "1")
    monkeypatch.setattr(shutil, "which", lambda n, *a, **k: "/fake/bwrap" if n == "bwrap" else None)
    _owner_everything(monkeypatch)
    r = g._local_shell_raw("echo hi", timeout=5, cwd="/tmp")
    assert r.get("ok") is True and r.get("sandboxed") is True
    assert fake_proc[0][0][0][0] == "/fake/bwrap"


# ---------- (3) sandbox_status ----------

def _which(mp, present):
    mp.setattr(ss.shutil, "which", lambda n, *a, **k: ("/usr/bin/" + n) if n in present else None)


@pytest.mark.parametrize("mode", STRICT)
def test_status_strict_active(monkeypatch, mode):
    _which(monkeypatch, {"bwrap"})
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    r = ss.sandbox_status()
    assert set(r) == KEYS
    assert r["required"] is True and r["scope"] == "all" and r["status"] == "active"
    assert r["engine"] == "bwrap" and r["available"] is True and r["bypassed"] is False
    assert r["exec_mode"] == mode and r["warning"] == ""


@pytest.mark.parametrize("mode", STRICT)
def test_status_strict_no_engine(monkeypatch, mode):
    _which(monkeypatch, set())
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    r = ss.sandbox_status()
    assert r["required"] is True and r["scope"] == "all"
    assert r["status"] == "unavailable" and r["available"] is False and r["warning"]


@pytest.mark.parametrize("mode", STRICT)
def test_status_strict_bypass_ignored(monkeypatch, mode):
    _which(monkeypatch, {"bwrap"})
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", "1")
    r = ss.sandbox_status()
    assert r["bypassed"] is False and r["status"] == "active" and r["required"] is True


@pytest.mark.parametrize("mode", ["auto", "workspace"])
def test_status_non_strict_bypass(monkeypatch, mode):
    _which(monkeypatch, {"bwrap"})
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", mode)
    monkeypatch.setenv("GAMA_SANDBOX_BYPASS", "1")
    r = ss.sandbox_status()
    assert r["bypassed"] is True and r["status"] == "bypassed" and r["required"] is False


@pytest.mark.parametrize("v", ["0", "off", "never"])
def test_status_off_bypassed(monkeypatch, v):
    _which(monkeypatch, {"bwrap"})
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", v)
    r = ss.sandbox_status()
    assert r["bypassed"] is True and r["status"] == "bypassed" and r["required"] is False


def test_status_auto_scope(monkeypatch):
    _which(monkeypatch, {"bwrap"})
    r = ss.sandbox_status()
    assert set(r) == KEYS
    assert r["scope"] == "non-owner" and r["required"] is False and r["status"] == "active"


def test_status_strict_srt_only_unavailable(monkeypatch):
    _which(monkeypatch, {"srt"})
    monkeypatch.setenv("GAMA_SANDBOX_EXEC", "strict")
    r = ss.sandbox_status()
    assert r["required"] is True and r["scope"] == "all"
    assert r["engine"] is None and r["available"] is False
    assert r["status"] == "unavailable" and r["warning"]


def test_status_non_strict_srt_only_active(monkeypatch):
    _which(monkeypatch, {"srt"})
    r = ss.sandbox_status()
    assert r["engine"] == "srt" and r["available"] is True and r["status"] == "active"
