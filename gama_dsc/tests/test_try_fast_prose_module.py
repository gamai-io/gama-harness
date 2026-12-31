"""Offline characterization tests for gama_try_fast_prose and the harness wrapper."""
import contextvars
import os
import re
import sys
import threading
import types

import pytest

import gama_try_fast_prose as tfp
import gama_harness as g

TOPIC = "Napisi pjesmu o moru"


def _resp(s):
    return {"message": {"content": s}}


def _ns(**kw):
    h = types.SimpleNamespace(
        os=os, _re=re,
        _CUR_SID_V=contextvars.ContextVar("sid_test", default=""),
        _TL_FAST=threading.local(),
        _prose_prefer=lambda t: True,
        _prose_task=lambda t: True,
        _sane_model=lambda m: m,
        _sc_is_time_date=lambda t: False,
        _sc_try_time_date=lambda t: None,
        _sess_deque=lambda sid: [],
        _strip_count_annotation=lambda s, n=None: s,
        _word_target=lambda t: None,
        emit_event=lambda e: h.events.append(e),
        llm_chat=lambda *a, **k: (h.chat_calls.append((a, k)) or _resp("")),
        llm_chat_stream=lambda *a, **k: (h.stream_calls.append((a, k)) or _resp("More je plavo more.")),
        log=lambda *a, **k: h.logs.append(a),
        events=[], logs=[], chat_calls=[], stream_calls=[],
    )
    for k, v in kw.items():
        setattr(h, k, v)
    return h


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.delenv("GAMA_FAST_PROSE", raising=False)
    monkeypatch.delenv("GAMA_EXPLAIN_MODEL", raising=False)
    fake = types.SimpleNamespace(classify=lambda t: {})
    monkeypatch.setitem(sys.modules, "gama_turnplan", fake)


def test_non_prose_returns_none():
    h = _ns(_prose_task=lambda t: False)
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert h.stream_calls == []


def test_prefer_false_returns_none():
    h = _ns(_prose_prefer=lambda t: False)
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert h.stream_calls == []


@pytest.mark.parametrize("val", ["0", "false", "OFF", " no "])
def test_disabled_env(monkeypatch, val):
    monkeypatch.setenv("GAMA_FAST_PROSE", val)
    h = _ns()
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert h.stream_calls == []


def test_tl_fast_off():
    h = _ns()
    h._TL_FAST.off = True
    assert tfp.try_fast_prose(h, TOPIC) is None


@pytest.mark.parametrize("t", [None, "", "abc", "x" * 901])
def test_length_bounds(t):
    h = _ns()
    assert tfp.try_fast_prose(h, t) is None
    assert h.stream_calls == []


def test_time_date_shortcircuit():
    h = _ns(_sc_is_time_date=lambda t: True,
            _sc_try_time_date=lambda t: {"ok": True, "say": "12:00"})
    r = tfp.try_fast_prose(h, "koliko je sati sada")
    assert r == {"ok": True, "say": "12:00", "fastpath": "datetime"}
    assert h.stream_calls == []


def test_time_date_not_ok_falls_through():
    h = _ns(_sc_is_time_date=lambda t: True,
            _sc_try_time_date=lambda t: {"ok": False})
    r = tfp.try_fast_prose(h, TOPIC)
    assert r["fastpath"] == "prose"


def test_time_date_keeps_existing_fastpath():
    h = _ns(_sc_is_time_date=lambda t: True,
            _sc_try_time_date=lambda t: {"ok": True, "fastpath": "custom"})
    assert tfp.try_fast_prose(h, "koliko je sati")["fastpath"] == "custom"


def test_single_llm_call_shape():
    h = _ns()
    r = tfp.try_fast_prose(h, TOPIC)
    assert r == {"ok": True, "say": "More je plavo more.", "steps": 1, "engine": "prose",
                 "fastpath": "prose", "trajectory": [{"tool": "llm_prose", "ok": True}]}
    assert len(h.stream_calls) == 1 and h.chat_calls == []
    a, k = h.stream_calls[0]
    assert a[0][0]["role"] == "system" and a[0][-1] == {"role": "user", "content": TOPIC}
    assert k["tools"] is None and k["timeout"] == 45 and k["temperature"] == 0.3
    assert k["model"] == "deepseek/deepseek-flash"


def test_model_env(monkeypatch):
    monkeypatch.setenv("GAMA_EXPLAIN_MODEL", "x/y")
    h = _ns(_sane_model=lambda m: "sane:" + m)
    tfp.try_fast_prose(h, TOPIC)
    assert h.stream_calls[0][1]["model"] == "sane:x/y"


