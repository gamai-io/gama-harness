"""Offline characterization tests for gama_tool_pty.tool_pty and the harness wrapper g._tool_pty."""
import re
import signal
import subprocess
import threading
import types

import pytest

import gama_tool_pty as gtp
import gama_harness as g


class _FakeProc:
    def __init__(self, pid=4242, rc=0, alive=True):
        self.pid = pid
        self.returncode = rc
        self._alive = alive
        self.terminated = False
        self.killed = False

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.killed = True

    def poll(self):
        return None if self._alive else self.returncode


class _FakeOS:
    def __init__(self):
        self.closed = []
        self.written = []
        self.killed = []
        self.write_exc = None

    def close(self, fd):
        self.closed.append(fd)

    def write(self, fd, data):
        if self.write_exc:
            raise self.write_exc
        self.written.append((fd, data))
        return len(data)

    def getpgid(self, pid):
        return pid + 1000

    def killpg(self, pg, sig):
        self.killed.append((pg, sig))


class _FakeTime:
    @staticmethod
    def time():
        return 123.5


@pytest.fixture
def env(monkeypatch):
    import pty
    fos = _FakeOS()
    drains = []

    def drain(fd, timeout):
        drains.append((fd, timeout))
        return "OUT"

    h = types.SimpleNamespace(
        _GATE_DESTR=re.compile(r"rm\s+-rf\s+/"),
        _PTY={},
        _PTY_LOCK=threading.Lock(),
        _cur_sid_now=lambda: "sid1",
        _pty_drain=drain,
        _re=re,
        os=fos,
        time=_FakeTime,
    )
    procs = []

    def popen(argv, **kw):
        p = _FakeProc(pid=100 + len(procs))
        p.argv, p.kw = argv, kw
        procs.append(p)
        return p

    monkeypatch.setattr(pty, "openpty", lambda: (11, 12))
    monkeypatch.setattr(subprocess, "Popen", popen)
    h.procs, h.drains = procs, drains
    return h


def test_invalid_op(env):
    assert gtp.tool_pty(env, dict(op="bogus")) == dict(ok=False, err="op: start|run|write|read|stop|list")


def test_none_args_default_run_no_cmd(env):
    assert gtp.tool_pty(env, None) == dict(ok=False, err="no cmd")


@pytest.mark.parametrize("op", ["start", "run"])
def test_blank_cmd(env, op):
    assert gtp.tool_pty(env, dict(op=op, cmd="   ")) == dict(ok=False, err="no cmd")


@pytest.mark.parametrize("cmd", ["rm -rf /", "cat gama_harness.py", "x /etc/gama-harness/y",
                                 "GAMA harness", "cat gama_policy.py", "cat gama_sigil_guard.py"])
def test_rejected_cmds(env, cmd):
    r = gtp.tool_pty(env, dict(op="start", cmd=cmd))
    assert r == dict(ok=False, err="rejected: destructive/self command in pty")
    assert not env.procs and not env._PTY


def test_start(env):
    r = gtp.tool_pty(env, dict(op="start", cmd="sleep 5", id="a"))
    assert r == dict(ok=True, id="a", pid=100)
    p = env.procs[0]
    assert p.argv == ["/bin/bash", "-lc", "sleep 5"]
    assert p.kw["stdin"] == 12 and p.kw["start_new_session"] is True
    assert env.os.closed == [12]
    assert env._PTY["a"] == dict(p=p, fd=11, ts=123.5)


def test_start_default_id_from_sid_and_truncation(env):
    assert gtp.tool_pty(env, dict(op="start", cmd="ls"))["id"] == "sid1"
    r = gtp.tool_pty(env, dict(op="start", cmd="ls", id="x" * 200))
    assert r["id"] == "x" * 80
    env._cur_sid_now = lambda: ""
    assert gtp.tool_pty(env, dict(op="start", cmd="ls"))["id"] == "default"


def test_start_input_newline_handling(env):
    gtp.tool_pty(env, dict(op="start", cmd="cat", id="a", input="hi"))
    gtp.tool_pty(env, dict(op="start", cmd="cat", id="b", input="yo\n"))
    assert env.os.written == [(11, b"hi\n"), (11, b"yo\n")]


def test_start_input_write_error_swallowed(env):
    env.os.write_exc = OSError("x")
    assert gtp.tool_pty(env, dict(op="start", cmd="cat", id="a", input="hi"))["ok"] is True


def test_start_replaces_old_session(env):
    gtp.tool_pty(env, dict(op="start", cmd="a", id="k"))
    gtp.tool_pty(env, dict(op="start", cmd="b", id="k"))
    assert env.os.killed and env.os.killed[0] == (1100, signal.SIGKILL)
    assert 11 in env.os.closed
    assert env._PTY["k"]["p"] is env.procs[1]


