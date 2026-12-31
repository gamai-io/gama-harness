"""Offline characterization tests for gama_live_turns and harness wrappers g._live_*."""
import threading
import types

import pytest

import gama_live_turns as lt
import gama_harness as g


class _Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def time(self):
        return self.t


def _ns(gen_ok=True, reason="", clock=None, reason_max=50):
    clock = clock or _Clock()
    calls = []

    def _gen(sid):
        calls.append(sid)
        return gen_ok(sid) if callable(gen_ok) else gen_ok

    def _reason(sid):
        if isinstance(reason, Exception):
            raise reason
        return reason

    ns = types.SimpleNamespace(
        _LIVE_TURNS={}, _LIVE_LOCK=threading.RLock(), time=clock,
        _turn_gen_ok=_gen, _turn_reason_get=_reason, HIST_REASON_MAX=reason_max,
    )
    ns.gen_calls = calls
    ns.clock = clock
    return ns


# ---------------- live_begin ----------------
def test_begin_with_user():
    ns = _ns()
    lt.live_begin(ns, " s1 ", user="hello")
    r = ns._LIVE_TURNS["s1"]
    assert r["user"] == "hello" and r["partial"] == "" and r["partial_chunks"] == []
    assert r["seq"] == 0 and r["started"] == 1000.0 and r["updated"] == 1000.0
    assert r["phase"] == "thinking" and r["tools"] == [] and r["notes"] == []
    assert r["step"] == 0 and r["max_steps"] == 0 and r["status_text"] == ""


def test_begin_default_user_and_none():
    ns = _ns()
    lt.live_begin(ns, "s")
    assert ns._LIVE_TURNS["s"]["user"] == ""
    lt.live_begin(ns, "s", None)
    assert ns._LIVE_TURNS["s"]["user"] == ""


def test_begin_user_truncated_400():
    ns = _ns()
    lt.live_begin(ns, "s", "x" * 1000)
    assert len(ns._LIVE_TURNS["s"]["user"]) == 400


@pytest.mark.parametrize("sid", ["", "   ", None])
def test_begin_empty_sid_noop(sid):
    ns = _ns()
    lt.live_begin(ns, sid, "u")
    assert ns._LIVE_TURNS == {}


def test_begin_resets_existing():
    ns = _ns()
    lt.live_begin(ns, "s", "a")
    lt.live_append(ns, "s", "text")
    lt.live_begin(ns, "s", "b")
    assert ns._LIVE_TURNS["s"]["user"] == "b" and ns._LIVE_TURNS["s"]["seq"] == 0


def test_begin_prunes_oldest_over_400():
    ns = _ns()
    for i in range(400):
        ns._LIVE_TURNS["k%d" % i] = {"updated": float(i)}
    lt.live_begin(ns, "new", "u")
    # 401 > 400 -> 80 oldest removed
    assert len(ns._LIVE_TURNS) == 321
    assert "new" in ns._LIVE_TURNS
    assert "k0" not in ns._LIVE_TURNS and "k79" not in ns._LIVE_TURNS
    assert "k80" in ns._LIVE_TURNS


def test_begin_exception_swallowed():
    ns = _ns()
    ns._LIVE_LOCK = None  # 'with None' raises
    lt.live_begin(ns, "s", "u")  # no raise


# ---------------- live_append ----------------
def test_append_text():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1005.0
    lt.live_append(ns, "s", "ab")
    lt.live_append(ns, "s", "cd")
    r = ns._LIVE_TURNS["s"]
    assert r["partial_chunks"] == ["ab", "cd"] and r["seq"] == 2 and r["updated"] == 1005.0


def test_append_empty_text_touches_updated_only():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1010.0
    lt.live_append(ns, "s", "")
    lt.live_append(ns, "s", None)
    r = ns._LIVE_TURNS["s"]
    assert r["seq"] == 0 and r["partial_chunks"] == [] and r["updated"] == 1010.0


def test_append_empty_sid_noop():
    ns = _ns()
    lt.live_append(ns, "  ", "x")
    assert ns.gen_calls == []


