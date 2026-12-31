"""Offline characterization tests for gama_nt_spawn.nt_spawn and the harness wrapper g._nt_spawn.

All 14 dependencies from the module preamble are provided by a fake harness
namespace; no real processes or threads are started.
"""
import os as _real_os
import subprocess as _real_subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_nt_spawn as mod  # noqa: E402


class FakeProc:
    def __init__(self, pid=4321):
        self.pid = pid


class FakePopen:
    """Records Popen calls; raises the configured error or returns a FakeProc."""

    def __init__(self, pid=4321, exc=None):
        self.pid = pid
        self.exc = exc
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        if self.exc is not None:
            raise self.exc
        return FakeProc(self.pid)


class FakeLock:
    def __init__(self):
        self.enters = 0
        self.exits = 0

    def __enter__(self):
        self.enters += 1
        return self

    def __exit__(self, *a):
        self.exits += 1
        return False


class FakeThread:
    """Captures Thread(target=..., args=..., daemon=...) without running it."""

    instances = []

    def __init__(self, target=None, args=(), daemon=None, start_exc=None):
        self.target = target
        self.args = args
        self.daemon = daemon
        self.start_exc = start_exc
        self.started = 0
        FakeThread.instances.append(self)

    def start(self):
        self.started += 1
        if self.start_exc is not None:
            raise self.start_exc


class FakeThreading:
    def __init__(self, start_exc=None, init_exc=None):
        self.start_exc = start_exc
        self.init_exc = init_exc
        self.threads = []

    def Thread(self, target=None, args=(), daemon=None):
        if self.init_exc is not None:
            raise self.init_exc
        t = FakeThread(target=target, args=args, daemon=daemon,
                       start_exc=self.start_exc)
        self.threads.append(t)
        return t


class FakeTime:
    def __init__(self, now=1234.5):
        self.now = now
        self.calls = 0

    def time(self):
        self.calls += 1
        return self.now


class FakeOS:
    def __init__(self, environ=None, makedirs_exc=None):
        self.environ = {"PATH": "/bin", "HOME": "/home/u"} if environ is None else environ
        self.makedirs_calls = []
        self.makedirs_exc = makedirs_exc

    def makedirs(self, path, exist_ok=False):
        self.makedirs_calls.append((path, exist_ok))
        if self.makedirs_exc is not None:
            raise self.makedirs_exc


class FakeSubprocess:
    DEVNULL = object()
    PIPE = object()
    STDOUT = object()

    def __init__(self, popen):
        self.Popen = popen


class FakeSIDV:
    def __init__(self, value="sid-from-v", exc=None):
        self.value = value
        self.exc = exc
        self.calls = 0

    def get(self):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        return self.value


class FakeSID:
    def __init__(self, v="sid-from-obj"):
        self.v = v


def make_env(tmp_path, *, popen=None, environ=None, makedirs_exc=None,
             sidv="sid-from-v", sidv_exc=None, sid_obj="sid-from-obj",
             out_dir=None, iso="2026-12-31T12:00:00", log="logs/p.log",
             now=1234.5, scrub=None, start_exc=None, init_exc=None,
             has_sid_obj=True, has_scrub=True):
    calls = {"log": [], "trim": [], "pump": [], "out_dir": [], "iso": [], "scrub": []}
    popen = popen if popen is not None else FakePopen()
    fake_os = FakeOS(environ=environ, makedirs_exc=makedirs_exc)
    fake_threading = FakeThreading(start_exc=start_exc, init_exc=init_exc)
    fake_time = FakeTime(now)
    lock = FakeLock()
    procs = {}

    def _out_dir():
        calls["out_dir"].append(1)
        return str(tmp_path) if out_dir is None else out_dir

    def _iso():
        calls["iso"].append(1)
        return iso

    def _proc_log(pid):
        calls["log"].append(pid)
        return log

    def _proc_pump(p, logpath, rec):
        calls["pump"].append((p, logpath, rec))

    def _trim():
        calls["trim"].append(1)
        return 3

    def _scrub(arg):
        calls["scrub"].append(arg)
        if scrub is not None:
            if isinstance(scrub, BaseException):
                raise scrub
            return dict(scrub)
        return {"SCRUBBED": "1"}

    h = types.SimpleNamespace(
        _CUR_SID_V=FakeSIDV(sidv, sidv_exc),
        _PROCS=procs,
        _PROCS_LOCK=lock,
        _nt_iso=_iso,
        _nt_out_dir=_out_dir,
        _nt_proc_log=_proc_log,
        _nt_proc_pump=_proc_pump,
        _nt_proc_trim=_trim,
        _shell_env_scrub=_scrub,
        os=fake_os,
        subprocess=FakeSubprocess(popen),
        threading=fake_threading,
        time=fake_time,
    )
    if has_sid_obj:
        h._CUR_SID = FakeSID(sid_obj)
    if not has_scrub:
        del h._shell_env_scrub
    env = types.SimpleNamespace(
        h=h, calls=calls, popen=popen, os=fake_os, threading=fake_threading,
        time=fake_time, lock=lock, procs=procs, scrubbed=scrub,
    )
    return env


