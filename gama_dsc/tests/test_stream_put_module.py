"""Offline characterization tests for gama_stream_put.stream_put and harness wrapper g._stream_put.

No network is used.  The module preamble resolves exactly two harness dependencies:
``harness._queue`` and ``harness._sse_seq_assign``.
"""
import queue as real_queue
import sys
import types
from collections import deque

import pytest

import gama_stream_put as mod
import gama_harness as g


class _FakeFull(Exception):
    pass


class _UnrelatedError(Exception):
    pass


class _Mutex:
    """Minimal context-manager mutex that records enter/exit and can fail on demand."""

    def __init__(self, log, fail_on=()):
        self.log = log
        self.fail_on = set(fail_on)
        self.depth = 0
        self.enters = 0
        self.exits = 0

    def __enter__(self):
        self.enters += 1
        self.log.append(("mutex_enter", self.enters))
        if self.enters in self.fail_on:
            raise RuntimeError("mutex-fail-%d" % self.enters)
        self.depth += 1
        return self

    def __exit__(self, exc_type, exc, tb):
        self.exits += 1
        self.depth -= 1
        self.log.append(("mutex_exit", self.exits))
        return False


class _NoDelList(list):
    """List whose indexed deletion always raises (exercises handler error paths)."""

    def __delitem__(self, idx):
        raise RuntimeError("del-disabled")


class _StubQueue:
    """Queue stand-in with live-like ``put_nowait``/``mutex``/``queue`` contract."""

    def __init__(self, items=(), maxsize=None, full_class=real_queue.Full, log=None,
                 backing="list", put_fail=(), put_fail_exc=None, mutex_fail_on=(),
                 mutex=None, items_cls=None):
        self.log = log if log is not None else []
        if items_cls is not None:
            self.queue = items_cls(items)
        elif backing == "deque":
            self.queue = deque(items, maxlen=maxsize)
        else:
            self.queue = list(items)
        self.maxsize = maxsize
        self._full_class = full_class
        self._put_calls = 0
        self._put_fail = set(put_fail)
        self._put_fail_exc = put_fail_exc or _UnrelatedError("put-fail")
        self.mutex = mutex if mutex is not None else _Mutex(self.log, mutex_fail_on)
        self.put_seen = []

    def put_nowait(self, item):
        self._put_calls += 1
        self.log.append(("put", self._put_calls, item))
        if self._put_calls in self._put_fail:
            raise self._put_fail_exc
        if self.maxsize is not None and len(self.queue) >= self.maxsize:
            raise self._full_class("full")
        self.queue.append(item)
        self.put_seen.append(item)


def _harness(queue_mod=None, seq_fn=None, log=None, missing=()):
    """Fake harness namespace exposing only the two module dependencies by default."""
    log = log if log is not None else []
    seq_calls = []

    if queue_mod is None:
        queue_mod = real_queue
    if seq_fn is None:
        def seq_fn(d):
            seq_calls.append(d)
            log.append(("assign", d))
            if isinstance(d, dict) and "_sse_seq" not in d:
                d["_sse_seq"] = len(seq_calls)
    ns = types.SimpleNamespace(_queue=queue_mod, _sse_seq_assign=seq_fn)
    for name in missing:
        delattr(ns, name)
    ns.seq_calls = seq_calls
    ns.log = log
    return ns


def _real_harness(missing=()):
    """Fake harness using stdlib queue.Queue's Full class (same class as real _queue.Full)."""
    return _harness(queue_mod=real_queue, missing=missing)


def _types(items):
    return [x.get("type") if isinstance(x, dict) else x for x in items]


# ------------------------- basic success / forwarding -------------------------

def test_success_dict_payload_assigned_before_put_and_returns_true():
    log = []
    h = _harness(log=log)
    q = _StubQueue(log=log)
    d = {"type": "gama_text", "text": "a"}

    assert mod.stream_put(h, q, d) is True
    assert h.seq_calls == [d]
    assert d == {"type": "gama_text", "text": "a", "_sse_seq": 1}
    # assignment precedes enqueue, and the exact object is enqueued
    assert log[0][0] == "mutex_enter" or log[0][0] == "assign"
    assert log[0] == ("assign", d)
    assert log[1][1] == 1 and log[1][2] is d
    assert q.queue == [d]
    assert q.put_seen == [d]
    assert q.put_seen[0] is d
    assert len(q.queue) == 1
    assert q.mutex.depth == 0
    assert q.mutex.enters == 0
    assert q.mutex.exits == 0


