"""Offline characterization tests for gama_tool_watch.tool_watch and the
harness wrapper g._tool_watch."""
import os as _real_os
import re
import threading
import types

import gama_tool_watch as gtw
import gama_harness as g


class _FakeEvent:
    """Event whose wait() yields scripted results (True => stop)."""

    def __init__(self, waits=None):
        self._set = False
        self.waits = list(waits or [])
        self.wait_args = []

    def set(self):
        self._set = True

    def is_set(self):
        return self._set

    def wait(self, t=None):
        self.wait_args.append(t)
        if self.waits:
            r = self.waits.pop(0)
        else:
            r = True
        if r:
            self._set = True
        return r


class _FakeThread:
    created = []

    def __init__(self, target=None, daemon=None):
        self.target = target
        self.daemon = daemon
        self.started = False
        self.joined = []
        self.join_raises = False
        _FakeThread.created.append(self)

    def start(self):
        self.started = True

    def join(self, timeout=None):
        if self.join_raises:
            raise RuntimeError("boom")
        self.joined.append(timeout)


class _FakeThreading:
    def __init__(self, waits=None):
        self._waits = waits
        self.Thread = _FakeThread

    def Event(self):
        return _FakeEvent(self._waits)


class _FakeTime:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        self.t += 1
        return self.t


class _PR:
    def __init__(self, rc=0, out="o", err="e"):
        self.returncode = rc
        self.stdout = out
        self.stderr = err


class _FakeSub:
    def __init__(self, result=None, exc=None):
        self.result = result or _PR()
        self.exc = exc
        self.calls = []

    def run(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.exc:
            raise self.exc
        return self.result


def _ns(tmp_path, **kw):
    _FakeThread.created = []
    d = dict(
        _GATE_DESTR=re.compile(r"rm\s+-rf|mkfs"),
        _NT_ROOTS=[str(tmp_path)],
        _WATCH={},
        _WATCH_LOCK=threading.Lock(),
        _re=re,
        _watch_sig=lambda p: ("sig", 1),
        os=_real_os,
        subprocess=_FakeSub(),
        threading=_FakeThreading(),
        time=_FakeTime(),
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def test_default_op_is_list_empty(tmp_path):
    h = _ns(tmp_path)
    assert gtw.tool_watch(h, None) == {"ok": True, "watchers": []}
    assert gtw.tool_watch(h, {}) == {"ok": True, "watchers": []}


def test_unknown_op(tmp_path):
    r = gtw.tool_watch(_ns(tmp_path), {"op": "bogus"})
    assert r == {"ok": False, "err": "op: start|status|stop|list"}


def test_op_case_insensitive(tmp_path):
    r = gtw.tool_watch(_ns(tmp_path), {"op": "LIST"})
    assert r["ok"] is True and r["watchers"] == []


def test_start_requires_path_and_cmd(tmp_path):
    h = _ns(tmp_path)
    for a in ({"op": "start"}, {"op": "start", "path": str(tmp_path)}, {"op": "start", "cmd": "ls"}):
        assert gtw.tool_watch(h, a) == {"ok": False, "err": "path i cmd su obavezni"}
    assert h._WATCH == {}


def test_start_rejects_destructive_cmd(tmp_path):
    h = _ns(tmp_path)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "rm -rf /x"})
    assert r == {"ok": False, "err": "rejected: destructive/self command in watch"}
    assert _FakeThread.created == []


def test_start_rejects_self_command(tmp_path):
    h = _ns(tmp_path)
    for c in ("cat gama_harness.py", "echo GAMA-harness", "x gama_policy", "ls /etc/gama-harness", "gama_sigil_guard"):
        r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": c})
        assert r["err"] == "rejected: destructive/self command in watch", c


def test_start_path_outside_roots(tmp_path):
    other = tmp_path / "root"
    other.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    h = _ns(tmp_path, _NT_ROOTS=[str(other)])
    r = gtw.tool_watch(h, {"op": "start", "path": str(out), "cmd": "ls"})
    assert r == {"ok": False, "err": "path is not in allowed roots"}


def test_start_prefix_sibling_not_allowed(tmp_path):
    root = tmp_path / "ab"
    sib = tmp_path / "abc"
    root.mkdir()
    sib.mkdir()
    h = _ns(tmp_path, _NT_ROOTS=[str(root)])
    r = gtw.tool_watch(h, {"op": "start", "path": str(sib), "cmd": "ls"})
    assert r["err"] == "path is not in allowed roots"


def test_start_path_equal_to_root_allowed(tmp_path):
    h = _ns(tmp_path)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "r"})
    assert r["ok"] is True


