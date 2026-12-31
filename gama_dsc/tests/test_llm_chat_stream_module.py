"""Offline characterization tests for gama_llm_chat_stream.llm_chat_stream and harness wrapper."""
import sys
import types

import pytest

import gama_llm_chat_stream as mod
import gama_harness as g


def make_harness(core_results=None, ovr=None, ovr_exc=None, canon="canon-model", canon_exc=None,
                 state=None, fb_target="fb-model", should=False, should_exc=False,
                 set_exc=False, emit=None, core_exc=None, reason="why"):
    """core_results: list of results returned by successive core calls (last repeats)."""
    h = types.SimpleNamespace()
    h.logs = []
    h.calls = []
    h.sets = []
    h.marks = []
    h.should_calls = []
    results = list(core_results if core_results is not None else [{"ok": True, "text": "x"}])

    def core(messages, **kw):
        h.calls.append((messages, kw))
        if core_exc:
            raise core_exc
        if emit:
            for e in emit:
                kw["on_content"](e)
            kw["on_reason"]("r1")
        i = min(len(h.calls) - 1, len(results) - 1)
        return results[i]

    def ovr_get():
        if ovr_exc:
            raise ovr_exc
        return ovr

    def canon_f():
        if canon_exc:
            raise canon_exc
        return canon

    def should_f(res, eff, o):
        h.should_calls.append((res, eff, o))
        if should_exc:
            raise RuntimeError("should boom")
        return should

    def set_f(m):
        if set_exc:
            raise RuntimeError("set boom")
        h.sets.append(m)

    h._llm_chat_stream_core = core
    h._model_canonical = canon_f
    h._model_fail_reason = lambda r: reason
    h._model_fallback_mark = lambda a, b: h.marks.append((a, b))
    h._model_fallback_state = lambda: state
    h._model_fallback_target = lambda: fb_target
    h._model_override_get = ovr_get
    h._model_override_set = set_f
    h._model_should_fallback = should_f
    h.log = h.logs.append
    return h


def run(h, msgs=None, **kw):
    return mod.llm_chat_stream(h, [{"role": "user", "content": "hi"}] if msgs is None else msgs, **kw)


def test_basic_call_args_and_result_shape():
    h = make_harness()
    msgs = [{"role": "user", "content": "hi"}]
    res = mod.llm_chat_stream(h, msgs, tools=[1], tool_choice="auto", model="m1",
                              timeout=7, temperature=0.2, seed=3)
    assert res == {"ok": True, "text": "x"}
    assert len(h.calls) == 1
    m, kw = h.calls[0]
    assert m is msgs
    assert kw["tools"] == [1] and kw["tool_choice"] == "auto"
    assert kw["model"] == "m1" and kw["timeout"] == 7
    assert kw["temperature"] == 0.2 and kw["seed"] == 3
    assert callable(kw["on_content"]) and callable(kw["on_reason"])
    assert h.logs == []


def test_defaults_timeout_65_and_canonical_model():
    h = make_harness(canon="canon")
    run(h)
    kw = h.calls[0][1]
    assert kw["timeout"] == 65
    assert kw["model"] == "canon"
    assert kw["tools"] is None and kw["tool_choice"] is None
    assert kw["temperature"] is None and kw["seed"] is None


def test_override_beats_model_arg():
    h = make_harness(ovr="ovr-model")
    run(h, model="arg-model")
    assert h.calls[0][1]["model"] == "ovr-model"


def test_override_get_exception_uses_model_arg():
    h = make_harness(ovr_exc=RuntimeError("x"))
    run(h, model="arg-model")
    assert h.calls[0][1]["model"] == "arg-model"
    assert h.should_calls == [] or h.should_calls[0][2] is None


def test_canonical_exception_gives_empty_model():
    h = make_harness(canon_exc=RuntimeError("x"))
    run(h)
    assert h.calls[0][1]["model"] == ""


def test_canonical_none_gives_empty_model():
    h = make_harness(canon=None)
    run(h)
    assert h.calls[0][1]["model"] == ""


def test_empty_none_messages_forwarded():
    for m in (None, []):
        h = make_harness()
        res = mod.llm_chat_stream(h, m)
        assert res["ok"]
        assert h.calls[0][0] is m


def test_streaming_callbacks_forwarded_and_counted():
    h = make_harness(emit=["a", "b"])
    got, reasons = [], []
    run(h, on_content=got.append, on_reason=reasons.append)
    assert got == ["a", "b"]
    assert reasons == ["r1"]