def test_success_with_real_queue_and_sequence_assignment():
    h = _real_harness()
    q = real_queue.Queue(maxsize=3)
    d = {"type": "gama_text", "text": "x"}

    assert mod.stream_put(h, q, d) is True
    assert d["_sse_seq"] == 1
    assert q.qsize() == 1
    assert q.get_nowait() is d
    assert q.empty()


def test_seq_assign_called_with_exact_d_and_only_once():
    calls = []
    h = _harness(seq_fn=lambda d: calls.append(d))
    q = _StubQueue()
    d = {"type": "done"}

    assert mod.stream_put(h, q, d) is True
    assert calls == [d]
    assert calls[0] is d
    assert len(q.queue) == 1


def test_seq_assign_that_does_not_mutate_dict_still_succeeds():
    h = _harness(seq_fn=lambda d: None)
    q = _StubQueue()
    d = {"type": "done", "ok": True}

    assert mod.stream_put(h, q, d) is True
    assert d == {"type": "done", "ok": True}
    assert q.queue == [d]


def test_seq_assign_failure_aborts_before_put():
    def boom(d):
        raise ValueError("seq-failed")

    h = _harness(seq_fn=boom)
    q = _StubQueue()
    d = {"type": "gama_text", "text": "lost"}

    assert mod.stream_put(h, q, d) is False
    assert q.queue == []
    assert q.put_seen == []
    assert d == {"type": "gama_text", "text": "lost"}


def test_seq_assign_raising_base_exception_like_runtime_error_is_swallowed_to_false():
    calls = []
    h = _harness(seq_fn=lambda d: calls.append(d) or (_ for _ in ()).throw(RuntimeError("x")))
    q = _StubQueue(items=[{"type": "done"}])
    assert mod.stream_put(h, q, {"type": "gama_text"}) is False
    assert len(calls) == 1
    assert q.queue == [{"type": "done"}]


def test_put_non_full_exception_returns_false_without_eviction():
    h = _real_harness()
    q = _StubQueue(items=[{"type": "gama_text", "text": "old"}],
                   put_fail=(1,), put_fail_exc=_UnrelatedError("boom"))
    d = {"type": "done"}

    assert mod.stream_put(h, q, d) is False
    assert q.queue == [{"type": "gama_text", "text": "old"}]
    assert q._put_calls == 1
    assert q.mutex.enters == 0


def test_put_type_error_and_value_error_return_false():
    for exc in (TypeError("t"), ValueError("v")):
        h = _real_harness()
        q = _StubQueue(put_fail=(1,), put_fail_exc=exc)
        assert mod.stream_put(h, q, {"type": "done"}) is False
        assert q.queue == []


# ------------------------- d variants -------------------------

@pytest.mark.parametrize("d", [
    None,
    "",
    b"",
    {},
    {"type": None},
    {"type": ""},
    {"type": 0},
    {"type": 123},
    {"type": "done", "ok": True},
    "gama_text",
    b"gama_text",
    [],
    ["gama_text"],
    0,
    False,
])
def test_d_variants_success_path_preserved_verbatim(d):
    seen = []
    h = _harness(seq_fn=lambda x: seen.append(x))
    q = _StubQueue()

    assert mod.stream_put(h, q, d) is True
    assert len(seen) == 1 and seen[0] is d
    assert len(q.queue) == 1 and q.queue[0] is d
    assert q.put_seen[0] is d


def test_none_payload_with_real_queue():
    h = _real_harness()
    q = real_queue.Queue(maxsize=1)
    assert mod.stream_put(h, q, None) is True
    assert q.get_nowait() is None


def test_falsy_dict_is_still_handled_as_dict_by_seq_assign():
    h = _harness()
    q = _StubQueue()
    d = {}
    assert mod.stream_put(h, q, d) is True
    assert d == {"_sse_seq": 1}
    assert q.queue == [d]


# ------------------------- queue full: drop oldest text -------------------------

