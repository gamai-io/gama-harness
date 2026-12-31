"""Offline characterization tests for gama_nt_run.nt_run and harness wrapper g._nt_run."""
import os
import subprocess as _sp
import types

import pytest

import gama_nt_run as m
import gama_harness as g


class _Proc:
    def __init__(self, rc=0, out="", err=""):
        self.returncode, self.stdout, self.stderr = rc, out, err


def _ns(tmp_path, run=None, spawn=None, stash=None, environ=None, now=None):
    calls = {"run": [], "spawn": [], "stash": []}
    ticks = iter(now or [])

    def _run(argv, **kw):
        calls["run"].append((argv, kw))
        if isinstance(run, BaseException):
            raise run
        return run if run is not None else _Proc()

    def _spawn(**kw):
        calls["spawn"].append(kw)
        return spawn if spawn is not None else {"ok": True, "pid": 1}

    def _stash_note(cmd, cwd):
        calls["stash"].append((cmd, cwd))
        if isinstance(stash, BaseException):
            raise stash

    def _time():
        try:
            return next(ticks)
        except StopIteration:
            return 1000.0

    env = {"PATH": "/bin", "HOME": "/home/x", "SECRET": "s", "LANG": "C"} if environ is None else environ
    ns = types.SimpleNamespace(
        _nt_out_dir=lambda: str(tmp_path),
        _nt_spawn=_spawn,
        _stash_note=_stash_note,
        os=types.SimpleNamespace(
            environ=env, path=os.path, getpid=lambda: 42,
            expanduser=lambda p: "/expanded" if p == "~" else p),
        subprocess=types.SimpleNamespace(
            run=_run, TimeoutExpired=_sp.TimeoutExpired),
        time=types.SimpleNamespace(time=_time),
    )
    return ns, calls


def test_success_result_shape_and_cmd(tmp_path):
    ns, c = _ns(tmp_path, run=_Proc(0, "hello", ""), now=[9.0, 10.0, 10.5])
    r = m.nt_run(ns, ["echo", 1, "a"], "/w", 30)
    assert r == {"ok": True, "cmd": "echo 1 a", "rc": 0, "ms": 500, "out": "hello"}
    argv, kw = c["run"][0]
    assert argv == ["echo", "1", "a"] or argv == ["echo", 1, "a"]
    assert kw["cwd"] == "/w" and kw["timeout"] == 30
    assert kw["capture_output"] is True and kw["text"] is True
    assert "shell" not in kw


def test_nonzero_rc_and_stderr_appended_tail_truncated(tmp_path):
    ns, _ = _ns(tmp_path, run=_Proc(2, "o" * 5000, "boom"))
    r = m.nt_run(ns, ["x"], "/w", 10)
    assert r["ok"] is False and r["rc"] == 2
    assert r["out"].endswith("\nboom") and len(r["out"]) == 4000


def test_none_output(tmp_path):
    ns, _ = _ns(tmp_path, run=_Proc(0, None, None))
    assert m.nt_run(ns, ["x"], "/w", 10)["out"] == ""


@pytest.mark.parametrize("timeout,expected", [(1, 5), (None, 120), (0, 120), (300, 300), ("45", 45)])
def test_timeout_clamped(tmp_path, timeout, expected):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, ["x"], "/w", timeout)
    assert c["run"][0][1]["timeout"] == expected


def test_stash_called_with_joined_argv(tmp_path):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, ["git", "status"], "/repo", 10)
    assert c["stash"] == [("git status", "/repo")]


def test_stash_error_swallowed(tmp_path):
    ns, c = _ns(tmp_path, stash=RuntimeError("x"))
    assert m.nt_run(ns, ["x"], "/w", 10)["ok"] is True
    assert len(c["run"]) == 1


def test_bg_spawns_and_skips_run(tmp_path):
    ns, c = _ns(tmp_path, spawn={"ok": True, "id": "bg1"})
    r = m.nt_run(ns, ["sleep", "9"], "/w", 10, env_extra={"A": "1"}, bg=True)
    assert r == {"ok": True, "id": "bg1"}
    assert c["spawn"] == [{"argv": ["sleep", "9"], "cwd": "/w", "env_extra": {"A": "1"}}]
    assert c["run"] == []
    assert c["stash"] == [("sleep 9", "/w")]


def test_bg_none_argv(tmp_path):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, None, "/w", 10, bg=True)
    assert c["spawn"][0]["argv"] == [] and c["spawn"][0]["env_extra"] is None
    assert c["stash"] == [("", "/w")]


def test_env_inherits_and_sets_defaults(tmp_path):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, ["x"], "/w", 10)
    env = c["run"][0][1]["env"]
    assert env["SECRET"] == "s" and env["PATH"] == "/bin"
    assert env["GIT_TERMINAL_PROMPT"] == "0" and env["GIT_PAGER"] == "cat"
    assert env["PYTHONDONTWRITEBYTECODE"] == "1"
    assert env["XDG_CACHE_HOME"] == "/home/x/.cache"
    assert env["GOCACHE"] == "/home/x/.cache/go-build"
    assert env["GOPATH"] == "/home/x/go"
    assert env["CARGO_HOME"] == "/home/x/.cargo"
    assert env["NPM_CONFIG_CACHE"] == "/home/x/.npm"
    assert env["PYTHONPYCACHEPREFIX"].startswith(os.path.join(str(tmp_path), "pycache-42-"))