def test_callbacks_exceptions_swallowed():
    h = make_harness(emit=["a"])

    def bad(x):
        raise ValueError("boom")

    res = run(h, on_content=bad, on_reason=bad)
    assert res["ok"]


def test_callbacks_none_ok():
    h = make_harness(emit=["a", "b"])
    assert run(h)["ok"]


def test_steer_interrupt_and_stopped_returned_immediately():
    for r in ({"steer_interrupt": True, "ok": False}, {"stopped": True}):
        h = make_harness(core_results=[r], should=True)
        assert run(h) is r
        assert h.should_calls == []
        assert len(h.calls) == 1


def test_annotate_from_fallback_state_success():
    st = {"from": "bad", "to": "good"}
    h = make_harness(state=st, core_results=[{"ok": True, "via": "v"}])
    res = run(h, model="bad")
    assert h.calls[0][1]["model"] == "good"
    assert res["fallback_from"] == "bad"
    assert res["model"] == "v"
    assert h.should_calls == []


def test_annotate_uses_target_when_no_to_and_model_default():
    st = {"from": "bad"}
    h = make_harness(state=st, fb_target="tgt", core_results=[{"ok": True}])
    res = run(h, model="bad")
    assert h.calls[0][1]["model"] == "tgt"
    assert res["model"] == "tgt"


def test_annotate_keeps_existing_model_and_fallback_from():
    st = {"from": "bad", "to": "good"}
    h = make_harness(state=st, core_results=[{"ok": True, "model": "mm", "fallback_from": "zz"}])
    res = run(h, model="bad")
    assert res["model"] == "mm" and res["fallback_from"] == "zz"


def test_state_from_mismatch_no_annotate():
    st = {"from": "other", "to": "good"}
    h = make_harness(state=st, core_results=[{"ok": True}])
    res = run(h, model="bad")
    assert h.calls[0][1]["model"] == "bad"
    assert "fallback_from" not in res


def test_state_annotate_but_failure_goes_to_should_fallback():
    st = {"from": "bad", "to": "good"}
    h = make_harness(state=st, core_results=[{"ok": False}], should=False)
    res = run(h, model="bad")
    assert res == {"ok": False}
    assert h.should_calls[0][1] == "bad"


def test_no_fallback_when_should_false():
    r = {"ok": False, "error": "e"}
    h = make_harness(core_results=[r], should=False)
    assert run(h, model="m") is r
    assert len(h.calls) == 1
    assert h.should_calls == [(r, "m", None)]
    assert h.logs == []


def test_fallback_success_flow():
    h = make_harness(core_results=[{"ok": False}, {"ok": True, "via": "viaX"}],
                     should=True, fb_target="fb", reason="rsn")
    res = run(h, model="m", tools=[1], temperature=0.5, seed=9, timeout=12)
    assert len(h.calls) == 2
    kw2 = h.calls[1][1]
    assert kw2["model"] == "fb" and kw2["timeout"] == 12
    assert kw2["tools"] == [1] and kw2["temperature"] == 0.5 and kw2["seed"] == 9
    assert res["fallback_from"] == "m"
    assert res["model"] == "viaX"
    assert h.sets == ["fb"]
    assert h.marks == [("m", "viaX")]
    assert h.logs[0] == "MODEL_FALLBACK: m -> fb (rsn)"
    assert h.logs[1] == "MODEL_FALLBACK: ok via=viaX"


def test_fallback_success_model_default_to_fb():
    h = make_harness(core_results=[{"ok": False}, {"ok": True}], should=True, fb_target="fb")
    res = run(h, model="m")
    assert res["model"] == "fb"
    assert h.logs[-1] == "MODEL_FALLBACK: ok via=fb"


def test_fallback_uses_override_as_eff_when_no_model():
    h = make_harness(core_results=[{"ok": False}, {"ok": True}], should=True, ovr="ovr")
    res = run(h)
    assert res["fallback_from"] == "ovr"
    assert h.should_calls[0][1:] == ("ovr", "ovr")


def test_fallback_set_exception_swallowed_still_returns():
    h = make_harness(core_results=[{"ok": False}, {"ok": True, "via": "v"}],
                     should=True, set_exc=True)
    res = run(h, model="m")
    assert res["ok"] and res["fallback_from"] == "m"
    assert h.marks == []
    assert h.logs[-1].startswith("MODEL_FALLBACK: ok via=")