def test_full_queue_drops_oldest_text_and_keeps_controls_order():
    h = _real_harness()
    q = real_queue.Queue(maxsize=3)
    assert mod.stream_put(h, q, {"type": "gama_text", "text": "a"}) is True
    assert mod.stream_put(h, q, {"type": "tool_call", "name": "shell"}) is True
    assert mod.stream_put(h, q, {"type": "gama_text", "text": "b"}) is True
    assert q.full()

    incoming = {"type": "gama_text", "text": "c"}
    assert mod.stream_put(h, q, incoming) is True
    assert q.full()
    items = []
    while not q.empty():
        items.append(q.get_nowait())
    assert _types(items) == ["tool_call", "gama_text", "gama_text"]
    assert items[0]["name"] == "shell"
    assert [x["text"] for x in items if x["type"] == "gama_text"] == ["b", "c"]
    assert items[-1] is incoming
    assert all("_sse_seq" in x for x in items)


def test_full_queue_drops_only_first_oldest_text_in_original_order():
    h = _real_harness()
    q = _StubQueue(
        items=[
            {"type": "tool_call", "name": "t1"},
            {"type": "gama_text", "text": "old1"},
            {"type": "gama_text", "text": "old2"},
            {"type": "done"},
        ],
        maxsize=4,
    )
    incoming = {"type": "gama_text", "text": "new"}

    assert mod.stream_put(h, q, incoming) is True
    assert _types(q.queue) == ["tool_call", "gama_text", "done", "gama_text"]
    assert [x.get("text") for x in q.queue if x["type"] == "gama_text"] == ["old2", "new"]
    assert q.queue[-1] is incoming
    assert q.mutex.depth == 0


def test_full_queue_text_drop_skips_non_text_non_dict_and_other_types():
    h = _real_harness()
    old_items = [
        None,
        "string",
        b"bytes",
        123,
        {"type": None},
        {"type": ""},
        {"type": 0},
        {"type": 123},
        {"type": "tool_call", "name": "keep"},
        {"type": "gama_text", "text": "drop-me"},
        {"type": "gama_text", "text": "later"},
    ]
    q = _StubQueue(items=old_items, maxsize=len(old_items))

    assert mod.stream_put(h, q, {"type": "gama_text", "text": "new"}) is True
    assert len(q.queue) == len(old_items)
    assert {"type": "gama_text", "text": "drop-me"} not in q.queue
    assert {"type": "gama_text", "text": "later"} in q.queue
    # original ordering of survivors preserved; new item appended
    assert q.queue[0] is None
    assert q.queue[1] == "string"
    assert q.queue[-2] == {"type": "gama_text", "text": "later"}
    assert q.queue[-1] == {"type": "gama_text", "text": "new", "_sse_seq": 1}


def test_full_queue_accepts_any_incoming_event_when_a_text_can_be_evicted():
    for incoming in (
        {"type": "done", "ok": True},
        {"type": "error", "err": "e"},
        {"type": "gama_stop"},
        {"type": "tool_result"},
        None,
        "",
        b"raw",
        "gama_text",
    ):
        h = _real_harness()
        q = _StubQueue(items=[{"type": "gama_text", "text": "t"}], maxsize=1)
        assert mod.stream_put(h, q, incoming) is True
        assert len(q.queue) == 1
        assert q.queue[0] is incoming


def test_full_queue_text_eviction_does_not_require_incoming_type_text():
    # A non-dict payload has _dt == "" so it never hits the "drop incoming text" branch.
    h = _real_harness()
    q = _StubQueue(items=[{"type": "gama_text", "text": "old"}], maxsize=1)
    assert mod.stream_put(h, q, b"gama_text") is True
    assert q.queue == [b"gama_text"]


# ------------------------- queue full: no text available -------------------------

def test_full_queue_incoming_text_dropped_when_no_text_present():
    h = _real_harness()
    original = [
        {"type": "tool_call", "name": "a"},
        {"type": "done"},
        {"type": "error", "err": "e"},
    ]
    q = _StubQueue(items=list(original), maxsize=3)

    assert mod.stream_put(h, q, {"type": "gama_text", "text": "z"}) is False
    assert q.queue == original
    assert q._put_calls == 1
    # first (failed) put + mutex scan only; no second put attempt
    assert q.mutex.enters == 1
    assert q.mutex.exits == 1
    assert q.mutex.depth == 0