def test_start_path_missing(tmp_path):
    h = _ns(tmp_path)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path / "nope"), "cmd": "ls"})
    assert r == {"ok": False, "err": "path does not exist"}


def test_start_success_shape_and_state(tmp_path):
    h = _ns(tmp_path)
    f = tmp_path / "f.txt"
    f.write_text("x")
    r = gtw.tool_watch(h, {"op": "start", "path": str(f), "cmd": "echo hi", "id": "w1", "interval": 5})
    rp = _real_os.path.realpath(str(f))
    assert r == {"ok": True, "id": "w1", "path": rp, "interval": 5.0}
    st = h._WATCH["w1"]
    assert st["path"] == rp and st["cmd"] == "echo hi"
    assert st["events"] == [] and st["sig"] == ("sig", 1)
    assert isinstance(st["ts"], float)
    th = _FakeThread.created[0]
    assert th.started and th.daemon is True and st["thread"] is th


def test_start_generated_id_and_truncation(tmp_path):
    h = _ns(tmp_path)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls"})
    assert r["id"].startswith("w_") and r["id"][2:].isdigit()
    r2 = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "x" * 200})
    assert r2["id"] == "x" * 80


def test_interval_clamped_and_default(tmp_path):
    h = _ns(tmp_path)
    p = str(tmp_path)
    assert gtw.tool_watch(h, {"op": "start", "path": p, "cmd": "ls", "id": "a"})["interval"] == 2.0
    assert gtw.tool_watch(h, {"op": "start", "path": p, "cmd": "ls", "id": "b", "interval": 0.1})["interval"] == 1.0
    assert gtw.tool_watch(h, {"op": "start", "path": p, "cmd": "ls", "id": "c", "interval": 999})["interval"] == 30.0


def test_bad_interval_swallowed(tmp_path):
    h = _ns(tmp_path)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "interval": "abc"})
    assert r["ok"] is False and r["err"].startswith("watch: ")


def test_max_10_watchers(tmp_path):
    h = _ns(tmp_path)
    for i in range(10):
        assert gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "k%d" % i})["ok"]
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "k10"})
    assert r == {"ok": False, "err": "max 10 watchera"}
    assert "k10" not in h._WATCH and len(h._WATCH) == 10


def test_status_missing_and_present(tmp_path):
    h = _ns(tmp_path)
    assert gtw.tool_watch(h, {"op": "status", "id": "zz"}) == {"ok": False, "err": "no watcher", "id": "zz"}
    assert gtw.tool_watch(h, {"op": "status"}) == {"ok": False, "err": "no watcher", "id": ""}
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "s"})
    h._WATCH["s"]["events"] = list(range(30))
    r = gtw.tool_watch(h, {"op": "status", "id": "s"})
    assert r["ok"] and r["id"] == "s" and r["running"] is True
    assert r["path"] == _real_os.path.realpath(str(tmp_path))
    assert r["events"] == list(range(10, 30))


def test_stop_existing(tmp_path):
    h = _ns(tmp_path)
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "s"})
    st = h._WATCH["s"]
    r = gtw.tool_watch(h, {"op": "stop", "id": "s"})
    assert r == {"ok": True, "id": "s", "stopped": True}
    assert st["stop"].is_set() and "s" not in h._WATCH
    assert st["thread"].joined == [2]


def test_stop_missing(tmp_path):
    r = gtw.tool_watch(_ns(tmp_path), {"op": "stop", "id": "nope"})
    assert r == {"ok": True, "id": "nope", "stopped": False}


def test_stop_join_error_swallowed(tmp_path):
    h = _ns(tmp_path)
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "s"})
    h._WATCH["s"]["thread"].join_raises = True
    r = gtw.tool_watch(h, {"op": "stop", "id": "s"})
    assert r == {"ok": True, "id": "s", "stopped": True}


def test_list_shape(tmp_path):
    h = _ns(tmp_path)
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "a"})
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "b"})
    h._WATCH["b"]["stop"].set()
    h._WATCH["a"]["events"].append({"x": 1})
    rp = _real_os.path.realpath(str(tmp_path))
    r = gtw.tool_watch(h, {"op": "list"})
    assert r == {"ok": True, "watchers": [
        {"id": "a", "path": rp, "running": True, "events": 1},
        {"id": "b", "path": rp, "running": False, "events": 0}]}


def _start_and_get_loop(h, tmp_path, interval=1):
    gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "echo hi", "id": "L", "interval": interval})
    return h._WATCH["L"], _FakeThread.created[-1].target