def test_run(env):
    r = gtp.tool_pty(env, dict(op="run", cmd="echo hi", id="r", timeout=3))
    assert r == dict(ok=True, id="r", output="OUT", rc=0)
    assert env.drains == [(11, 3.0)]
    assert env.procs[0].terminated
    assert "r" not in env._PTY
    assert 11 in env.os.closed


def test_run_default_op_and_timeout_and_tail(env):
    env._pty_drain = lambda fd, t: "z" * 9000 + str(t)
    r = gtp.tool_pty(env, dict(cmd="echo hi", id="r"))
    assert len(r["output"]) == 8000 and r["output"].endswith("5.0")


def test_run_terminate_failure_kills_group(env, monkeypatch):
    def popen(argv, **kw):
        p = _FakeProc()

        def boom():
            raise RuntimeError("no")
        p.terminate = boom
        return p
    monkeypatch.setattr(subprocess, "Popen", popen)
    assert gtp.tool_pty(env, dict(op="run", cmd="x", id="r"))["ok"] is True
    assert env.os.killed


def test_write_read_no_session(env):
    for op in ("write", "read"):
        assert gtp.tool_pty(env, dict(op=op, id="nope")) == dict(ok=False, err="no session", id="nope")


def test_write_and_read(env):
    gtp.tool_pty(env, dict(op="start", cmd="cat", id="s"))
    assert gtp.tool_pty(env, dict(op="write", id="s", input="abc")) == dict(ok=True, id="s")
    assert env.os.written[-1] == (11, b"abc\n")
    assert gtp.tool_pty(env, dict(op="write", id="s")) == dict(ok=True, id="s")
    assert env.os.written[-1] == (11, b"\n")
    assert gtp.tool_pty(env, dict(op="read", id="s")) == dict(ok=True, id="s", output="OUT")
    assert env.drains[-1] == (11, 2.0)
    gtp.tool_pty(env, dict(op="read", id="s", timeout=7))
    assert env.drains[-1] == (11, 7.0)


def test_write_uses_default_sid(env):
    gtp.tool_pty(env, dict(op="start", cmd="cat"))
    assert gtp.tool_pty(env, dict(op="write", input="q")) == dict(ok=True, id="sid1")


def test_stop(env):
    gtp.tool_pty(env, dict(op="start", cmd="cat", id="s"))
    r = gtp.tool_pty(env, dict(op="stop", id="s"))
    assert r == dict(ok=True, id="s", stopped=True)
    assert "s" not in env._PTY
    assert env.os.killed[-1] == (1100, signal.SIGKILL)
    assert 11 in env.os.closed


def test_stop_unknown(env):
    assert gtp.tool_pty(env, dict(op="stop", id="zz")) == dict(ok=True, id="zz", stopped=False)


def test_stop_killpg_failure_falls_back_to_kill(env):
    gtp.tool_pty(env, dict(op="start", cmd="cat", id="s"))
    p = env._PTY["s"]["p"]

    def boom(*a):
        raise ProcessLookupError()
    env.os.killpg = boom
    assert gtp.tool_pty(env, dict(op="stop", id="s"))["stopped"] is True
    assert p.killed


def test_list(env):
    assert gtp.tool_pty(env, dict(op="list")) == dict(ok=True, sessions=[])
    gtp.tool_pty(env, dict(op="start", cmd="a", id="x"))
    gtp.tool_pty(env, dict(op="start", cmd="b", id="y"))
    env._PTY["y"]["p"]._alive = False
    r = gtp.tool_pty(env, dict(op="list"))
    assert r == dict(ok=True, sessions=[dict(id="x", pid=100, alive=True),
                                        dict(id="y", pid=101, alive=False)])


def test_op_case_insensitive(env):
    assert gtp.tool_pty(env, dict(op="LIST"))["ok"] is True


def test_exception_wrapped(env, monkeypatch):
    import pty

    def boom():
        raise OSError("e" * 500)
    monkeypatch.setattr(pty, "openpty", boom)
    r = gtp.tool_pty(env, dict(op="start", cmd="ls"))
    assert r["ok"] is False and r["err"].startswith("pty: e") and len(r["err"]) == len("pty: ") + 200


def test_wrapper_forwarding(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_tool_pty_core", lambda h, a: seen.append((h, a)) or dict(ok="fwd"))
    args = dict(op="list")
    assert g._tool_pty(args) == dict(ok="fwd")
    import sys
    assert seen[0][0] is sys.modules[g.__name__]
    assert seen[0][1] is args