@pytest.mark.parametrize("d,expected_dt", [
    ({"type": "gama_text"}, "gama_text"),
    ({"type": "gama_text", "text": ""}, "gama_text"),
    ({"type": None}, ""),
    ({}, ""),
    (None, ""),
    ("gama_text", ""),
    (b"gama_text", ""),
])
def test_incoming_text_classification_only_applies_to_dict_type(d, expected_dt):
    # For non-dict payloads _dt == "" so the no-text text-drop branch is skipped and
    # the second phase evicts the oldest non-terminal control event instead.
    h = _real_harness()
    q = _StubQueue(items=[{"type": "tool_call"}, {"type": "done"}], maxsize=2)
    res = mod.stream_put(h, q, d)
    if expected_dt == "gama_text":
        assert res is False
        assert _types(q.queue) == ["tool_call", "done"]
    else:
        assert res is True
        assert len(q.queue) == 2
        assert q.queue[0] == {"type": "done"}
        assert q.queue[1] is d


def test_full_queue_control_evicts_oldest_nonterminal_control():
    h = _real_harness()
    q = _StubQueue(
        items=[
            {"type": "tool_call", "name": "oldest"},
            {"type": "tool_result", "name": "older"},
            {"type": "done"},
        ],
        maxsize=3,
    )
    incoming = {"type": "error", "err": "new"}

    assert mod.stream_put(h, q, incoming) is True
    assert _types(q.queue) == ["tool_result", "done", "error"]
    assert q.queue[0]["name"] == "older"
    assert q.queue[-1] is incoming


@pytest.mark.parametrize("protected", ["done", "error", "gama_stop"])
def test_terminal_events_are_never_evicted_in_second_phase(protected):
    h = _real_harness()
    q = _StubQueue(
        items=[
            {"type": protected},
            {"type": "tool_call"},
            {"type": "done"},
        ],
        maxsize=3,
    )
    assert mod.stream_put(h, q, {"type": "tool_result"}) is True
    assert _types(q.queue) == [protected, "done", "tool_result"]


def test_full_queue_all_terminal_controls_returns_false_unchanged():
    h = _real_harness()
    original = [
        {"type": "done"},
        {"type": "error", "err": "x"},
        {"type": "gama_stop"},
    ]
    for incoming in ({"type": "done"}, {"type": "error"}, {"type": "gama_stop"},
                     {"type": "tool_call"}, {"type": "unknown"}, None, ""):
        q = _StubQueue(items=[dict(x) for x in original], maxsize=3)
        assert mod.stream_put(h, q, incoming) is False
        assert q.queue == original
        assert q._put_calls == 1
        assert q.mutex.enters == 2
        assert q.mutex.exits == 2


def test_second_phase_skips_non_dict_and_dict_without_protected_type():
    h = _real_harness()
    q = _StubQueue(
        items=[
            None,
            "raw",
            {"type": None},
            {"type": 0},
            {"type": 123},
            {"type": "done"},
        ],
        maxsize=6,
    )
    incoming = {"type": "error", "err": "e"}

    assert mod.stream_put(h, q, incoming) is True
    # None has no .get and is skipped; "raw" skipped; None-type dict evicted first
    assert len(q.queue) == 6
    assert None in q.queue and "raw" in q.queue
    assert {"type": None} not in q.queue
    assert q.queue[-1] is incoming


def test_second_phase_picks_oldest_eligible_after_skipping_protected_only():
    h = _real_harness()
    q = _StubQueue(
        items=[
            {"type": "done"},
            {"type": "error"},
            {"type": "gama_stop"},
            {"type": "tool_call", "name": "evict-me"},
            {"type": "tool_result", "name": "keep-me"},
        ],
        maxsize=5,
    )
    assert mod.stream_put(h, q, {"type": "done", "n": 2}) is True
    assert [x.get("name", x["type"]) for x in q.queue] == [
        "done", "error", "gama_stop", "keep-me", "done",
    ]


def test_full_queue_with_non_dict_old_items_never_evicts_them_in_either_phase():
    h = _real_harness()
    original = [None, "x", b"y", 1]
    q = _StubQueue(items=list(original), maxsize=4)
    assert mod.stream_put(h, q, {"type": "tool_call"}) is False
    assert q.queue == original
    assert q._put_calls == 1


# ------------------------- ordering / bounds with live queue -------------------------