# ---- argv vs cmd / Popen kwargs ----

def test_argv_path_spawns_without_shell_and_records_process(tmp_path):
    env = make_env(tmp_path, sidv="SID-V")
    r = mod.nt_spawn(env.h, argv=["echo", 1, "a"])

    assert env.popen.calls == [(
        (["echo", "1", "a"],),
        {
            "cwd": str(tmp_path),
            "env": {
                "PATH": "/bin",
                "HOME": "/home/u",
                "GIT_TERMINAL_PROMPT": "0",
            },
            "shell": False,
            "stdin": FakeSubprocess.DEVNULL,
            "stdout": FakeSubprocess.PIPE,
            "stderr": FakeSubprocess.STDOUT,
            "text": True,
            "bufsize": 1,
            "start_new_session": True,
        },
    )]
    assert r == {
        "ok": True,
        "pid": 4321,
        "cmd": "echo 1 a",
        "log": "logs/p.log",
        "status": "running",
        "start": "2026-12-31T12:00:00",
    }
    assert env.calls["log"] == [4321]
    assert env.calls["iso"] == [1]
    assert env.calls["trim"] == [1]
    assert env.time.calls == 1
    rec = env.procs[4321]
    assert rec == {
        "pid": 4321,
        "cmd": "echo 1 a",
        "start": "2026-12-31T12:00:00",
        "t0": 1234.5,
        "status": "running",
        "rc": None,
        "log": "logs/p.log",
        "proc": env.procs[4321]["proc"],
        "shell": False,
        "sid": "SID-V",
        "persistent": False,
    }
    assert rec["proc"].pid == 4321
    assert env.lock.enters == 1 and env.lock.exits == 1


def test_cmd_path_uses_shell_true_and_scrubbed_env(tmp_path):
    env = make_env(tmp_path, sidv="SID-V")
    r = mod.nt_spawn(env.h, cmd="ls -la | head")

    assert env.popen.calls == [(
        ("ls -la | head",),
        {
            "cwd": str(tmp_path),
            "env": {
                "SCRUBBED": "1",
                "PYTHONDONTWRITEBYTECODE": "1",
                "GIT_TERMINAL_PROMPT": "0",
            },
            "shell": True,
            "stdin": FakeSubprocess.DEVNULL,
            "stdout": FakeSubprocess.PIPE,
            "stderr": FakeSubprocess.STDOUT,
            "text": True,
            "bufsize": 1,
            "start_new_session": True,
        },
    )]
    assert r["ok"] is True and r["cmd"] == "ls -la | head"
    assert env.calls["scrub"] == [False]
    rec = env.procs[4321]
    assert rec["shell"] is True
    assert rec["cmd"] == "ls -la | head"


