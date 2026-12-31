"""Offline characterization tests for gama_nt_proc_pump.nt_proc_pump and the harness wrapper."""
import contextlib
import os as _real_os
import select as _real_select
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_nt_proc_pump as mod  # noqa: E402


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


class FakeClock:
    def __init__(self, start=1000.0):
        self.t = start

    def time(self):
        return self.t


class FakeOut:
    """stdout with fileno (select path) or without (fd None path)."""

    def __init__(self, lines, fd=7, readline_exc_at=None):
        self.lines = list(lines)
        self.fd = fd
        self.exc_at = readline_exc_at
        self.calls = 0

    def fileno(self):
        if self.fd is None:
            raise ValueError("no fileno")
        return self.fd

    def readline(self):
        self.calls += 1
        if self.exc_at is not None and self.calls == self.exc_at:
            raise OSError("boom")
        return self.lines.pop(0) if self.lines else ""


class FakeProc:
    def __init__(self, out=None, pid=42, rc=0, poll_val=None, wait_exc=None,
                 wait2_exc=None, terminate_exc=None, kill_exc=None):
        self.stdout = out
        self.pid = pid
        self.rc = rc
        self.poll_val = poll_val
        self.wait_exc = wait_exc
        self.wait2_exc = wait2_exc
        self.terminate_exc = terminate_exc
        self.kill_exc = kill_exc
        self.wait_calls = []
        self.terminated = False
        self.killed = False
        self.polls = 0

    def poll(self):
        self.polls += 1
        return self.poll_val

    def wait(self, timeout=None):
        self.wait_calls.append(timeout)
        if len(self.wait_calls) == 1 and self.wait_exc:
            raise self.wait_exc
        if len(self.wait_calls) > 1 and self.wait2_exc:
            raise self.wait2_exc
        return self.rc

    def terminate(self):
        self.terminated = True
        if self.terminate_exc:
            raise self.terminate_exc

    def kill(self):
        self.killed = True
        if self.kill_exc:
            raise self.kill_exc


@pytest.fixture
def env(monkeypatch):
    lock = FakeLock()
    clock = FakeClock()
    logs = []
    h = types.SimpleNamespace(
        _PROCS_LOCK=lock,
        _nt_iso=lambda: "ISO-NOW",
        log=lambda *a, **k: logs.append((a, k)),
        os=types.SimpleNamespace(environ={}, read=_real_os.read),
        time=clock,
    )
    return types.SimpleNamespace(h=h, lock=lock, clock=clock, logs=logs)


def set_select(monkeypatch, fn):
    monkeypatch.setattr(_real_select, "select", fn)


def ready(fds, *a):
    return (list(fds), [], [])


def run(env, p, tmp_path, rec=None):
    lp = tmp_path / "proc-42.log"
    rec = {"status": "running"} if rec is None else rec
    r = mod.nt_proc_pump(env.h, p, str(lp), rec)
    return r, rec, lp