def test_live_queue_maxsize_one_repeated_text_stays_bounded_and_ordered():
    h = _real_harness()
    q = real_queue.Queue(maxsize=1)
    assert mod.stream_put(h, q, {"type": "gama_text", "text": "1"}) is True
    for i in range(1, 10):
        assert mod.stream_put(h, q, {"type": "gama_text", "text": str(i + 1)}) is True
        assert q.qsize() == 1
        assert q.full()
    assert q.get_nowait()["text"] == "10"
    assert q.empty()


def test_live_unbounded_queue_never_evicts():
    h = _real_harness()
    q = real_queue.Queue(maxsize=0)
    for i in range(5):
        assert mod.stream_put(h, q, {"type": "gama_text", "text": str(i)}) is True
    assert q.qsize() == 5
    assert [q.get_nowait()["_sse_seq"] for _ in range(5)] == [1, 2, 3, 4, 5]


def test_stub_backed_by_deque_and_mutex_acquire_release_around_mutation():
    log = []
    h = _harness(log=log)
    q = _StubQueue(
        items=[{"type": "gama_text", "text": "old"}, {"type": "done"}],
        maxsize=2,
        backing="deque",
        log=log,
    )
    incoming = {"type": "gama_text", "text": "new"}

    assert mod.stream_put(h, q, incoming) is True
    assert isinstance(q.queue, deque)
    assert len(q.queue) == 2
    assert [x.get("text", x["type"]) for x in q.queue] == ["done", "new"]
    # assign -> put(fail) -> mutex enter/exit -> put(success)
    assert [e[0] for e in log] == ["assign", "put", "mutex_enter", "mutex_exit", "put"]
    assert q.mutex.enters == 1 and q.mutex.exits == 1
    assert q.mutex.depth == 0


def test_live_queue_full_drop_preserves_remaining_order_and_new_at_end():
    h = _real_harness()
    q = real_queue.Queue(maxsize=4)
    for ev in (
        {"type": "tool_call", "n": 1},
        {"type": "gama_text", "text": "t1"},
        {"type": "tool_result", "n": 2},
        {"type": "gama_text", "text": "t2"},
    ):
        assert mod.stream_put(h, q, ev) is True
    incoming = {"type": "done"}
    assert mod.stream_put(h, q, incoming) is True
    items = []
    while not q.empty():
        items.append(q.get_nowait())
    assert [x.get("type") for x in items] == ["tool_call", "tool_result", "gama_text", "done"]
    assert items[2]["text"] == "t2"
    assert items[3] is incoming


# ------------------------- error / failure paths -------------------------

def test_drop_and_retry_put_failure_returns_false_after_eviction():
    h = _real_harness()
    q = _StubQueue(
        items=[{"type": "gama_text", "text": "old"}, {"type": "done"}],
        maxsize=2,
        put_fail=(2,),
        put_fail_exc=_UnrelatedError("retry-failed"),
    )
    d = {"type": "gama_text", "text": "new"}

    assert mod.stream_put(h, q, d) is False
    assert q.queue == [{"type": "done"}]
    assert q._put_calls == 2
    assert q.mutex.depth == 0
    # incoming event was still sequence-assigned before the failed first put
    assert d["_sse_seq"] == 1


def test_second_phase_drop_and_retry_put_failure_falls_through_to_false():
    h = _real_harness()
    q = _StubQueue(
        items=[{"type": "tool_call"}, {"type": "done"}],
        maxsize=2,
        put_fail=(2,),
        put_fail_exc=_UnrelatedError("retry-failed"),
    )
    incoming = {"type": "error"}

    assert mod.stream_put(h, q, incoming) is False
    # first phase removed the non-terminal control; second put then failed
    assert q.queue == [{"type": "done"}]
    assert q._put_calls == 2
    assert q.mutex.enters == 2 and q.mutex.exits == 2


def test_first_phase_mutex_enter_exception_is_swallowed_then_text_returns_false():
    log = []
    h = _harness(log=log)
    q = _StubQueue(
        items=[{"type": "gama_text", "text": "old"}],
        maxsize=1,
        log=log,
        mutex_fail_on=(1, 2),
    )

    assert mod.stream_put(h, q, {"type": "gama_text", "text": "new"}) is False
    assert q.queue == [{"type": "gama_text", "text": "old"}]
    assert q._put_calls == 1
    assert q.mutex.enters == 1
    assert q.mutex.depth == 0