def test_append_missing_record_noop():
    ns = _ns()
    lt.live_append(ns, "nope", "x")
    assert ns._LIVE_TURNS == {}


def test_append_gen_mismatch_noop():
    ns = _ns(gen_ok=False)
    ns._LIVE_TURNS["s"] = {"partial_chunks": [], "seq": 0, "updated": 1.0}
    lt.live_append(ns, "s", "x")
    assert ns._LIVE_TURNS["s"] == {"partial_chunks": [], "seq": 0, "updated": 1.0}
    assert ns.gen_calls == ["s"]


def test_append_chunks_not_list_rebuilt_from_partial():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"partial": "old", "partial_chunks": None, "seq": 0}
    lt.live_append(ns, "s", "new")
    assert ns._LIVE_TURNS["s"]["partial_chunks"] == ["old", "new"]


def test_append_chunks_not_list_no_partial():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"partial": "", "partial_chunks": "bad"}
    lt.live_append(ns, "s", "n")
    assert ns._LIVE_TURNS["s"]["partial_chunks"] == ["n"]


def test_append_trims_oldest_chunks_over_200k():
    ns = _ns()
    lt.live_begin(ns, "s")
    big = "a" * 150000
    lt.live_append(ns, "s", big)
    lt.live_append(ns, "s", "b" * 150000)
    lt.live_append(ns, "s", "c" * 10)
    ch = ns._LIVE_TURNS["s"]["partial_chunks"]
    assert ch == ["b" * 150000, "c" * 10]
    assert ns._LIVE_TURNS["s"]["seq"] == 3


def test_append_keeps_two_chunks_even_if_huge():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_append(ns, "s", "a" * 300000)
    lt.live_append(ns, "s", "b" * 300000)
    assert len(ns._LIVE_TURNS["s"]["partial_chunks"]) == 2


def test_append_sum_exception_tolerated():
    ns = _ns()

    class _BadChunk(str):
        def __len__(self):
            raise RuntimeError("x")

    ns._LIVE_TURNS["s"] = {"partial_chunks": [_BadChunk("q")], "seq": 0}
    lt.live_append(ns, "s", "z")
    assert ns._LIVE_TURNS["s"]["seq"] == 1


def test_append_gen_exception_swallowed():
    ns = _ns(gen_ok=lambda sid: (_ for _ in ()).throw(RuntimeError("boom")))
    ns._LIVE_TURNS["s"] = {"partial_chunks": [], "seq": 0}
    lt.live_append(ns, "s", "x")
    assert ns._LIVE_TURNS["s"]["seq"] == 0


# ---------------- live_clear ----------------
def test_clear_resets_partial_bumps_seq():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_append(ns, "s", "x")
    ns.clock.t = 1020.0
    lt.live_clear(ns, "s")
    r = ns._LIVE_TURNS["s"]
    assert r["partial"] == "" and r["partial_chunks"] == [] and r["seq"] == 2 and r["updated"] == 1020.0


def test_clear_missing_noop():
    ns = _ns()
    lt.live_clear(ns, "zzz")
    lt.live_clear(ns, None)
    assert ns._LIVE_TURNS == {}


def test_clear_ignores_generation():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_clear(ns, "s")
    assert ns._LIVE_TURNS["s"]["seq"] == 1
    assert ns.gen_calls == []


def test_clear_exception_swallowed():
    ns = _ns()
    ns._LIVE_LOCK = None
    lt.live_clear(ns, "s")


# ---------------- live_get ----------------
def test_get_missing_none():
    ns = _ns()
    assert lt.live_get(ns, "nope") is None
    assert lt.live_get(ns, None) is None


def test_get_non_dict_record_none():
    ns = _ns()
    ns._LIVE_TURNS["s"] = "junk"
    assert lt.live_get(ns, "s") is None