def test_returns_none_and_streams_stdout(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    p = FakeProc(FakeOut(["a\n", "b\n"]))
    r, rec, lp = run(env, p, tmp_path)
    assert r is None
    assert lp.read_text() == "a\nb\n"
    assert rec["rc"] == 0 and rec["status"] == "exited"
    assert rec["ended"] == "ISO-NOW"
    assert p.wait_calls == [600]
    assert env.lock.enters == 1 and env.lock.exits == 1


def test_appends_to_existing_log(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    lp = tmp_path / "proc-42.log"
    lp.write_text("old\n")
    p = FakeProc(FakeOut(["new\n"]))
    mod.nt_proc_pump(env.h, p, str(lp), {"status": "running"})
    assert lp.read_text() == "old\nnew\n"


def test_nonzero_rc_marks_failed(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    _, rec, _ = run(env, FakeProc(FakeOut([]), rc=3), tmp_path)
    assert rec["rc"] == 3 and rec["status"] == "failed"


def test_status_not_running_preserved(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    _, rec, _ = run(env, FakeProc(FakeOut([]), rc=0), tmp_path, {"status": "killed"})
    assert rec["status"] == "killed" and rec["rc"] == 0 and rec["ended"] == "ISO-NOW"


def test_missing_status_not_set(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    _, rec, _ = run(env, FakeProc(FakeOut([])), tmp_path, {})
    assert "status" not in rec and rec["rc"] == 0


def test_no_fileno_uses_readline_loop_without_select(env, tmp_path, monkeypatch):
    def boom(*a):
        raise AssertionError("select must not be used")
    set_select(monkeypatch, boom)
    out = FakeOut(["x\n", "y\n"], fd=None)
    _, rec, lp = run(env, FakeProc(out), tmp_path)
    assert lp.read_text() == "x\ny\n"
    assert rec["status"] == "exited"


def test_no_fileno_readline_exception_breaks(env, tmp_path):
    out = FakeOut(["x\n", "y\n"], fd=None, readline_exc_at=2)
    _, rec, lp = run(env, FakeProc(out), tmp_path)
    assert lp.read_text() == "x\n"
    assert rec["status"] == "exited"


def test_select_readline_exception_breaks(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    out = FakeOut(["x\n", "y\n"], readline_exc_at=2)
    _, rec, lp = run(env, FakeProc(out), tmp_path)
    assert lp.read_text() == "x\n"


def test_select_exception_breaks(env, tmp_path, monkeypatch):
    def bad(*a):
        raise OSError("bad fd")
    set_select(monkeypatch, bad)
    out = FakeOut(["x\n"])
    _, rec, lp = run(env, FakeProc(out), tmp_path)
    assert lp.read_text() == ""
    assert out.calls == 0
    assert rec["status"] == "exited"


def test_select_timeout_with_process_exited_ends(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ([], [], []))
    p = FakeProc(FakeOut(["x\n"]), poll_val=0)
    _, rec, lp = run(env, p, tmp_path)
    assert p.polls == 1
    assert lp.read_text() == ""
    assert rec["status"] == "exited"


def test_select_passes_30s_timeout_and_fd(env, tmp_path, monkeypatch):
    seen = []

    def sel(r, w, x, t):
        seen.append((list(r), list(w), list(x), t))
        return ([], [], [])
    set_select(monkeypatch, sel)
    run(env, FakeProc(FakeOut([], fd=9), poll_val=0), tmp_path)
    assert seen == [([9], [], [], 30)]


def test_hard_limit_breaks_and_logs_warn(env, tmp_path, monkeypatch):
    env.h.os.environ["GAMA_NT_PUMP_MAX"] = "50"
    calls = {"n": 0}

    def sel(r, w, x, t):
        calls["n"] += 1
        env.clock.t += 30
        return ([], [], [])
    set_select(monkeypatch, sel)
    p = FakeProc(FakeOut([]), poll_val=None, pid=77)
    _, rec, _ = run(env, p, tmp_path)
    assert calls["n"] == 2  # 30 <= 50, 60 > 50
    assert len(env.logs) == 1
    (msg, lvl), kw = env.logs[0][0], env.logs[0][1]
    assert "PUMP_TIMEOUT_V1" in msg and "77" in msg and "50s" in msg
    assert lvl == "warn"
    assert rec["status"] == "exited"


def test_idle_then_data_then_eof(env, tmp_path, monkeypatch):
    seq = iter([([], [], []), ([7], [], [])])
    set_select(monkeypatch, lambda r, w, x, t: next(seq))
    out = FakeOut(["late\n"])
    p = FakeProc(out)
    _, rec, lp = run(env, p, tmp_path)
    assert lp.read_text() == "late\n"
    assert p.polls == 1
    # after data, select not called again? iterator exhausted -> StopIteration is caught as exception
    assert rec["status"] == "exited"


def test_partial_pipe_uses_os_read_not_blocking_readline(env, tmp_path, monkeypatch):
    env.h.os.environ["GAMA_NT_PUMP_MAX"] = "50"
    chunks = iter([b"partial"])
    env.h.os.read = lambda fd, n: next(chunks)
    out = FakeOut([])
    out.buffer = object()
    out.readline = lambda: (_ for _ in ()).throw(AssertionError("blocking readline called"))
    calls = {"n": 0}

    def sel(r, w, x, t):
        calls["n"] += 1
        if calls["n"] == 1:
            return ready(r)
        env.clock.t += 100
        return ([], [], [])
    set_select(monkeypatch, sel)
    _, rec, lp = run(env, FakeProc(out, pid=55), tmp_path)
    assert lp.read_text() == "partial"
    assert rec["status"] == "exited"
    assert calls["n"] == 2
    assert any("PUMP_TIMEOUT_V1" in x[0][0] for x in env.logs)


def test_partial_pipe_split_utf8_chunk_decodes_incrementally(env, tmp_path, monkeypatch):
    chunks = iter([b"\xc4", b"\x8d", b""])
    env.h.os.read = lambda fd, n: next(chunks)
    out = FakeOut([])
    out.buffer = object()
    out.readline = lambda: (_ for _ in ()).throw(AssertionError("blocking readline called"))
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    _, rec, lp = run(env, FakeProc(out, pid=56), tmp_path)
    assert lp.read_text(encoding="utf-8") == "č"
    assert rec["status"] == "exited"


@pytest.mark.parametrize("val", ["", "abc", None])
def test_bad_env_falls_back_to_default(env, tmp_path, monkeypatch, val):
    if val is not None:
        env.h.os.environ["GAMA_NT_PUMP_MAX"] = val
    n = {"i": 0}

    def sel(r, w, x, t):
        n["i"] += 1
        if n["i"] > 4:
            raise AssertionError("loop did not stop")
        env.clock.t += 7200
        return ([], [], [])
    set_select(monkeypatch, sel)
    _, rec, _ = run(env, FakeProc(FakeOut([]), pid=1), tmp_path)
    # default 21600: breaks when elapsed 28800 > 21600 on 4th iteration (21600 is not > 21600)
    assert n["i"] == 4
    assert "21600s" in env.logs[0][0][0]


def test_environ_missing_attr_uses_default(env, tmp_path, monkeypatch):
    env.h.os = types.SimpleNamespace()  # no environ -> AttributeError caught
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    _, rec, _ = run(env, FakeProc(FakeOut(["a\n"])), tmp_path)
    assert rec["status"] == "exited"


def test_log_write_error_breaks_but_finishes(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))

    class BadFile:
        def write(self, s):
            raise OSError("disk full")

        def flush(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr("builtins.open", lambda *a, **k: BadFile())
    out = FakeOut(["a\n", "b\n"])
    p = FakeProc(out)
    _, rec, _ = run(env, p, tmp_path)
    assert out.calls == 1
    assert rec["rc"] == 0 and rec["status"] == "exited"


def test_log_write_error_no_fileno_path(env, tmp_path, monkeypatch):
    class BadFile:
        def write(self, s):
            raise OSError("x")

        def flush(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr("builtins.open", lambda *a, **k: BadFile())
    out = FakeOut(["a\n", "b\n"], fd=None)
    _, rec, _ = run(env, FakeProc(out), tmp_path)
    assert out.calls == 1 and rec["status"] == "exited"


def test_open_failure_swallowed_still_waits(env, tmp_path):
    p = FakeProc(FakeOut(["a\n"]), rc=0)
    rec = {"status": "running"}
    bad = tmp_path / "nodir" / "x.log"
    assert mod.nt_proc_pump(env.h, p, str(bad), rec) is None
    assert p.wait_calls == [600]
    assert rec["status"] == "exited"


def test_open_uses_append_utf8_replace(env, tmp_path, monkeypatch):
    captured = {}
    real_open = open

    def fake_open(path, mode="r", **kw):
        captured.update(path=path, mode=mode, **kw)
        return real_open(path, mode, **kw)
    monkeypatch.setattr("builtins.open", fake_open)
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    run(env, FakeProc(FakeOut([])), tmp_path)
    assert captured["mode"] == "a"
    assert captured["encoding"] == "utf-8" and captured["errors"] == "replace"


def test_malformed_proc_no_stdout_attr(env, tmp_path):
    class P:
        pid = 5

        def wait(self, timeout=None):
            return 0
    rec = {"status": "running"}
    # _out None -> fileno AttributeError -> fd None -> readline AttributeError -> break
    r = mod.nt_proc_pump(env.h, P(), str(tmp_path / "l.log"), rec)
    assert r is None
    assert rec["status"] == "exited"


def test_stdout_none_proc(env, tmp_path):
    rec = {"status": "running"}
    mod.nt_proc_pump(env.h, FakeProc(None, rc=2), str(tmp_path / "l.log"), rec)
    assert rec["rc"] == 2 and rec["status"] == "failed"


def test_proc_without_wait_gives_rc_none_failed(env, tmp_path):
    rec = {"status": "running"}
    mod.nt_proc_pump(env.h, object(), str(tmp_path / "l.log"), rec)
    assert rec["rc"] is None
    assert rec["status"] == "failed"
    assert rec["ended"] == "ISO-NOW"


def test_wait_timeout_terminates_and_rewaits(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    p = FakeProc(FakeOut([]), rc=-15, wait_exc=TimeoutError("t"))
    _, rec, _ = run(env, p, tmp_path)
    assert p.terminated and not p.killed
    assert p.wait_calls == [600, 30]
    assert rec["rc"] == -15 and rec["status"] == "failed"


def test_terminate_fails_then_kill(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    p = FakeProc(FakeOut([]), wait_exc=TimeoutError(), terminate_exc=OSError())
    _, rec, _ = run(env, p, tmp_path)
    assert p.killed
    assert rec["rc"] is None and rec["status"] == "failed"


def test_second_wait_fails_then_kill(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    p = FakeProc(FakeOut([]), wait_exc=TimeoutError(), wait2_exc=TimeoutError())
    _, rec, _ = run(env, p, tmp_path)
    assert p.terminated and p.killed
    assert rec["rc"] is None


def test_kill_failure_swallowed(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    p = FakeProc(FakeOut([]), wait_exc=TimeoutError(), terminate_exc=OSError(),
                 kill_exc=OSError())
    _, rec, _ = run(env, p, tmp_path)
    assert rec["rc"] is None and rec["status"] == "failed"


def test_nt_iso_failure_swallowed_inside_lock(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))

    def bad():
        raise RuntimeError("iso")
    env.h._nt_iso = bad
    rec = {"status": "running"}
    _, rec, _ = run(env, FakeProc(FakeOut([])), tmp_path, rec)
    assert rec["rc"] == 0          # set before _nt_iso raised
    assert "ended" not in rec
    assert rec["status"] == "running"
    assert env.lock.enters == 1 and env.lock.exits == 1


def test_rec_not_mapping_swallowed(env, tmp_path, monkeypatch):
    set_select(monkeypatch, lambda r, w, x, t: ready(r))
    r = mod.nt_proc_pump(env.h, FakeProc(FakeOut([])), str(tmp_path / "l.log"), None)
    assert r is None
    assert env.lock.enters == 1


def test_missing_harness_dep_raises(tmp_path):
    h = types.SimpleNamespace(_nt_iso=lambda: "x", log=lambda *a: None,
                              os=_real_os, time=FakeClock())
    with pytest.raises(AttributeError):
        mod.nt_proc_pump(h, FakeProc(FakeOut([])), str(tmp_path / "l"), {})


def test_real_pipe_integration(env, tmp_path):
    """Real os.pipe + real select, tiny; no subprocess."""
    r_fd, w_fd = _real_os.pipe()
    rf = _real_os.fdopen(r_fd, "r")
    _real_os.write(w_fd, b"hello\nworld\n")
    _real_os.close(w_fd)
    p = FakeProc(rf)
    _, rec, lp = run(env, p, tmp_path)
    rf.close()
    assert lp.read_text() == "hello\nworld\n"
    assert rec["status"] == "exited"


def test_harness_wrapper_forwards(monkeypatch):
    try:
        import gama_harness as gh
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness not importable offline: %r" % (e,))
    seen = {}

    def fake_core(harness, p, logpath, rec):
        seen.update(h=harness, p=p, lp=logpath, rec=rec)
        return "sentinel"
    monkeypatch.setattr(gh, "_nt_proc_pump_core", fake_core)
    p, rec = object(), {}
    assert gh._nt_proc_pump(p, "/tmp/x.log", rec) == "sentinel"
    assert seen["h"] is sys.modules[gh.__name__]
    assert seen["p"] is p and seen["lp"] == "/tmp/x.log" and seen["rec"] is rec