def test_first_phase_mutex_failure_then_second_phase_succeeds_for_control():
    log = []
    h = _harness(log=log)
    q = _StubQueue(
        items=[{"type": "tool_call"}, {"type": "done"}],
        maxsize=2,
        log=log,
        mutex_fail_on=(1,),
    )
    incoming = {"type": "error"}

    assert mod.stream_put(h, q, incoming) is True
    assert _types(q.queue) == ["done", "error"]
    assert q._put_calls == 2
    # first mutex enter raised, second entered and exited normally
    assert q.mutex.enters == 2
    assert q.mutex.exits == 1
    assert q.mutex.depth == 0


def test_both_phase_mutex_failures_return_false():
    h = _real_harness()
    q = _StubQueue(
        items=[{"type": "tool_call"}, {"type": "done"}],
        maxsize=2,
        mutex_fail_on=(1, 2),
    )
    assert mod.stream_put(h, q, {"type": "error"}) is False
    assert _types(q.queue) == ["tool_call", "done"]
    assert q._put_calls == 1
    assert q.mutex.enters == 2


def test_first_phase_del_raises_then_text_returns_false():
    h = _real_harness()
    q = _StubQueue(
        items=[{"type": "gama_text", "text": "old"}],
        maxsize=1,
        items_cls=_NoDelList,
    )
    assert mod.stream_put(h, q, {"type": "gama_text", "text": "new"}) is False
    assert q.queue == [{"type": "gama_text", "text": "old"}]
    assert q._put_calls == 1
    assert q.mutex.enters == 1 and q.mutex.exits == 1


def test_second_phase_del_raises_returns_false():
    h = _real_harness()
    q = _StubQueue(
        items=[{"type": "tool_call"}, {"type": "done"}],
        maxsize=2,
        items_cls=_NoDelList,
    )
    assert mod.stream_put(h, q, {"type": "error"}) is False
    assert _types(q.queue) == ["tool_call", "done"]
    assert q._put_calls == 1
    assert q.mutex.enters == 2 and q.mutex.exits == 2


def test_queue_iteration_exception_is_swallowed():
    h = _real_harness()

    class _BadQueue:
        def __init__(self):
            self.log = []
            self._put_calls = 0
            self.mutex = _Mutex(self.log)

        @property
        def queue(self):
            return self

        def __iter__(self):
            raise RuntimeError("cannot-iterate")

        def put_nowait(self, item):
            self._put_calls += 1
            self.log.append(("put", self._put_calls, item))
            raise real_queue.Full("full")

    q = _BadQueue()
    assert mod.stream_put(h, q, {"type": "gama_text"}) is False
    assert q._put_calls == 1
    assert q.mutex.enters == 1 and q.mutex.exits == 1
    assert q.mutex.depth == 0


def test_real_queue_full_class_matches_harness_queue_module():
    h = _harness(queue_mod=real_queue)
    q = real_queue.Queue(maxsize=1)
    assert mod.stream_put(h, q, {"type": "gama_text", "text": "a"}) is True
    assert mod.stream_put(h, q, {"type": "done"}) is True
    assert q.get_nowait()["type"] == "done"


def test_custom_full_class_only_recognized_via_harness_queue_namespace():
    h = _harness(queue_mod=types.SimpleNamespace(Full=_FakeFull))
    q = _StubQueue(maxsize=0, full_class=_FakeFull)  # every put raises custom _FakeFull
    # queue has no text/control -> both scans empty -> False
    assert mod.stream_put(h, q, {"type": "done"}) is False
    assert q._put_calls == 1


def test_real_queue_full_not_caught_when_harness_declares_different_full():
    h = _harness(queue_mod=types.SimpleNamespace(Full=_FakeFull))
    q = real_queue.Queue(maxsize=1)
    q.put_nowait({"type": "done"})
    # real queue raises real queue.Full, not the fake namespace's Full; the
    # generic outer except Exception still converts it to False without eviction.
    assert mod.stream_put(h, q, {"type": "error"}) is False
    assert q.get_nowait() == {"type": "done"}


def test_missing_harness_dependencies_propagate_attribute_error():
    q = _StubQueue()
    with pytest.raises(AttributeError):
        mod.stream_put(types.SimpleNamespace(_sse_seq_assign=lambda d: None), q, {})
    with pytest.raises(AttributeError):
        mod.stream_put(types.SimpleNamespace(_queue=types.SimpleNamespace(Full=_FakeFull)),
                       q, {})
    with pytest.raises(AttributeError):
        mod.stream_put(types.SimpleNamespace(), q, {})