def test_get_active_fields():
    ns = _ns(reason="why")
    lt.live_begin(ns, "s", "q")
    lt.live_append(ns, "s", "ab")
    lt.live_append(ns, "s", "cd")
    lt.live_track_model(ns, "s", "m1")
    lt.live_track_phase(ns, "s", "tools")
    lt.live_track_status(ns, "s", "st", 2, 9)
    ns.clock.t = 1012.34
    out = lt.live_get(ns, "s")
    assert out == {"user": "q", "partial": "abcd", "seq": 2, "started": 1000.0,
                   "notes": [], "tools": [], "phase": "tools", "status": "st",
                   "step": 2, "max_steps": 9, "model": "m1", "elapsed_s": 12.3,
                   "reasoning": "why"}


def test_get_defaults_for_sparse_record():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"updated": 1000.0}
    out = lt.live_get(ns, "s")
    assert out["phase"] == "thinking" and out["partial"] == "" and out["user"] == ""
    assert out["seq"] == 0 and out["model"] == "" and out["status"] == ""
    assert out["started"] == 1000.0  # falls back to time.time()


def test_get_legacy_partial_string():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"updated": 1000.0, "partial": "legacy", "partial_chunks": None}
    assert lt.live_get(ns, "s")["partial"] == "legacy"


def test_get_stale_over_900s_expires():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1000.0 + 901
    assert lt.live_get(ns, "s") is None
    assert "s" not in ns._LIVE_TURNS


def test_get_exactly_900s_still_live():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1900.0
    assert lt.live_get(ns, "s") is not None


def test_get_partial_tail_200000():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"updated": 1000.0, "partial_chunks": ["x" * 250000]}
    assert len(lt.live_get(ns, "s")["partial"]) == 200000


def test_get_tools_notes_tail_limits():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"updated": 1000.0, "tools": list(range(30)), "notes": list(range(40))}
    out = lt.live_get(ns, "s")
    assert out["tools"] == list(range(10, 30)) and out["notes"] == list(range(16, 40))


def test_get_returns_copies_of_lists():
    ns = _ns()
    ns._LIVE_TURNS["s"] = {"updated": 1000.0, "tools": [1]}
    out = lt.live_get(ns, "s")
    out["tools"].append(2)
    assert ns._LIVE_TURNS["s"]["tools"] == [1]


def test_get_reason_truncated_by_hist_reason_max():
    ns = _ns(reason="r" * 100, reason_max=10)
    lt.live_begin(ns, "s")
    assert lt.live_get(ns, "s")["reasoning"] == "r" * 10


def test_get_reason_exception_gives_empty():
    ns = _ns(reason=RuntimeError("x"))
    lt.live_begin(ns, "s")
    assert lt.live_get(ns, "s")["reasoning"] == ""


def test_get_outer_exception_returns_none():
    ns = _ns()
    ns._LIVE_LOCK = None
    assert lt.live_get(ns, "s") is None


# ---------------- track_model / phase / status ----------------
def test_track_model_sets_and_truncates():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1001.0
    lt.live_track_model(ns, "s", "m" * 300)
    r = ns._LIVE_TURNS["s"]
    assert r["model"] == "m" * 120 and r["updated"] == 1001.0


def test_track_model_empty_model_noop():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_model(ns, "s", "")
    assert "model" not in ns._LIVE_TURNS["s"]


def test_track_model_gen_mismatch_noop():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_track_model(ns, "s", "m")
    assert "model" not in ns._LIVE_TURNS["s"]


def test_track_model_missing_record_noop():
    ns = _ns()
    lt.live_track_model(ns, "x", "m")
    assert ns._LIVE_TURNS == {}


def test_track_model_empty_sid_skips_gen_check():
    ns = _ns(gen_ok=False)
    lt.live_track_model(ns, "", "m")
    assert ns.gen_calls == []


def test_track_phase_sets_truncates():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_phase(ns, "s", "p" * 100)
    assert ns._LIVE_TURNS["s"]["phase"] == "p" * 32


def test_track_phase_empty_noop():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_phase(ns, "s", "")
    assert ns._LIVE_TURNS["s"]["phase"] == "thinking"