def test_say_truncated_12000():
    h = _ns(llm_chat_stream=lambda *a, **k: _resp("more " * 4000))
    r = tfp.try_fast_prose(h, TOPIC)
    assert len(r["say"]) == 12000


def test_streaming_callbacks_emit_events():
    def stream(msgs, **k):
        k["on_content"]("mor")
        k["on_reason"]("think")
        return _resp("more")
    h = _ns(llm_chat_stream=stream)
    tfp.try_fast_prose(h, TOPIC)
    assert {"type": "gama_text", "text": "mor"} in h.events
    assert {"type": "gama_reason", "text": "think"} in h.events


def test_empty_llm_resets_stream_and_returns_none():
    def stream(msgs, **k):
        k["on_content"]("partial")
        return _resp("   ")
    h = _ns(llm_chat_stream=stream)
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert h.events[-1] == {"type": "gama_reset"}


def test_empty_llm_no_stream_no_reset():
    h = _ns(llm_chat_stream=lambda *a, **k: None)
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert h.events == []


def test_llm_exception_returns_none():
    def boom(*a, **k):
        raise RuntimeError("down")
    h = _ns(llm_chat_stream=boom)
    assert tfp.try_fast_prose(h, TOPIC) is None


def test_structured_guard():
    h = _ns()
    assert tfp.try_fast_prose(h, "Napisi tabelu o moru") is None
    assert tfp.try_fast_prose(h, "Napisi tekst od 100 do 200 rijeci o moru") is None
    assert h.stream_calls == []


@pytest.mark.parametrize("t", [
    "Koliko ima stanovnika u gradu Zagreb",
    "Napisi pjesmu o moru i posalji mail",
    "Objasni mi sta radi skripta main.py",
    "Napisi tekst, izvor: wikipedia",
])
def test_exclusion_guards(t):
    h = _ns()
    assert tfp.try_fast_prose(h, t) is None
    assert h.stream_calls == []


def test_turnplan_write_blocks():
    sys.modules["gama_turnplan"] = types.SimpleNamespace(
        classify=lambda t: {"allow_write": True, "kind": "action"})
    h = _ns()
    assert tfp.try_fast_prose(h, TOPIC) is None


def test_turnplan_exception_ignored():
    def bad(t):
        raise ValueError
    sys.modules["gama_turnplan"] = types.SimpleNamespace(classify=bad)
    assert tfp.try_fast_prose(_ns(), TOPIC)["fastpath"] == "prose"


def test_history_business_ctx_blocks():
    h = _ns()
    hist = [{"role": "user", "content": "kolika je cijena"}]
    assert tfp.try_fast_prose(h, TOPIC, hist=hist) is None


def test_history_short_followup_blocks():
    h = _ns()
    hist = [{"role": "user", "content": "zdravo"}, {"role": "assistant", "content": "bok"}]
    assert tfp.try_fast_prose(h, "Pjesma o moru", hist=hist) is None


def test_history_forwarded_in_messages():
    h = _ns()
    hist = [{"role": "user", "content": "pricaj o moru"}, {"role": "assistant", "content": "more je lijepo"},
            {"role": "bad"}, "junk"]
    long_t = "Napisi duzu pjesmu o moru i valovima na plazi"
    tfp.try_fast_prose(h, long_t, hist=hist)
    msgs = h.stream_calls[0][0][0]
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert msgs[1]["content"] == "pricaj o moru"


def test_history_from_session_deque():
    h = _ns(_sess_deque=lambda sid: [{"role": "user", "content": "ctx-" + sid}])
    h._CUR_SID_V.set("S1")
    tfp.try_fast_prose(h, "Napisi duzu pjesmu o moru i valovima")
    msgs = h.stream_calls[0][0][0]
    assert msgs[1]["content"] == "ctx-S1"


def test_history_session_deque_error_ignored():
    def bad(sid):
        raise RuntimeError
    h = _ns(_sess_deque=bad)
    h._CUR_SID_V.set("S1")
    assert tfp.try_fast_prose(h, TOPIC)["fastpath"] == "prose"


def test_translate_shape():
    h = _ns(llm_chat_stream=lambda *a, **k: _resp("Hello world"))
    r = tfp.try_fast_prose(h, "Prevedi na engleski: zdravo svijete")
    assert r["fastpath"] == "prose_translate" and r["say"] == "Hello world"
    assert r["engine"] == "prose" and r["steps"] == 1


def test_topic_sanity_retry_success_restreams():
    h = _ns(llm_chat_stream=lambda *a, **k: _resp("Totally unrelated text."),
            llm_chat=lambda *a, **k: _resp("Pjesma o moru pjeva."))
    r = tfp.try_fast_prose(h, TOPIC)
    assert r["say"] == "Pjesma o moru pjeva."
    assert {"type": "gama_reset"} in h.events
    assert {"type": "gama_text", "text": "Pjesma o moru pjeva."} in h.events


