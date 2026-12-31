"""Offline characterization tests for gama_emit_event.emit_event and harness wrapper g.emit_event."""
import contextvars
import sys
import threading
import types

import gama_emit_event as ee
import gama_harness as g


def _make(**over):
    calls = {k: [] for k in (
        "evlog", "live_append", "live_clear", "ring", "seq", "stream_event", "put",
        "mark", "reset", "reason", "stop_get", "gen_ok")}
    h = types.SimpleNamespace()
    h._CUR_SID = threading.local()
    h._CUR_SID_V = contextvars.ContextVar("sid_v_test", default=None)
    h._STREAMED_FLAG = threading.local()
    h._STREAM_LOCK = threading.Lock()
    h._STREAM_SID_MAP = {}
    h._STREAM_SUBS = []
    h.stop = set()
    h.stale = set()
    h._evlog_append = lambda sid, d: calls["evlog"].append((sid, d))
    h._live_append = lambda sid, t: calls["live_append"].append((sid, t))
    h._live_clear = lambda sid: calls["live_clear"].append(sid)
    h._sse_ring_add = lambda sid, ev: calls["ring"].append((sid, ev))
    h._sse_seq_assign = lambda d: calls["seq"].append(d)
    h._stop_flag_get = lambda sid: (calls["stop_get"].append(sid), sid in h.stop)[1]
    h._stream_event = lambda d, sid: (calls["stream_event"].append((d, sid)), {"ev": d, "sid": sid})[1]
    h._stream_put = lambda q, d: calls["put"].append((q, d))
    h._streamed_sid_mark = lambda sid: calls["mark"].append(sid)
    h._streamed_sid_reset = lambda sid: calls["reset"].append(sid)
    h._turn_gen_ok = lambda sid: (calls["gen_ok"].append(sid), sid not in h.stale)[1]
    h._turn_reason_append = lambda sid, t: calls["reason"].append((sid, t))
    for k, v in over.items():
        setattr(h, k, v)
    return h, calls


def test_non_dict_returns_none_and_noop():
    h, c = _make()
    for bad in (None, "x", 5, [1], ("a",)):
        assert ee.emit_event(h, bad) is None
    assert all(v == [] for v in c.values())
    assert not hasattr(h._STREAMED_FLAG, "on")


def test_returns_none_normal():
    h, c = _make()
    assert ee.emit_event(h, {"type": "x", "sid": "s"}) is None


def test_gama_text_sets_streamed_flag_only_with_text():
    h, c = _make()
    ee.emit_event(h, {"type": "gama_text", "text": "", "sid": "s"})
    assert not hasattr(h._STREAMED_FLAG, "on")
    ee.emit_event(h, {"type": "gama_text", "text": "hi", "sid": "s"})
    assert h._STREAMED_FLAG.on is True


def test_other_type_does_not_set_flag():
    h, c = _make()
    ee.emit_event(h, {"type": "gama", "text": "hi", "sid": "s"})
    assert not hasattr(h._STREAMED_FLAG, "on")


def test_sid_from_thread_local_added_without_mutating_input():
    h, c = _make()
    h._CUR_SID.v = "S1"
    d = {"type": "phase"}
    ee.emit_event(h, d)
    assert "sid" not in d
    assert c["evlog"] == [("S1", {"type": "phase", "sid": "S1"})]


def test_sid_from_contextvar_fallback():
    h, c = _make()
    tok = h._CUR_SID_V.set("CV")
    try:
        ee.emit_event(h, {"type": "phase"})
    finally:
        h._CUR_SID_V.reset(tok)
    assert c["evlog"][0][0] == "CV"
    assert c["evlog"][0][1]["sid"] == "CV"


def test_thread_local_wins_over_contextvar():
    h, c = _make()
    h._CUR_SID.v = "TL"
    h._CUR_SID_V.set("CV")
    ee.emit_event(h, {"type": "phase"})
    assert c["evlog"][0][0] == "TL"


def test_contextvar_error_swallowed():
    class Bad:
        def get(self):
            raise RuntimeError("boom")
    h, c = _make(_CUR_SID_V=Bad())
    ee.emit_event(h, {"type": "gama", "text": "t", "sid": "S"})
    assert c["evlog"][0][0] == "S"


def test_explicit_sid_not_overridden():
    h, c = _make()
    h._CUR_SID.v = "TL"
    ee.emit_event(h, {"type": "phase", "sid": "EX"})
    assert c["evlog"][0][0] == "EX"


def test_streamed_mark_on_gama_text_with_sid():
    h, c = _make()
    h._CUR_SID.v = "S"
    ee.emit_event(h, {"type": "gama_text", "text": "x"})
    assert c["mark"] == ["S"]
    ee.emit_event(h, {"type": "gama_text", "text": ""})
    assert c["mark"] == ["S"]
    ee.emit_event(h, {"type": "phase"})
    assert c["mark"] == ["S"]