def test_env_does_not_mutate_os_environ(tmp_path):
    ns, _ = _ns(tmp_path)
    m.nt_run(ns, ["x"], "/w", 10, env_extra={"Z": "1"})
    assert "Z" not in ns.os.environ and "GIT_PAGER" not in ns.os.environ


def test_env_clean_whitelists(tmp_path):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, ["x"], "/w", 10, env_clean=True)
    env = c["run"][0][1]["env"]
    assert "SECRET" not in env
    assert env["PATH"] == "/bin" and env["LANG"] == "C" and env["HOME"] == "/home/x"
    assert env["GIT_PAGER"] == "cat"


def test_env_clean_without_home_uses_expanduser(tmp_path):
    ns, c = _ns(tmp_path, environ={"PATH": "/bin"})
    ns.os.path = types.SimpleNamespace(join=os.path.join, expanduser=lambda p: "/expanded")
    m.nt_run(ns, ["x"], "/w", 10, env_clean=True)
    env = c["run"][0][1]["env"]
    assert env["HOME"] == "/expanded"
    assert env["GOPATH"] == "/expanded/go"


def test_home_tilde_unresolvable_stays_tilde(tmp_path):
    ns, c = _ns(tmp_path, environ={"HOME": "~"})
    ns.os.path = types.SimpleNamespace(join=os.path.join, expanduser=lambda p: p)
    m.nt_run(ns, ["x"], "/w", 10)
    assert c["run"][0][1]["env"]["HOME"] == "~"


def test_env_setdefault_preserves_existing(tmp_path):
    ns, c = _ns(tmp_path, environ={"HOME": "/h", "GOPATH": "/custom"})
    m.nt_run(ns, ["x"], "/w", 10)
    assert c["run"][0][1]["env"]["GOPATH"] == "/custom"


def test_env_extra_overrides(tmp_path):
    ns, c = _ns(tmp_path)
    m.nt_run(ns, ["x"], "/w", 10, env_extra={"GIT_PAGER": "less", "NEW": "v"})
    env = c["run"][0][1]["env"]
    assert env["GIT_PAGER"] == "less" and env["NEW"] == "v"


def test_timeout_expired_result(tmp_path):
    ns, _ = _ns(tmp_path, run=_sp.TimeoutExpired(["sleep"], 3), now=[0.75, 1.0, 1.25])
    r = m.nt_run(ns, ["sleep", "99"], "/w", 3)
    assert r == {"ok": False, "cmd": "sleep 99", "rc": None, "timeout": True,
                 "ms": 250, "out": "", "err": "timeout 3s"}


def test_file_not_found_result(tmp_path):
    ns, _ = _ns(tmp_path, run=FileNotFoundError("nope"))
    r = m.nt_run(ns, ["nosuch", "a"], "/w", 10)
    assert r == {"ok": False, "cmd": "nosuch a", "rc": 127, "ms": 0, "out": "",
                 "err": "command not installed: nosuch"}


def test_generic_exception_result_truncated(tmp_path):
    ns, _ = _ns(tmp_path, run=OSError("e" * 500))
    r = m.nt_run(ns, ["x"], "/w", 10)
    assert r["ok"] is False and r["rc"] is None and r["ms"] == 0 and r["out"] == ""
    assert r["err"] == "e" * 200


def test_empty_argv_non_bg_raises_nothing_and_runs(tmp_path):
    ns, c = _ns(tmp_path, run=FileNotFoundError("x"))
    r = m.nt_run(ns, [], "/w", 10)
    assert r["rc"] == 127 and r["err"] == "command not installed: " and r["cmd"] == ""


def test_none_argv_non_bg_is_typeerror_caught(tmp_path):
    ns, _ = _ns(tmp_path)
    with pytest.raises(TypeError):
        m.nt_run(ns, None, "/w", 10)


# ---- harness wrapper ----

def test_wrapper_defaults_forwarded(monkeypatch):
    seen = {}

    def _core(h, argv, cwd, timeout, env_extra=None, bg=False, env_clean=False):
        seen.update(h=h, argv=argv, cwd=cwd, timeout=timeout,
                    env_extra=env_extra, bg=bg, env_clean=env_clean)
        return {"ok": True}

    monkeypatch.setattr(g, "_nt_run_core", _core)
    assert g._nt_run(["a"], "/c", 7) == {"ok": True}
    assert seen["h"] is g
    assert (seen["argv"], seen["cwd"], seen["timeout"]) == (["a"], "/c", 7)
    assert seen["env_extra"] is None and seen["bg"] is False and seen["env_clean"] is False


def test_wrapper_keywords_forwarded(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_nt_run_core", lambda h, *a, **k: seen.update(a=a, k=k) or "r")
    assert g._nt_run(["a"], "/c", 7, env_extra={"A": "1"}, bg=True, env_clean=True) == "r"
    assert seen["a"] == (["a"], "/c", 7)
    assert seen["k"] == {"env_extra": {"A": "1"}, "bg": True, "env_clean": True}


def test_wrapper_uses_module_function():
    assert g._nt_run_core is m.nt_run


def test_wrapper_live_bg_uses_harness_spawn_and_logs(monkeypatch):
    got = {}
    monkeypatch.setattr(g, "_stash_note", lambda c, w: got.setdefault("stash", (c, w)))
    monkeypatch.setattr(g, "_nt_spawn", lambda **kw: got.setdefault("spawn", kw) or {"ok": True})
    g._nt_run(["sleep", "1"], "/w", 5, bg=True)
    assert got["stash"] == ("sleep 1", "/w")
    assert got["spawn"] == {"argv": ["sleep", "1"], "cwd": "/w", "env_extra": None}