def test_fallback_fail_returns_original_and_logs():
    first = {"ok": False, "error": "a"}
    h = make_harness(core_results=[first, {"ok": False, "error": "b"}],
                     should=True, fb_target="fb", reason="rr")
    res = run(h, model="m")
    assert res is first
    assert h.sets == [] and h.marks == []
    assert h.logs[-1] == "MODEL_FALLBACK_FAIL: m -> fb (rr)"


def test_fallback_second_result_non_dict_is_failure():
    first = {"ok": False}
    h = make_harness(core_results=[first, None], should=True)
    assert run(h, model="m") is first
    assert h.logs[-1].startswith("MODEL_FALLBACK_FAIL")


def test_no_retry_after_partial_stream():
    first = {"ok": False}
    h = make_harness(core_results=[first], should=True, emit=["d1", "d2"])
    res = run(h, model="m")
    assert res is first
    assert len(h.calls) == 1
    assert h.logs == ["MODEL_FALLBACK_SKIP: djelimican stream (2 delta) -> bez duplog retry"]


def test_second_call_emissions_do_not_matter_when_first_empty():
    h = make_harness(core_results=[{"ok": False}, {"ok": True}], should=True)
    assert run(h, model="m")["ok"]


def test_should_fallback_exception_returns_result():
    r = {"ok": False}
    h = make_harness(core_results=[r], should_exc=True)
    assert run(h, model="m") is r
    assert len(h.calls) == 1


def test_log_truncation_of_long_names_and_reason():
    long = "x" * 200
    h = make_harness(core_results=[{"ok": False}, {"ok": False}], should=True,
                     fb_target="f" * 200, reason="r" * 300)
    run(h, model=long)
    line = h.logs[0]
    assert "x" * 80 in line and "x" * 81 not in line
    assert "r" * 120 in line and "r" * 121 not in line
    assert "f" * 200 in line


def test_non_dict_result_passthrough():
    h = make_harness(core_results=[None], should=False)
    assert run(h, model="m") is None
    h = make_harness(core_results=["str"], should=False)
    assert run(h, model="m") == "str"


def test_core_exception_propagates():
    h = make_harness(core_exc=RuntimeError("core boom"))
    with pytest.raises(RuntimeError, match="core boom"):
        run(h, model="m")


def test_missing_dependency_raises_attribute_error():
    h = make_harness()
    del h._model_canonical
    with pytest.raises(AttributeError):
        run(h)


# ---- harness wrapper ----

def _wrapper_ok():
    return getattr(g.llm_chat_stream, "__name__", "") == "llm_chat_stream"


@pytest.fixture
def spy(monkeypatch):
    seen = []

    def fake(h, messages, **kw):
        seen.append((h, messages, kw))
        return {"sentinel": True}

    monkeypatch.setattr(g, "llm_chat_stream_core", fake)
    return seen


def test_wrapper_defaults(spy):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external profile")
    msgs = [{"role": "user", "content": "x"}]
    assert g.llm_chat_stream(msgs) == {"sentinel": True}
    h, m, kw = spy[0]
    assert h is sys.modules[g.__name__]
    assert m is msgs
    assert kw == {"tools": None, "tool_choice": None, "model": None, "timeout": 65,
                  "on_content": None, "on_reason": None, "temperature": None, "seed": None}


def test_wrapper_keyword_forwarding(spy):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external profile")
    f1, f2 = (lambda x: 1), (lambda x: 2)
    g.llm_chat_stream([], tools=[1], tool_choice="t", model="m", timeout=3,
                      on_content=f1, on_reason=f2, temperature=0.1, seed=5)
    _, m, kw = spy[0]
    assert m == []
    assert kw == {"tools": [1], "tool_choice": "t", "model": "m", "timeout": 3,
                  "on_content": f1, "on_reason": f2, "temperature": 0.1, "seed": 5}


def test_wrapper_positional_forwarding(spy):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external profile")
    f1, f2 = (lambda x: 1), (lambda x: 2)
    g.llm_chat_stream(None, [1], "t", "m", 9, f1, f2, 0.3, 4)
    _, m, kw = spy[0]
    assert m is None
    assert kw["tools"] == [1] and kw["tool_choice"] == "t" and kw["model"] == "m"
    assert kw["timeout"] == 9 and kw["on_content"] is f1 and kw["on_reason"] is f2
    assert kw["temperature"] == 0.3 and kw["seed"] == 4