def test_mark_not_called_when_only_explicit_sid():
    h, c = _make()
    ee.emit_event(h, {"type": "gama_text", "text": "x", "sid": "E"})
    assert c["mark"] == []


def test_mark_error_swallowed_and_flow_continues():
    def boom(sid):
        raise RuntimeError("x")
    h, c = _make(_streamed_sid_mark=boom)
    h._CUR_SID.v = "S"
    ee.emit_event(h, {"type": "gama_text", "text": "x"})
    assert c["evlog"]  # sid was still tagged? mark raised after d replaced
    assert c["live_append"] == [("S", "x")]


def test_stale_turn_gen_drops_everything():
    h, c = _make()
    h.stale.add("S")
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "gama_text", "text": "x", "sid": "S"})
    assert c["gen_ok"] == ["S"]
    for k in ("evlog", "live_append", "ring", "seq", "put", "stop_get"):
        assert c[k] == []


def test_no_sid_skips_gen_and_stop_checks():
    h, c = _make()
    ee.emit_event(h, {"type": "phase"})
    assert c["gen_ok"] == [] and c["stop_get"] == []


def test_stop_flag_drops_normal_events():
    h, c = _make()
    h.stop.add("S")
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert c["stop_get"] == ["S"]
    assert c["evlog"] == [] and c["put"] == []


def test_stop_flag_lets_exempt_types_through():
    h, c = _make()
    h.stop.add("S")
    for t in ("gama_stop", "phase", "done", "error"):
        ee.emit_event(h, {"type": t, "sid": "S"})
    assert c["stop_get"] == []
    assert [x[1]["type"] for x in c["evlog"]] == ["gama_stop", "phase", "done", "error"]


def test_gama_reset_resets_and_clears_live():
    h, c = _make()
    ee.emit_event(h, {"type": "gama_reset", "sid": "S"})
    assert c["reset"] == ["S"]
    assert c["live_clear"] == ["S"]
    assert c["live_append"] == []


def test_gama_reset_blocked_by_stop_flag():
    h, c = _make()
    h.stop.add("S")
    ee.emit_event(h, {"type": "gama_reset", "sid": "S"})
    assert c["reset"] == [] and c["live_clear"] == []


def test_reset_error_swallowed():
    def boom(sid):
        raise RuntimeError
    h, c = _make(_streamed_sid_reset=boom)
    ee.emit_event(h, {"type": "gama_reset", "sid": "S"})
    assert c["live_clear"] == ["S"]
    assert c["evlog"]


def test_gen_ok_error_swallowed_event_still_flows():
    def boom(sid):
        raise RuntimeError
    h, c = _make(_turn_gen_ok=boom)
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert c["evlog"]


def test_live_append_text():
    h, c = _make()
    ee.emit_event(h, {"type": "gama_text", "text": "abc", "sid": "S"})
    assert c["live_append"] == [("S", "abc")]


def test_live_append_none_text_becomes_empty():
    h, c = _make()
    ee.emit_event(h, {"type": "gama_text", "text": None, "sid": "S"})
    assert c["live_append"] == [("S", "")]


def test_reason_types_append_only_with_text():
    h, c = _make()
    for t in ("gama_reason", "reason", "reasoning", "thinking", "reason_delta"):
        ee.emit_event(h, {"type": t, "text": "r-" + t, "sid": "S"})
    assert [x[1] for x in c["reason"]] == ["r-gama_reason", "r-reason", "r-reasoning", "r-thinking", "r-reason_delta"]
    n = len(c["reason"])
    ee.emit_event(h, {"type": "thinking", "text": "", "sid": "S"})
    ee.emit_event(h, {"type": "thinking", "sid": "S"})
    assert len(c["reason"]) == n


def test_live_and_reason_errors_swallowed():
    def boom(*a):
        raise RuntimeError
    h, c = _make(_live_append=boom, _turn_reason_append=boom)
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "gama_text", "text": "x", "sid": "S"})
    ee.emit_event(h, {"type": "reason", "text": "x", "sid": "S"})
    assert len(c["put"]) == 2


def test_no_sid_prose_types_dropped():
    h, c = _make()
    h._STREAM_SUBS.append("q")
    for t in ("gama_text", "gama", "delta", "prose"):
        ee.emit_event(h, {"type": t, "text": "x"})
    assert c["evlog"] == [] and c["put"] == [] and c["seq"] == []


def test_no_sid_other_types_still_routed():
    h, c = _make()
    h._STREAM_SUBS.append("q")
    d = {"type": "tool"}
    ee.emit_event(h, d)
    assert c["evlog"] == []
    assert c["ring"] == []
    assert c["seq"] == [d]
    assert c["put"] == [("q", d)]


def test_evlog_error_swallowed():
    def boom(*a):
        raise RuntimeError
    h, c = _make(_evlog_append=boom)
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert len(c["put"]) == 1