def test_topic_sanity_retry_fail_returns_none():
    h = _ns(llm_chat_stream=lambda *a, **k: _resp("Totally unrelated text."),
            llm_chat=lambda *a, **k: _resp("Still nothing"))
    assert tfp.try_fast_prose(h, TOPIC) is None
    assert any("PROSE_TOPIC_SANITY_V1" in str(l) for l in h.logs)


def test_word_count_exact_no_rewrite():
    h = _ns(_word_target=lambda t: 4,
            llm_chat_stream=lambda *a, **k: _resp("more je plavo danas"))
    r = tfp.try_fast_prose(h, TOPIC + " tacno 4 rijeci")
    assert r["say"] == "more je plavo danas" and h.chat_calls == []


def test_word_count_rewrite_success():
    h = _ns(_word_target=lambda t: 4,
            llm_chat_stream=lambda *a, **k: _resp("more je plavo"),
            llm_chat=lambda *a, **k: (h.chat_calls.append((a, k)) or _resp("more je veoma plavo")))
    r = tfp.try_fast_prose(h, TOPIC + " tacno 4 rijeci")
    assert r["say"] == "more je veoma plavo"
    a, k = h.chat_calls[0]
    assert "Prethodni tekst je imao 3 rijeci" in a[0][1]["content"]
    assert k["temperature"] == 0.2
    assert {"type": "gama_reset"} in h.events


def test_word_count_nonsense_rewrite_rejected():
    h = _ns(_word_target=lambda t: 4,
            llm_chat_stream=lambda *a, **k: _resp("more je plavo"),
            llm_chat=lambda *a, **k: (h.chat_calls.append((a, k)) or _resp("we it is ok")))
    assert tfp.try_fast_prose(h, TOPIC + " tacno 4 rijeci") is None
    assert any("COUNT_SANITY_V1" in str(l) for l in h.logs)
    assert any("PROSE_COUNT_MISS_V1" in str(l) for l in h.logs)


def test_word_count_two_attempts_then_miss():
    h = _ns(_word_target=lambda t: 5,
            llm_chat_stream=lambda *a, **k: _resp("more je plavo"),
            llm_chat=lambda *a, **k: (h.chat_calls.append((a, k)) or _resp("more je plavo ipak")))
    assert tfp.try_fast_prose(h, TOPIC + " tacno 5 rijeci") is None
    assert len(h.chat_calls) == 2
    assert {"type": "gama_reset"} in h.events


def test_strip_count_annotation_applied():
    h = _ns(_strip_count_annotation=lambda s, n=None: s.replace(" (3 rijeci)", ""),
            llm_chat_stream=lambda *a, **k: _resp("more je plavo (3 rijeci)"))
    assert tfp.try_fast_prose(h, TOPIC)["say"] == "more je plavo"


# --- live seams -----------------------------------------------------------

def test_wrapper_delegates_with_module_namespace(monkeypatch):
    if getattr(g.try_fast_prose, "__name__", "") != "try_fast_prose":
        pytest.skip("external profile overrides try_fast_prose")
    seen = {}

    def fake(harness, text, hist=None):
        seen.update(h=harness, t=text, hist=hist)
        return {"ok": True}
    monkeypatch.setattr(g, "try_fast_prose_core", fake)
    assert g.try_fast_prose("hello there", hist=[{"role": "user", "content": "a"}]) == {"ok": True}
    assert seen["h"] is sys.modules["gama_harness"]
    assert seen["t"] == "hello there"
    assert seen["hist"] == [{"role": "user", "content": "a"}]


def test_wrapper_hist_default_none(monkeypatch):
    if getattr(g.try_fast_prose, "__name__", "") != "try_fast_prose":
        pytest.skip("external profile overrides try_fast_prose")
    seen = {}
    monkeypatch.setattr(g, "try_fast_prose_core",
                        lambda h, t, hist=None: seen.setdefault("hist", hist) or "x")
    g.try_fast_prose("some text")
    assert seen["hist"] is None


def test_live_harness_has_required_names():
    for n in ("_CUR_SID_V", "_TL_FAST", "_prose_prefer", "_prose_task", "_re", "_sane_model",
              "_sc_is_time_date", "_sc_try_time_date", "_sess_deque", "_strip_count_annotation",
              "_word_target", "emit_event", "llm_chat", "llm_chat_stream", "log", "os"):
        assert hasattr(g, n), n


def test_live_seam_monkeypatched_llm(monkeypatch):
    monkeypatch.setenv("GAMA_FAST_PROSE", "0")
    assert g.try_fast_prose(TOPIC) is None