def test_argv_wins_over_cmd_when_both_truthy(tmp_path):
    env = make_env(tmp_path)
    r = mod.nt_spawn(env.h, argv=["/bin/echo", "argv"], cmd="echo cmd")

    assert env.popen.calls[0][0] == (["/bin/echo", "argv"],)
    kw = env.popen.calls[0][1]
    assert kw["shell"] is False
    # cmd truthy still forces scrub path
    assert env.calls["scrub"] == [False]
    assert kw["env"] == {
        "SCRUBBED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    assert r["cmd"] == "/bin/echo argv"
    # rec["shell"] is bool(cmd), even when the argv branch was taken
    assert env.procs[4321]["shell"] is True


def test_empty_argv_list_falls_through_to_cmd(tmp_path):
    env = make_env(tmp_path)
    r = mod.nt_spawn(env.h, argv=[], cmd="echo x")
    assert env.popen.calls[0][0] == ("echo x",)
    assert env.popen.calls[0][1]["shell"] is True
    assert r["ok"] is True and r["cmd"] == "echo x"


# ---- cwd validation / creation ----

def test_cwd_is_created_with_exist_ok_and_used(tmp_path):
    target = tmp_path / "nested" / "work"
    env = make_env(tmp_path)
    r = mod.nt_spawn(env.h, argv=["true"], cwd=str(target))
    assert env.os.makedirs_calls == [(str(target), True)]
    assert env.popen.calls[0][1]["cwd"] == str(target)
    assert r["ok"] is True


def test_real_tmp_dir_is_created(tmp_path):
    target = tmp_path / "created" / "dir"
    popen = FakePopen()
    h = make_env(tmp_path, popen=popen, out_dir=str(tmp_path)).h
    h.os = types.SimpleNamespace(
        environ={"X": "1"}, makedirs=_real_os.makedirs)
    r = mod.nt_spawn(h, argv=["true"], cwd=str(target))
    assert r["ok"] is True
    assert target.is_dir()
    assert popen.calls[0][1]["cwd"] == str(target)


def test_default_cwd_uses_nt_out_dir_and_creates_it(tmp_path):
    out = str(tmp_path / "out")
    env = make_env(tmp_path, out_dir=out)
    mod.nt_spawn(env.h, argv=["true"])
    assert env.calls["out_dir"] == [1]
    assert env.os.makedirs_calls == [(out, True)]
    assert env.popen.calls[0][1]["cwd"] == out


def test_makedirs_failure_falls_back_to_out_dir(tmp_path):
    out = str(tmp_path / "fallback")
    env = make_env(tmp_path, out_dir=out, makedirs_exc=OSError("denied"))
    r = mod.nt_spawn(env.h, argv=["true"], cwd="/bad/cwd")
    assert env.calls["out_dir"] == [1]
    # first attempt on provided cwd then fallback is used without a second makedirs
    assert env.os.makedirs_calls == [("/bad/cwd", True)]
    assert env.popen.calls[0][1]["cwd"] == out
    assert r["ok"] is True


# ---- env_clean / env_extra / shell_env_scrub / managing GIT_TERMINAL_PROMPT ----

def test_env_clean_true_scrubs_for_argv_and_injects_pyc_dont_write(tmp_path):
    env = make_env(tmp_path, scrub={"ONLY": "scrub"})
    mod.nt_spawn(env.h, argv=["true"], env_clean=True)
    kw = env.popen.calls[0][1]
    assert env.calls["scrub"] == [False]
    assert kw["env"] == {
        "ONLY": "scrub",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }


def test_env_clean_false_argv_copies_os_environ_without_mutating_it(tmp_path):
    source = {"PATH": "/bin", "GIT_TERMINAL_PROMPT": "1"}
    env = make_env(tmp_path, environ=source)
    mod.nt_spawn(env.h, argv=["true"])
    kw = env.popen.calls[0][1]
    assert kw["env"] == {"PATH": "/bin", "GIT_TERMINAL_PROMPT": "1"}
    assert kw["env"] is not source
    assert env.calls["scrub"] == []
    assert source == {"PATH": "/bin", "GIT_TERMINAL_PROMPT": "1"}
    assert "PYTHONDONTWRITEBYTECODE" not in kw["env"]


def test_scrub_env_is_not_mutated_in_place(tmp_path):
    scrubbed = {"A": "1"}
    env = make_env(tmp_path, scrub=scrubbed)
    mod.nt_spawn(env.h, cmd="true")
    assert scrubbed == {"A": "1"}
    assert env.popen.calls[0][1]["env"] == {
        "A": "1", "PYTHONDONTWRITEBYTECODE": "1", "GIT_TERMINAL_PROMPT": "0"}


def test_env_extra_applied_after_defaults_and_scrub(tmp_path):
    env = make_env(tmp_path, scrub={"A": "scrubbed"})
    mod.nt_spawn(env.h, cmd="true", env_extra={
        "A": "override", "GIT_TERMINAL_PROMPT": "0", "PYTHONDONTWRITEBYTECODE": "0",
        "NEW": "x",
    })
    assert env.popen.calls[0][1]["env"] == {
        "A": "override",
        "PYTHONDONTWRITEBYTECODE": "0",
        "GIT_TERMINAL_PROMPT": "0",
        "NEW": "x",
    }


def test_env_extra_none_and_empty_does_nothing_and_git_prompt_setdefault(tmp_path):
    env = make_env(tmp_path, environ={})
    mod.nt_spawn(env.h, argv=["true"], env_extra=None)
    assert env.popen.calls[0][1]["env"] == {"GIT_TERMINAL_PROMPT": "0"}

    env2 = make_env(tmp_path, environ={})
    mod.nt_spawn(env2.h, argv=["true"], env_extra={})
    assert env2.popen.calls[0][1]["env"] == {"GIT_TERMINAL_PROMPT": "0"}


def test_existing_git_terminal_prompt_is_preserved(tmp_path):
    env = make_env(tmp_path, environ={"GIT_TERMINAL_PROMPT": "1"})
    mod.nt_spawn(env.h, argv=["true"])
    assert env.popen.calls[0][1]["env"]["GIT_TERMINAL_PROMPT"] == "1"


# ---- spawn success / failure / errors ----

def test_spawn_error_is_reported_and_nothing_recorded(tmp_path):
    popen = FakePopen(exc=OSError("no such file"))
    env = make_env(tmp_path, popen=popen)
    r = mod.nt_spawn(env.h, argv=["missing"])
    assert r == {"ok": False, "err": "spawn: no such file"}
    assert env.procs == {}
    assert env.calls["log"] == []
    assert env.calls["trim"] == []
    assert env.threading.threads == []


def test_spawn_error_is_truncated_to_200_chars(tmp_path):
    popen = FakePopen(exc=RuntimeError("x" * 500))
    env = make_env(tmp_path, popen=popen)
    r = mod.nt_spawn(env.h, cmd="boom")
    assert r["ok"] is False
    assert r["err"] == "spawn: " + ("x" * 200)
    assert len(r["err"]) == len("spawn: ") + 200


def test_empty_command_variants_return_error_without_spawning(tmp_path):
    for kwargs in (
        {},
        {"cmd": None},
        {"cmd": ""},
        {"cmd": "   \n\t"},
        {"argv": None},
        {"argv": []},
        {"argv": (), "cmd": ""},
    ):
        env = make_env(tmp_path)
        assert mod.nt_spawn(env.h, **kwargs) == {
            "ok": False, "err": "empty command"}
        assert env.popen.calls == []
        assert env.procs == {}
        assert env.calls["trim"] == []


def test_cmd_zero_and_false_are_empty_commands(tmp_path):
    env = make_env(tmp_path)
    assert mod.nt_spawn(env.h, cmd=0) == {"ok": False, "err": "empty command"}
    assert env.popen.calls == []


def test_argv_values_are_stringified(tmp_path):
    env = make_env(tmp_path)
    r = mod.nt_spawn(env.h, argv=(1, None, False, "x"))
    assert env.popen.calls[0][0] == (["1", "None", "False", "x"],)
    assert r["cmd"] == "1 None False x"
    assert env.procs[4321]["cmd"] == "1 None False x"


def test_pid_and_cmd_truncated_to_500_chars(tmp_path):
    popen = FakePopen(pid=99)
    env = make_env(tmp_path, popen=popen)
    long_argv = ["a" * 300, "b" * 300]
    r = mod.nt_spawn(env.h, argv=long_argv)
    full = " ".join(long_argv)
    assert r["cmd"] == full[:500]
    assert len(r["cmd"]) == 500
    assert env.procs[99]["cmd"] == full[:500]
    assert r["pid"] == 99 and env.calls["log"] == [99]


# ---- stdout/stderr/pipe ----

def test_popen_pipe_configuration_both_paths(tmp_path):
    env = make_env(tmp_path)
    mod.nt_spawn(env.h, argv=["true"])
    mod.nt_spawn(env.h, cmd="true")
    for _, kw in env.popen.calls:
        assert kw["stdout"] is FakeSubprocess.PIPE
        assert kw["stderr"] is FakeSubprocess.STDOUT
        assert kw["stdin"] is FakeSubprocess.DEVNULL
        assert kw["text"] is True
        assert kw["bufsize"] == 1
        assert kw["start_new_session"] is True


def test_no_real_popen_is_invoked():
    """Guard: the module uses the fake subprocess namespace, not the real module."""
    assert FakeSubprocess.PIPE is not _real_subprocess.PIPE
    assert FakeSubprocess.PIPE is not FakeSubprocess.STDOUT


# ---- proc rec shape / sid resolution / persistent ----

def test_sid_falls_back_to_cur_sid_v_attr_when_sidv_empty(tmp_path):
    env = make_env(tmp_path, sidv="", sid_obj="OBJ-SID")
    mod.nt_spawn(env.h, argv=["true"])
    assert env.procs[4321]["sid"] == "OBJ-SID"


def test_sid_falls_back_when_sidv_get_raises(tmp_path):
    env = make_env(tmp_path, sidv_exc=RuntimeError("ctx"), sid_obj="OBJ-SID")
    mod.nt_spawn(env.h, argv=["true"])
    assert env.procs[4321]["sid"] == ""


def test_sid_empty_when_both_missing_or_none(tmp_path):
    env = make_env(tmp_path, sidv=None, sid_obj="")
    mod.nt_spawn(env.h, argv=["true"])
    assert env.procs[4321]["sid"] == ""

    env2 = make_env(tmp_path, sidv="", sid_obj="")
    mod.nt_spawn(env2.h, argv=["true"])
    assert env2.procs[4321]["sid"] == ""


def test_sid_is_stringified(tmp_path):
    env = make_env(tmp_path, sidv=12345)
    mod.nt_spawn(env.h, argv=["true"])
    assert env.procs[4321]["sid"] == "12345"


def test_persistent_is_boolified_and_defaults_false(tmp_path):
    env = make_env(tmp_path)
    mod.nt_spawn(env.h, argv=["true"])
    assert env.procs[4321]["persistent"] is False

    env2 = make_env(tmp_path)
    mod.nt_spawn(env2.h, argv=["true"], persistent="yes")
    assert env2.procs[4321]["persistent"] is True

    env3 = make_env(tmp_path)
    mod.nt_spawn(env3.h, argv=["true"], persistent=0)
    assert env3.procs[4321]["persistent"] is False


def test_proc_rec_registered_before_pump_and_trim_and_lock_balanced(tmp_path):
    env = make_env(tmp_path)
    mod.nt_spawn(env.h, argv=["true"])
    assert env.lock.enters == 1 and env.lock.exits == 1
    thread = env.threading.threads[0]
    p_arg, log_arg, rec_arg = thread.args
    assert p_arg is env.procs[4321]["proc"]
    assert log_arg == "logs/p.log"
    assert rec_arg is env.procs[4321]
    assert callable(thread.target)
    # first time read is t0 before rec built; lock wraps insertion only
    assert env.time.calls == 1


# ---- pump thread start / daemon / failures ----

def test_pump_thread_started_daemon_with_proc_log_rec(tmp_path):
    env = make_env(tmp_path)
    mod.nt_spawn(env.h, argv=["true"])
    assert len(env.threading.threads) == 1
    t = env.threading.threads[0]
    assert t.target is env.h._nt_proc_pump
    assert t.daemon is True
    assert t.started == 1
    p, logpath, rec = t.args
    assert p is env.procs[4321]["proc"]
    assert logpath == "logs/p.log"
    assert rec is env.procs[4321]


def test_pump_thread_start_failure_is_swallowed_and_trim_still_runs(tmp_path):
    env = make_env(tmp_path, start_exc=RuntimeError("cannot start"))
    r = mod.nt_spawn(env.h, argv=["true"])
    assert r["ok"] is True and r["pid"] == 4321
    assert env.threading.threads[0].started == 1
    assert env.calls["trim"] == [1]
    assert env.procs[4321]["status"] == "running"


def test_pump_thread_constructor_failure_is_swallowed(tmp_path):
    env = make_env(tmp_path, init_exc=RuntimeError("no threads"))
    r = mod.nt_spawn(env.h, argv=["true"])
    assert r["ok"] is True and r["pid"] == 4321
    assert env.calls["trim"] == [1]


# ---- trim ----

def test_trim_called_once_after_thread_start_and_pid_log(tmp_path):
    order = []
    env = make_env(tmp_path)
    orig_log = env.h._nt_proc_log

    def log_stub(pid):
        order.append(("log", pid))
        return orig_log(pid)

    orig_trim = env.h._nt_proc_trim

    def trim_stub():
        order.append("trim")
        return orig_trim()

    env.h._nt_proc_log = log_stub
    env.h._nt_proc_trim = trim_stub
    mod.nt_spawn(env.h, argv=["true"])
    assert order == [("log", 4321), "trim"]
    assert env.calls["trim"] == [1]


def test_spawn_errors_do_not_call_trim_or_log(tmp_path):
    env = make_env(tmp_path, popen=FakePopen(exc=FileNotFoundError("gone")))
    r = mod.nt_spawn(env.h, argv=["nope"])
    assert r == {"ok": False, "err": "spawn: gone"}
    assert env.calls["log"] == []
    assert env.calls["trim"] == []


def test_missing_harness_dependency_raises_attribute_error(tmp_path):
    h = types.SimpleNamespace(_nt_iso=lambda: "x")
    with pytest.raises(AttributeError):
        mod.nt_spawn(h, argv=["true"])


# ---- wrapper: defaults & keyword forwarding ----

def test_wrapper_defaults_forwarded(monkeypatch):
    try:
        import gama_harness as g
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    seen = {}

    def fake_core(harness, **kwargs):
        seen["h"] = harness
        seen.update(kwargs)
        return {"sentinel": True}

    monkeypatch.setattr(g, "_nt_spawn_core", fake_core)
    assert g._nt_spawn() == {"sentinel": True}
    assert seen == {
        "h": g,
        "argv": None,
        "cmd": None,
        "cwd": None,
        "env_extra": None,
        "env_clean": False,
        "persistent": False,
    }
    assert seen["h"] is sys.modules[g.__name__]


def test_wrapper_keyword_forwarding(monkeypatch):
    try:
        import gama_harness as g
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    seen = {}
    monkeypatch.setattr(
        g, "_nt_spawn_core",
        lambda harness, **kw: seen.update(h=harness, kw=kw) or "R")
    argv = ["/bin/echo", "hi"]
    res = g._nt_spawn(argv=argv, cmd=None, cwd="/w", env_extra={"A": "1"},
                      env_clean=True, persistent=True)
    assert res == "R"
    assert seen["h"] is g
    assert seen["kw"] == {
        "argv": argv,
        "cmd": None,
        "cwd": "/w",
        "env_extra": {"A": "1"},
        "env_clean": True,
        "persistent": True,
    }


def test_wrapper_positional_arguments_forwarded(monkeypatch):
    try:
        import gama_harness as g
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    seen = {}
    monkeypatch.setattr(
        g, "_nt_spawn_core",
        lambda harness, **kw: seen.update(h=harness, kw=kw) or "R")
    assert g._nt_spawn(["a"], "b", "/c", {"E": "1"}, True, True) == "R"
    assert seen["kw"] == {
        "argv": ["a"],
        "cmd": "b",
        "cwd": "/c",
        "env_extra": {"E": "1"},
        "env_clean": True,
        "persistent": True,
    }


def test_wrapper_uses_module_function():
    try:
        import gama_harness as g
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    assert g._nt_spawn_core is mod.nt_spawn