def test_track_phase_gen_mismatch_noop():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_track_phase(ns, "s", "x")
    assert ns._LIVE_TURNS["s"]["phase"] == "thinking"


def test_track_status_step_max_steps():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_status(ns, "s", "running", 3, 10)
    r = ns._LIVE_TURNS["s"]
    assert r["status_text"] == "running" and r["step"] == 3 and r["max_steps"] == 10


def test_track_status_zero_keeps_previous_steps():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_status(ns, "s", "a", 3, 10)
    lt.live_track_status(ns, "s", "b")
    r = ns._LIVE_TURNS["s"]
    assert r["status_text"] == "b" and r["step"] == 3 and r["max_steps"] == 10


def test_track_status_text_truncated_and_none():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_status(ns, "s", "t" * 500)
    assert len(ns._LIVE_TURNS["s"]["status_text"]) == 200
    lt.live_track_status(ns, "s", None)
    assert ns._LIVE_TURNS["s"]["status_text"] == ""


def test_track_status_gen_mismatch_noop():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_track_status(ns, "s", "x", 1, 2)
    assert ns._LIVE_TURNS["s"]["status_text"] == "" and ns._LIVE_TURNS["s"]["step"] == 0


def test_track_status_bad_step_swallowed():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_status(ns, "s", "x", "notint", 5)  # int() raises -> swallowed
    assert ns._LIVE_TURNS["s"]["max_steps"] == 0


# ---------------- track_tool_call ----------------
def test_tool_call_args_preview_tid():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1003.0
    lt.live_track_tool_call(ns, "s", "bash", {"cmd": "ls"}, "pv", "t1")
    rec = ns._LIVE_TURNS["s"]["tools"][0]
    assert rec == {"tool": "bash", "args": {"cmd": "ls"}, "preview": "pv", "ts": 1003.0, "id": "t1"}


def test_tool_call_defaults_no_id():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_call(ns, "s", "")
    rec = ns._LIVE_TURNS["s"]["tools"][0]
    assert rec["tool"] == "tool" and rec["args"] == {"_": ""} and rec["preview"] == "" and "id" not in rec


def test_tool_call_non_dict_args_stringified_truncated():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_call(ns, "s", "n" * 200, "a" * 500, "p" * 500)
    rec = ns._LIVE_TURNS["s"]["tools"][0]
    assert len(rec["tool"]) == 80 and rec["args"] == {"_": "a" * 200} and len(rec["preview"]) == 200


def test_tool_call_caps_40():
    ns = _ns()
    lt.live_begin(ns, "s")
    for i in range(45):
        lt.live_track_tool_call(ns, "s", "t%d" % i)
    arr = ns._LIVE_TURNS["s"]["tools"]
    assert len(arr) == 40 and arr[0]["tool"] == "t5" and arr[-1]["tool"] == "t44"


def test_tool_call_tools_not_list_reset():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns._LIVE_TURNS["s"]["tools"] = "bad"
    lt.live_track_tool_call(ns, "s", "x")
    assert len(ns._LIVE_TURNS["s"]["tools"]) == 1


def test_tool_call_gen_mismatch_and_missing_noop():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_track_tool_call(ns, "s", "x")
    assert ns._LIVE_TURNS["s"]["tools"] == []
    ns2 = _ns()
    lt.live_track_tool_call(ns2, "none", "x")
    assert ns2._LIVE_TURNS == {}


# ---------------- track_tool_result ----------------
def test_tool_result_matches_by_tid():
    ns = _ns()
    lt.live_begin(ns, "s")
    # use different tool names so the name-fallback does not shadow the tid match
    lt.live_track_tool_call(ns, "s", "bash", {}, "", "a")
    lt.live_track_tool_call(ns, "s", "other", {}, "", "b")
    lt.live_track_tool_result(ns, "s", "bash", True, 12, "out", "a")
    t = ns._LIVE_TURNS["s"]["tools"]
    assert t[0]["ok"] is True and t[0]["ms"] == 12 and t[0]["text"] == "out"
    assert "ok" not in t[1]