def test_loop_exits_immediately_when_stopped(tmp_path):
    h = _ns(tmp_path)
    st, loop = _start_and_get_loop(h, tmp_path)
    loop()  # fake event wait() -> True
    assert st["events"] == [] and h.subprocess.calls == []
    assert st["stop"].wait_args == [1.0]


def test_loop_runs_cmd_on_signature_change(tmp_path):
    sigs = iter([("a",), ("b",)])
    h = _ns(tmp_path, threading=_FakeThreading(waits=[False, True]))
    h._watch_sig = lambda p: ("a",) if not getattr(h, "_n", 0) else next(sigs)
    st, loop = _start_and_get_loop(h, tmp_path)
    h._n = 1
    h.subprocess = _FakeSub(_PR(3, "out", "err"))
    # re-bind: module reads subprocess at call time, so loop closure holds old one; rebuild
    h2 = _ns(tmp_path, threading=_FakeThreading(waits=[False, True]),
             subprocess=_FakeSub(_PR(3, "out", "err")))
    seq = iter([("a",), ("b",)])
    h2._watch_sig = lambda p: next(seq)
    st, loop = _start_and_get_loop(h2, tmp_path)
    assert st["sig"] == ("a",)
    loop()
    assert st["sig"] == ("b",)
    assert len(st["events"]) == 1
    ev = st["events"][0]
    assert ev["rc"] == 3 and ev["out"] == "outerr" and isinstance(ev["ts"], float)
    argv, kw = h2.subprocess.calls[0]
    assert argv == ["/bin/bash", "-lc", "echo hi"]
    assert kw == {"capture_output": True, "text": True, "timeout": 30}


def test_loop_no_run_when_sig_unchanged_or_falsy(tmp_path):
    seq = iter([("a",), ("a",), None])
    h = _ns(tmp_path, threading=_FakeThreading(waits=[False, False, True]))
    h._watch_sig = lambda p: next(seq)
    st, loop = _start_and_get_loop(h, tmp_path)
    loop()
    assert st["events"] == [] and h.subprocess.calls == []


def test_loop_process_error_recorded(tmp_path):
    seq = iter([("a",), ("b",)])
    h = _ns(tmp_path, threading=_FakeThreading(waits=[False, True]),
            subprocess=_FakeSub(exc=OSError("x" * 500)))
    h._watch_sig = lambda p: next(seq)
    st, loop = _start_and_get_loop(h, tmp_path)
    loop()
    ev = st["events"][0]
    assert ev["rc"] is None and ev["out"] == "ERR " + "x" * 200


def test_loop_output_truncated_and_none_streams(tmp_path):
    seq = iter([("a",), ("b",), ("c",)])
    h = _ns(tmp_path, threading=_FakeThreading(waits=[False, False, True]),
            subprocess=_FakeSub(_PR(0, "y" * 1000, None)))
    h._watch_sig = lambda p: next(seq)
    st, loop = _start_and_get_loop(h, tmp_path)
    loop()
    assert len(st["events"]) == 2
    assert st["events"][0]["out"] == "y" * 800
    h.subprocess.result = _PR(0, None, None)


def test_loop_events_capped_at_50(tmp_path):
    n = 60
    seq = iter([("s", i) for i in range(n + 1)])
    h = _ns(tmp_path, threading=_FakeThreading(waits=[False] * n + [True]))
    h._watch_sig = lambda p: next(seq)
    st, loop = _start_and_get_loop(h, tmp_path)
    loop()
    assert len(st["events"]) == 50


def test_exception_swallowed_in_top_level(tmp_path):
    h = _ns(tmp_path, _WATCH_LOCK=None)
    r = gtw.tool_watch(h, {"op": "list"})
    assert r["ok"] is False and r["err"].startswith("watch: ")


def test_real_threading_lifecycle(tmp_path):
    h = _ns(tmp_path, threading=threading)
    r = gtw.tool_watch(h, {"op": "start", "path": str(tmp_path), "cmd": "ls", "id": "real"})
    assert r["ok"]
    th = h._WATCH["real"]["thread"]
    assert th.is_alive()
    assert gtw.tool_watch(h, {"op": "stop", "id": "real"})["stopped"] is True
    assert not th.is_alive()


def test_harness_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_tool_watch_core", fake)
    assert g._tool_watch({"op": "list"}) == {"ok": "fwd"}
    assert seen["h"] is g and seen["a"] == {"op": "list"}


def test_harness_wrapper_live_list(monkeypatch):
    monkeypatch.setattr(g, "_WATCH", {})
    assert g._tool_watch({"op": "list"}) == {"ok": True, "watchers": []}
    assert g._tool_watch({"op": "status", "id": "q"}) == {"ok": False, "err": "no watcher", "id": "q"}