def test_seq_and_ring():
    h, c = _make()
    d = {"type": "tool", "sid": "S"}
    ee.emit_event(h, d)
    assert c["seq"] == [d]
    assert c["stream_event"] == [(d, "S")]
    assert c["ring"] == [("S", {"ev": d, "sid": "S"})]


def test_ring_skipped_when_stream_event_none():
    h, c = _make(_stream_event=lambda d, s: None)
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert c["ring"] == []
    assert len(c["seq"]) == 1


def test_seq_error_swallowed_ring_skipped():
    def boom(d):
        raise RuntimeError
    h, c = _make(_sse_seq_assign=boom)
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert c["ring"] == []
    assert len(c["put"]) == 1


def test_ring_error_swallowed():
    def boom(*a):
        raise RuntimeError
    h, c = _make(_sse_ring_add=boom)
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert len(c["put"]) == 1


def test_stream_routing_sid_filter():
    h, c = _make()
    h._STREAM_SUBS.extend(["qa", "qb", "qc", "qd"])
    h._STREAM_SID_MAP.update({"qa": "S", "qb": "OTHER", "qc": ""})
    d = {"type": "tool", "sid": "S"}
    ee.emit_event(h, d)
    assert [q for q, _ in c["put"]] == ["qa", "qc", "qd"]
    assert all(x is d for _, x in c["put"])


def test_stream_routing_no_event_sid_goes_to_all():
    h, c = _make()
    h._STREAM_SUBS.extend(["qa", "qb"])
    h._STREAM_SID_MAP.update({"qa": "S", "qb": "T"})
    ee.emit_event(h, {"type": "tool"})
    assert [q for q, _ in c["put"]] == ["qa", "qb"]


def test_stream_put_gets_tagged_copy():
    h, c = _make()
    h._CUR_SID.v = "S"
    h._STREAM_SUBS.append("q")
    orig = {"type": "tool"}
    ee.emit_event(h, orig)
    assert c["put"][0][1] == {"type": "tool", "sid": "S"}
    assert c["put"][0][1] is not orig


def test_no_subs_no_put():
    h, c = _make()
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert c["put"] == []
    assert len(c["evlog"]) == 1


def test_sid_map_error_falls_back_to_unfiltered():
    class BadMap:
        def get(self, k):
            raise RuntimeError
    h, c = _make(_STREAM_SID_MAP=BadMap())
    h._STREAM_SUBS.extend(["qa", "qb"])
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert [q for q, _ in c["put"]] == ["qa", "qb"]


def test_stream_put_error_propagates():
    # _stream_put is not wrapped in try/except in the module
    def boom(q, d):
        raise RuntimeError("put")
    h, c = _make(_stream_put=boom)
    h._STREAM_SUBS.append("q")
    try:
        ee.emit_event(h, {"type": "tool", "sid": "S"})
    except RuntimeError as e:
        assert str(e) == "put"
    else:
        raise AssertionError("expected RuntimeError")


def test_subs_snapshot_taken_under_lock():
    seen = []

    class Lock:
        def __enter__(self):
            seen.append("enter")

        def __exit__(self, *a):
            seen.append("exit")
    h, c = _make(_STREAM_LOCK=Lock())
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, {"type": "tool", "sid": "S"})
    assert seen == ["enter", "exit"]


def test_live_mutation_between_calls_seen():
    h, c = _make()
    d = {"type": "tool", "sid": "S"}
    ee.emit_event(h, d)
    assert c["put"] == []
    h._STREAM_SUBS.append("q")
    ee.emit_event(h, d)
    assert c["put"] == [("q", d)]
    h._STREAM_SUBS.clear()
    ee.emit_event(h, d)
    assert len(c["put"]) == 1


def test_non_string_type_and_sid_coerced():
    h, c = _make()
    ee.emit_event(h, {"type": 5, "sid": 7})
    assert c["gen_ok"] == ["7"]
    assert c["evlog"][0][0] == "7"


def test_wrapper_forwards_harness_module_and_dict(monkeypatch):
    got = []
    monkeypatch.setattr(g, "emit_event_core", lambda h, d: (got.append((h, d)), "RET")[1])
    d = {"type": "x"}
    assert g.emit_event(d) == "RET"
    assert got == [(sys.modules[g.__name__], d)]
    assert got[0][1] is d


def test_wrapper_core_is_module_function():
    assert g.emit_event_core is ee.emit_event


def test_harness_has_all_18_deps():
    for n in ("_CUR_SID", "_CUR_SID_V", "_STREAMED_FLAG", "_STREAM_LOCK", "_STREAM_SID_MAP",
              "_STREAM_SUBS", "_evlog_append", "_live_append", "_live_clear", "_sse_ring_add",
              "_sse_seq_assign", "_stop_flag_get", "_stream_event", "_stream_put",
              "_streamed_sid_mark", "_streamed_sid_reset", "_turn_gen_ok", "_turn_reason_append"):
        assert hasattr(g, n), n