def test_tool_result_matches_latest_open_by_name():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_call(ns, "s", "bash")
    lt.live_track_tool_call(ns, "s", "bash")
    lt.live_track_tool_result(ns, "s", "bash", False, 5, "err")
    t = ns._LIVE_TURNS["s"]["tools"]
    assert "ok" not in t[0] and t[1]["ok"] is False and t[1]["ms"] == 5
    lt.live_track_tool_result(ns, "s", "bash", True, 6, "ok2")
    assert t[0]["ok"] is True and t[0]["text"] == "ok2"


def test_tool_result_without_call_creates_record():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns.clock.t = 1050.0
    lt.live_track_tool_result(ns, "s", "x", 1, None, None, "tid9")
    t = ns._LIVE_TURNS["s"]["tools"]
    assert len(t) == 1
    assert t[0] == {"tool": "x", "args": {}, "preview": "", "ts": 1050.0,
                    "ok": True, "ms": 0, "text": "", "id": "tid9"}


def test_tool_result_text_truncated_600():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_result(ns, "s", "x", True, 1, "z" * 1000)
    assert len(ns._LIVE_TURNS["s"]["tools"][0]["text"]) == 600


def test_tool_result_empty_name_defaults_tool():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_result(ns, "s", "", True, 1, "t")
    assert ns._LIVE_TURNS["s"]["tools"][0]["tool"] == "tool"


def test_tool_result_skips_non_dict_entries():
    ns = _ns()
    lt.live_begin(ns, "s")
    ns._LIVE_TURNS["s"]["tools"] = ["junk", {"tool": "x", "args": {}}]
    lt.live_track_tool_result(ns, "s", "x", True, 1, "t")
    assert ns._LIVE_TURNS["s"]["tools"][1]["ok"] is True


def test_tool_result_caps_40():
    ns = _ns()
    lt.live_begin(ns, "s")
    for i in range(45):
        lt.live_track_tool_result(ns, "s", "n%d" % i, True, 1, "")
    assert len(ns._LIVE_TURNS["s"]["tools"]) == 40


def test_tool_result_gen_mismatch_missing_noop():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_track_tool_result(ns, "s", "x", True, 1, "t")
    assert ns._LIVE_TURNS["s"]["tools"] == []
    ns2 = _ns()
    lt.live_track_tool_result(ns2, "none", "x", True, 1, "t")
    assert ns2._LIVE_TURNS == {}


def test_tool_result_bad_ms_swallowed():
    ns = _ns()
    lt.live_begin(ns, "s")
    lt.live_track_tool_result(ns, "s", "x", True, "abc", "t")  # int('abc') raises


# ---------------- live_end ----------------
def test_end_removes_record():
    ns = _ns()
    lt.live_begin(ns, " s ")
    lt.live_end(ns, "s")
    assert ns._LIVE_TURNS == {}
    assert lt.live_get(ns, "s") is None


def test_end_missing_and_none_noop():
    ns = _ns()
    lt.live_end(ns, "x")
    lt.live_end(ns, None)


def test_end_ignores_generation():
    ns = _ns(gen_ok=False)
    lt.live_begin(ns, "s")
    lt.live_end(ns, "s")
    assert ns._LIVE_TURNS == {} and ns.gen_calls == []


def test_end_exception_swallowed():
    ns = _ns()
    ns._LIVE_LOCK = None
    lt.live_end(ns, "s")


# ---------------- harness wrappers ----------------
@pytest.fixture
def spy(monkeypatch):
    calls = []

    def mk(name):
        def _f(*a, **k):
            calls.append((name, a, k))
            return "R-" + name
        return _f

    for n in ("begin", "append", "clear", "get", "track_model", "track_phase",
              "track_status", "track_tool_call", "track_tool_result", "end"):
        monkeypatch.setattr(g, "_live_%s_core" % n, mk(n))
    return calls