def test_harness_namespace_lacking_full_raises_when_exception_not_full():
    # Since _queue.Full is evaluated at exception matching, missing Full raises AttributeError
    h = types.SimpleNamespace(_queue=types.SimpleNamespace(), _sse_seq_assign=lambda d: None)
    q = _StubQueue(put_fail=(1,), put_fail_exc=_UnrelatedError("x"))
    with pytest.raises(AttributeError):
        mod.stream_put(h, q, {"type": "done"})


def test_seq_assign_does_not_need_queue_attribute_during_failure():
    calls = []

    class _H:
        _queue = types.SimpleNamespace(Full=_FakeFull)

        def _sse_seq_assign(self, d):
            calls.append(d)

    q = _StubQueue(put_fail=(1,), put_fail_exc=_FakeFull("full"))
    assert mod.stream_put(_H(), q, None) is False
    assert calls == [None]


# ------------------------- harness wrapper g._stream_put -------------------------

@pytest.mark.parametrize("sentinel", [True, False, None, {"ok": True}, {}, [], "x", 0])
def test_wrapper_forwards_exact_args_and_result(monkeypatch, sentinel):
    calls = []

    def fake_core(harness, q, d):
        calls.append((harness, q, d))
        return sentinel

    monkeypatch.setattr(g, "_stream_put_core", fake_core)
    q = object()
    d = {"type": "gama_text"}

    res = g._stream_put(q, d)
    assert res is sentinel
    assert calls == [(g, q, d)]
    assert calls[0][0] is sys.modules[g.__name__]
    assert calls[0][1] is q
    assert calls[0][2] is d


def test_wrapper_uses_live_module_namespace_and_sequence(monkeypatch):
    old_seq = None
    with g._STREAM_RING_LOCK:
        old_seq = g._SSE_SEQ[0]
    try:
        q = real_queue.Queue(maxsize=2)
        d = {"type": "gama_text", "text": "wrapper"}
        assert g._stream_put(q, d) is True
        assert d["_sse_seq"] == old_seq + 1
        assert q.get_nowait() is d
    finally:
        with g._STREAM_RING_LOCK:
            g._SSE_SEQ[0] = old_seq


def test_wrapper_full_queue_drops_oldest_text_with_real_core():
    with g._STREAM_RING_LOCK:
        old_seq = g._SSE_SEQ[0]
    try:
        q = real_queue.Queue(maxsize=2)
        d1 = {"type": "gama_text", "text": "a"}
        d2 = {"type": "done", "ok": True}
        assert g._stream_put(q, d1) is True
        assert g._stream_put(q, d2) is True
        d3 = {"type": "gama_text", "text": "b"}
        assert g._stream_put(q, d3) is True
        items = []
        while not q.empty():
            items.append(q.get_nowait())
        assert _types(items) == ["done", "gama_text"]
        assert items[0] is d2
        assert items[1] is d3
        assert d1["_sse_seq"] == old_seq + 1
        assert d2["_sse_seq"] == old_seq + 2
        assert d3["_sse_seq"] == old_seq + 3
    finally:
        with g._STREAM_RING_LOCK:
            g._SSE_SEQ[0] = old_seq


def test_wrapper_seq_assign_is_real_harness_function():
    # real _sse_seq_assign ignores non-dicts and existing _sse_seq
    with g._STREAM_RING_LOCK:
        old_seq = g._SSE_SEQ[0]
    try:
        q = real_queue.Queue(maxsize=10)
        assert g._stream_put(q, None) is True
        assert g._stream_put(q, {"type": "done", "_sse_seq": 999}) is True
        assert q.get_nowait() is None
        kept = q.get_nowait()
        assert kept == {"type": "done", "_sse_seq": 999}
        with g._STREAM_RING_LOCK:
            assert g._SSE_SEQ[0] == old_seq
    finally:
        with g._STREAM_RING_LOCK:
            g._SSE_SEQ[0] = old_seq


def test_wrapper_propagates_exceptions_from_missing_dependency(monkeypatch):
    def fake_core(harness, q, d):
        raise RuntimeError("core-boom")

    monkeypatch.setattr(g, "_stream_put_core", fake_core)
    with pytest.raises(RuntimeError, match="core-boom"):
        g._stream_put(real_queue.Queue(), {"type": "done"})
