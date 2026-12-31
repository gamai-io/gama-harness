"""Offline characterization tests for gama_stall_guard_start.stall_guard_start and harness wrapper g._stall_guard_start.

No real threads/timers: fake threading/time/sys/os namespace; the watcher body is driven synchronously.
The module has no env gates/thresholds from env: thresholds (8 s stall, 15 s re-warn, 1.0 s poll) are hard-coded.
"""
import os
import types

import pytest

import gama_stall_guard_start as sgs
import gama_harness as g


class _Event:
    def __init__(self, script=None):
        self.script = list(script or [])
        self.flag = False
        self.waits = []

    def wait(self, timeout=None):
        self.waits.append(timeout)
        if self.flag:
            return True
        if self.script:
            return self.script.pop(0)
        return True  # exhausted -> stop loop

    def set(self):
        self.flag = True


class _Thread:
    instances = []

    def __init__(self, target=None, daemon=None, name=None):
        self.target = target
        self.daemon = daemon
        self.name = name
        self.started = False
        _Thread.instances.append(self)

    def start(self):
        self.started = True


def _frame(fname, name, line, back=None):
    code = types.SimpleNamespace(co_filename=fname, co_name=name)
    return types.SimpleNamespace(f_code=code, f_lineno=line, f_back=back, f_globals={}, f_locals={})


class _Time:
    def __init__(self, values):
        self.values = list(values)
        self.calls = 0

    def time(self):
        self.calls += 1
        return self.values.pop(0)


def _ns(event=None, frames_seq=None, times=(0.0,), tid=111, thread_cls=_Thread, logs=None):
    _Thread.instances = []
    logs = logs if logs is not None else []
    frames_seq = list(frames_seq or [])
    last = {}

    def _cf():
        if frames_seq:
            last["v"] = frames_seq.pop(0)
        return last.get("v", {})

    ev = event if event is not None else _Event()
    thr = types.SimpleNamespace(
        get_ident=lambda: tid,
        Event=lambda: ev,
        Thread=thread_cls,
    )
    ns = types.SimpleNamespace(
        log=lambda *a, **k: logs.append(a),
        os=os,
        sys=types.SimpleNamespace(_current_frames=_cf),
        threading=thr,
        time=_Time(times),
    )
    ns._logs = logs
    ns._ev = ev
    return ns


def test_returns_event_set_and_starts_daemon_thread():
    ns = _ns()
    stop = sgs.stall_guard_start(ns)
    assert stop == ns._ev.set
    assert len(_Thread.instances) == 1
    t = _Thread.instances[0]
    assert t.started is True
    assert t.daemon is True
    assert t.name is None
    assert callable(t.target)
    assert ns._logs == []
    # target not run yet -> no time calls
    assert ns.time.calls == 0


def test_stop_is_idempotent_and_sets_flag():
    ns = _ns()
    stop = sgs.stall_guard_start(ns)
    assert ns._ev.flag is False
    assert stop() is None
    assert stop() is None
    assert ns._ev.flag is True


def test_setup_exception_returns_noop_lambda():
    class _Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("no threads")

    ns = _ns(thread_cls=_Boom)
    stop = sgs.stall_guard_start(ns)
    assert callable(stop)
    assert stop() is None
    assert ns._ev.flag is False  # no-op, not Event.set


def test_get_ident_failure_returns_noop():
    ns = _ns()

    def _bad():
        raise OSError("x")

    ns.threading.get_ident = _bad
    stop = sgs.stall_guard_start(ns)
    assert stop() is None
    assert _Thread.instances == []


def test_missing_attribute_on_harness_raises():
    # attribute resolution happens before the try-block
    ns = _ns()
    del ns.time
    with pytest.raises(AttributeError):
        sgs.stall_guard_start(ns)


def _run_target(ns):
    sgs.stall_guard_start(ns)
    t = _Thread.instances[0]
    return t.target()


def test_watcher_returns_when_wait_true_immediately():
    ev = _Event(script=[True])
    ns = _ns(event=ev, times=[0.0])
    assert _run_target(ns) is None
    assert ev.waits == [1.0]
    assert ns._logs == []


def test_watcher_returns_when_thread_frame_missing():
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, frames_seq=[{}], times=[0.0])
    assert _run_target(ns) is None
    assert ev.waits == [1.0]  # only one poll; returned before second wait
    assert ns._logs == []


def test_watcher_returns_on_exception_in_frames():
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, times=[0.0])

    def _bad():
        raise RuntimeError("boom")

    ns.sys._current_frames = _bad
    assert _run_target(ns) is None
    assert ev.waits == [1.0]
    assert ns._logs == []


def test_watcher_no_warning_when_signature_changes():
    f1 = _frame("/a/mod.py", "fn", 1)
    f2 = _frame("/a/mod.py", "fn", 2)
    ev = _Event(script=[False, False, False])
    ns = _ns(event=ev, frames_seq=[{111: f1}, {111: f2}, {111: f1}], times=[0.0, 100.0, 200.0, 300.0])
    _run_target(ns)
    assert ns._logs == []
    assert ev.waits == [1.0, 1.0, 1.0, 1.0]


def test_watcher_no_warning_below_8s_threshold():
    f = _frame("/a/mod.py", "fn", 1)
    ev = _Event(script=[False, False])
    # t0=0; poll1 sig set @1 ; poll2 @9 -> dt=8 (not > 8)
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0, 9.0])
    _run_target(ns)
    assert ns._logs == []


def test_watcher_no_warning_when_rewarn_window_not_elapsed():
    f = _frame("/a/mod.py", "fn", 1)
    ev = _Event(script=[False, False])
    # stuck 12s but now - warned(0.0) = 12 <= 15 -> no warn
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0, 13.0])
    _run_target(ns)
    assert ns._logs == []