def test_wrapper_begin_forwards_default_user(spy):
    assert g._live_begin("s") == "R-begin"
    assert spy[-1] == ("begin", (g, "s"), {"user": ""})
    g._live_begin("s", "u")
    assert spy[-1][2] == {"user": "u"}


def test_wrapper_append(spy):
    assert g._live_append("s", "t") == "R-append"
    assert spy[-1] == ("append", (g, "s", "t"), {})


def test_wrapper_clear_get_end(spy):
    assert g._live_clear("s") == "R-clear"
    assert spy[-1] == ("clear", (g, "s"), {})
    assert g._live_get("s") == "R-get"
    assert spy[-1] == ("get", (g, "s"), {})
    assert g._live_end("s") == "R-end"
    assert spy[-1] == ("end", (g, "s"), {})


def test_wrapper_track_model_phase(spy):
    g._live_track_model("s", "m")
    assert spy[-1] == ("track_model", (g, "s", "m"), {})
    g._live_track_phase("s", "p")
    assert spy[-1] == ("track_phase", (g, "s", "p"), {})


def test_wrapper_track_status_defaults(spy):
    g._live_track_status("s", "t")
    assert spy[-1] == ("track_status", (g, "s", "t"), {"step": 0, "max_steps": 0})
    g._live_track_status("s", "t", 2, 7)
    assert spy[-1][2] == {"step": 2, "max_steps": 7}


def test_wrapper_track_tool_call_defaults(spy):
    g._live_track_tool_call("s", "n")
    assert spy[-1] == ("track_tool_call", (g, "s", "n"), {"args": None, "preview": "", "tid": ""})
    g._live_track_tool_call("s", "n", {"a": 1}, "pv", "t")
    assert spy[-1][2] == {"args": {"a": 1}, "preview": "pv", "tid": "t"}


def test_wrapper_track_tool_result_defaults(spy):
    g._live_track_tool_result("s", "n", True, 5, "x")
    assert spy[-1] == ("track_tool_result", (g, "s", "n", True, 5, "x"), {"tid": ""})
    g._live_track_tool_result("s", "n", False, 1, "y", tid="t")
    assert spy[-1][2] == {"tid": "t"}


def test_wrapper_live_state_roundtrip(monkeypatch):
    """Wrappers against the real harness module with swapped state seams."""
    ns = _ns(reason="rr")
    for k in ("_LIVE_TURNS", "_LIVE_LOCK", "_turn_gen_ok", "_turn_reason_get", "HIST_REASON_MAX"):
        monkeypatch.setattr(g, k, getattr(ns, k))
    clock = _Clock(5000.0)
    monkeypatch.setattr(g, "time", clock)
    g._live_begin("w1", "hi")
    g._live_append("w1", "abc")
    g._live_track_model("w1", "mod")
    g._live_track_phase("w1", "act")
    g._live_track_status("w1", "st", 1, 4)
    g._live_track_tool_call("w1", "bash", {"c": 1}, "pv", "t1")
    g._live_track_tool_result("w1", "bash", True, 9, "done", "t1")
    out = g._live_get("w1")
    assert out["user"] == "hi" and out["partial"] == "abc" and out["model"] == "mod"
    assert out["phase"] == "act" and out["step"] == 1 and out["max_steps"] == 4
    assert out["tools"][0]["ok"] is True and out["tools"][0]["ms"] == 9
    assert out["reasoning"] == "rr"
    g._live_clear("w1")
    assert g._live_get("w1")["partial"] == ""
    g._live_end("w1")
    assert g._live_get("w1") is None


def test_wrapper_generation_mismatch_noop(monkeypatch):
    ns = _ns(gen_ok=False)
    for k in ("_LIVE_TURNS", "_LIVE_LOCK", "_turn_gen_ok", "_turn_reason_get", "HIST_REASON_MAX"):
        monkeypatch.setattr(g, k, getattr(ns, k))
    g._live_begin("w2", "u")
    g._live_append("w2", "x")
    g._live_track_model("w2", "m")
    assert g._live_get("w2")["partial"] == "" and g._live_get("w2")["model"] == ""