def test_watcher_warns_with_stack_and_label_and_level():
    inner = _frame("/x/y/inner.py", "inner_fn", 20)
    outer = _frame("/x/y/outer.py", "outer_fn", 10)
    inner.f_back = outer
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, frames_seq=[{111: inner}], times=[0.0, 1.0, 20.0])
    _run_target(ns, ) if False else sgs.stall_guard_start(ns, label="lbl")
    _Thread.instances[0].target()
    assert ns._logs == [
        ("STALL_GUARD_V1 lbl stuck 19s at outer.py:10|inner.py:20", "warn"),
        ("STALL_GUARD_STACK lbl | inner.py:20(inner_fn) <- outer.py:10(outer_fn)", "warn"),
    ]


def test_watcher_default_label_is_chat():
    f = _frame("/x/m.py", "fn", 5)
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0, 20.0])
    _run_target(ns)
    assert ns._logs[0][0].startswith("STALL_GUARD_V1 chat stuck 19s")
    assert ns._logs[0][1] == "warn"


def test_watcher_rewarns_only_after_15s():
    f = _frame("/x/m.py", "fn", 5)
    ev = _Event(script=[False, False, False, False])
    # warn @20; @25 suppressed (5s); @36 warn again (16s)
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0, 20.0, 25.0, 36.0])
    _run_target(ns)
    v1 = [l for l in ns._logs if l[0].startswith("STALL_GUARD_V1")]
    assert [l[0] for l in v1] == [
        "STALL_GUARD_V1 chat stuck 19s at m.py:5",
        "STALL_GUARD_V1 chat stuck 35s at m.py:5",
    ]


def test_watcher_logs_other_agent_threads_only_when_matching_and_truncates():
    main = _frame("/x/m.py", "fn", 5)
    agent = _frame("/z/a.py", "run_agent", 7)
    agent_long = _frame("/z/" + "q" * 900 + ".py", "agent_loop", 8)
    step = _frame("/z/s.py", "do_step", 9)
    other = _frame("/z/o.py", "idle", 3)
    me = _frame("/z/me.py", "run_agent", 1)  # tid 111 -> skipped as own thread
    frames = {111: main, 222: agent, 333: other, 444: step, 555: agent_long}
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, frames_seq=[frames], times=[0.0, 1.0, 20.0])
    _run_target(ns)
    thr = [l[0] for l in ns._logs if l[0].startswith("STALL_GUARD_THREAD")]
    assert thr[0] == "STALL_GUARD_THREAD chat tid=222 | a.py:7(run_agent)"
    assert thr[1] == "STALL_GUARD_THREAD chat tid=444 | s.py:9(do_step)"
    assert len(thr) == 3
    assert thr[2].startswith("STALL_GUARD_THREAD chat tid=555 | ")
    assert len(thr[2].split(" | ", 1)[1]) == 700
    assert all(l[1] == "warn" for l in ns._logs)
    assert not any("tid=333" in l[0] or "tid=111" in l[0] for l in ns._logs)
    del me


def test_watcher_thread_enumeration_error_is_swallowed():
    f = _frame("/x/m.py", "fn", 5)
    ev = _Event(script=[False, False])
    calls = {"n": 0}

    def _cf():
        calls["n"] += 1
        if calls["n"] <= 2:
            return {111: f}
        raise RuntimeError("enum fail")

    ns = _ns(event=ev, times=[0.0, 1.0, 20.0])
    ns.sys._current_frames = _cf
    _run_target(ns)
    # both primary logs written, error in thread enumeration swallowed, loop continued to final wait
    assert [l[0].split()[0] for l in ns._logs] == ["STALL_GUARD_V1", "STALL_GUARD_STACK"]
    assert ev.waits == [1.0, 1.0, 1.0]


def test_watcher_log_failure_returns_quietly():
    f = _frame("/x/m.py", "fn", 5)
    ev = _Event(script=[False, False])
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0, 20.0])

    def _badlog(*a, **k):
        raise RuntimeError("log down")

    ns.log = _badlog
    assert _run_target(ns) is None
    assert ev.waits == [1.0, 1.0]  # exited at the poll that failed


def test_watcher_stops_after_stop_called():
    f = _frame("/x/m.py", "fn", 5)
    ev = _Event(script=[False, False, False])
    ns = _ns(event=ev, frames_seq=[{111: f}], times=[0.0, 1.0])
    stop = sgs.stall_guard_start(ns)
    stop()
    assert _Thread.instances[0].target() is None
    assert ev.waits == [1.0]
    assert ns._logs == []


def test_wrapper_default_label_chat_and_passes_harness_module(monkeypatch):
    seen = []

    def _fake(h, label="?"):
        seen.append((h, label))
        return "stop-fn"

    monkeypatch.setattr(g, "_stall_guard_start_core", _fake)
    assert g._stall_guard_start() == "stop-fn"
    assert seen == [(g, "chat")]


def test_wrapper_forwards_label_positional_and_keyword(monkeypatch):
    seen = []
    monkeypatch.setattr(g, "_stall_guard_start_core", lambda h, label="?": seen.append(label) or None)
    assert g._stall_guard_start("chat:abc") is None
    assert g._stall_guard_start(label="kw") is None
    assert seen == ["chat:abc", "kw"]


def test_wrapper_live_returns_callable_without_running_thread(monkeypatch):
    started = []

    class _T:
        def __init__(self, target=None, daemon=None, **k):
            self.daemon = daemon

        def start(self):
            started.append(self.daemon)

    monkeypatch.setattr(g.threading, "Thread", _T)
    stop = g._stall_guard_start("t")
    assert callable(stop)
    assert started == [True]
    stop()
    stop()
