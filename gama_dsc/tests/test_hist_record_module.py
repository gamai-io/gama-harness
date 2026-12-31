"""Offline characterization tests for gama_hist_record.hist_record and harness wrapper g._hist_record."""
import collections
import hashlib
import json
import os
import types

import pytest

import gama_hist_record as ghr
import gama_harness as g


class _TL:
    pass


def _ns(**kw):
    calls = []
    d = {}
    ns = types.SimpleNamespace(
        HIST_MSG_MAX=50,
        HIST_REASON_MAX=10,
        _LAST_MODEL_TL=_TL(),
        _hist_sig=lambda t: hashlib.md5(str(t or "").strip().lower().encode()).hexdigest(),
        _hist_steps_compact=lambda s: [dict(x) for x in s],
        _model_canonical=lambda: "",
        _secret_scrub=lambda t: str(t).replace("SECRET", "***"),
        _steer_pending=lambda sid: False,
        _work_notes_get=lambda sid: "",
        json=json,
        os=os,
        calls=calls,
        decks=d,
    )

    def _sess_deque(sid):
        return d.setdefault(sid, collections.deque(maxlen=ns.maxlen))

    ns.maxlen = 100
    ns._sess_deque = _sess_deque
    ns._conv_mem_add_turn = lambda *a: calls.append(a)
    for k, v in kw.items():
        setattr(ns, k, v)
    return ns


def _msgs(ns, sid="s"):
    return list(ns.decks.get(sid, []))


def test_empty_sid_or_say_noop():
    ns = _ns()
    ghr.hist_record(ns, "", "u", "a")
    ghr.hist_record(ns, "s", "u", "   ")
    ghr.hist_record(ns, "s", "u", None)
    assert ns.decks == {} and ns.calls == []


def test_basic_pair_appended_and_conv_mem():
    ns = _ns()
    ghr.hist_record(ns, "s", "hello", "world", model="m1")
    assert _msgs(ns) == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "world", "model": "m1"},
    ]
    assert ns.calls == [("s", "hello", "world", "m1")]


def test_none_utext_only_assistant():
    ns = _ns()
    ghr.hist_record(ns, "s", None, "ans")
    assert _msgs(ns) == [{"role": "assistant", "content": "ans"}]
    assert ns.calls == [("s", "", "ans", "")]


def test_scrub_and_truncation():
    ns = _ns()
    ghr.hist_record(ns, "s", "u SECRET", "a SECRET " + "x" * 100, reasoning="SECRET" + "r" * 20)
    m = _msgs(ns)
    assert m[0]["content"] == "u ***"
    assert len(m[1]["content"]) == 50 and m[1]["content"].startswith("a *** ")
    assert m[1]["reasoning"] == "***rrrrrrr"  # scrub then cut to 10


def test_steps_compaction_and_scrub():
    ns = _ns()
    ghr.hist_record(ns, "s", "u", "a", steps=[{"t": "SECRET"}, {"t": "ok"}])
    assert _msgs(ns)[1]["steps"] == [{"t": "***"}, {"t": "ok"}]


def test_empty_steps_omitted_and_compact_error_swallowed():
    ns = _ns()
    ghr.hist_record(ns, "s", "u", "a", steps=[])
    assert "steps" not in _msgs(ns)[1]
    ns2 = _ns(_hist_steps_compact=lambda s: 1 / 0)
    ghr.hist_record(ns2, "s", "u", "a", steps=[{"x": 1}])
    assert _msgs(ns2) == []  # outer except swallows
    assert ns2.calls == []


def test_receipts_last_60_and_scrubbed():
    ns = _ns()
    rec = [{"i": i, "s": "SECRET"} for i in range(70)]
    ghr.hist_record(ns, "s", "u", "a", receipts=rec)
    r = _msgs(ns)[1]["receipts"]
    assert len(r) == 60 and r[0]["i"] == 10 and r[0]["s"] == "***"


def test_receipts_unserializable_default_str():
    ns = _ns()
    ghr.hist_record(ns, "s", "u", "a", receipts=[object()])
    assert isinstance(_msgs(ns)[1]["receipts"][0], str)


def test_model_defaults_chain():
    ns = _ns()
    ns._LAST_MODEL_TL.name = "tl-model"
    ghr.hist_record(ns, "s", "u", "a")
    assert _msgs(ns)[1]["model"] == "tl-model"

    ns = _ns(_model_canonical=lambda: "canon")
    ghr.hist_record(ns, "s", "u", "a")
    assert _msgs(ns)[1]["model"] == "canon"

    ns = _ns()
    os.environ["HARNESS_MODEL"] = "envm"
    try:
        ghr.hist_record(ns, "s", "u", "a")
    finally:
        del os.environ["HARNESS_MODEL"]
    assert _msgs(ns)[1]["model"] == "envm"


def test_model_none_and_error_and_truncated():
    ns = _ns()
    os.environ.pop("HARNESS_MODEL", None)
    ghr.hist_record(ns, "s", "u", "a")
    assert "model" not in _msgs(ns)[1]
    ns = _ns(_model_canonical=lambda: 1 / 0)
    ghr.hist_record(ns, "s", "u", "a")
    assert "model" not in _msgs(ns)[1]
    ns = _ns()
    ghr.hist_record(ns, "s", "u", "a", model="m" * 300)
    assert len(_msgs(ns)[1]["model"]) == 120


def test_work_notes_attached():
    ns = _ns(_work_notes_get=lambda sid: "note-" + sid)
    ghr.hist_record(ns, "s", "u", "a")
    assert _msgs(ns)[1]["notes"] == "note-s"


def test_steer_pending_skips():
    ns = _ns(_steer_pending=lambda sid: True)
    ghr.hist_record(ns, "s", "u", "a")
    assert ns.decks == {} and ns.calls == []


def test_steer_pending_error_ignored():
    ns = _ns(_steer_pending=lambda sid: 1 / 0)
    ghr.hist_record(ns, "s", "u", "a")
    assert len(_msgs(ns)) == 2


def test_clear_skipped():
    ns = _ns()
    ghr.hist_record(ns, "s", "/CLEAR now", "a")
    ghr.hist_record(ns, "s", "u", "Kontekst sesije je obrisan.")
    assert ns.decks == {} and ns.calls == []


def test_stop_does_not_overwrite_partial():
    ns = _ns()
    ghr.hist_record(ns, "s", "u1", "partial [ZAUSTAVLJENO] x")
    n = len(_msgs(ns))
    ghr.hist_record(ns, "s", "u2", "Zaustavljeno.")
    assert len(_msgs(ns)) == n


def test_stop_appended_when_no_partial():
    ns = _ns()
    ghr.hist_record(ns, "s", "u1", "fine")
    ghr.hist_record(ns, "s", "u2", "Zaustavljeno")
    assert _msgs(ns)[-1]["content"] == "Zaustavljeno"


def test_upsert_updates_last_assistant():
    ns = _ns()
    ghr.hist_record(ns, "s", "q", "first")
    ghr.hist_record(ns, "s", "Q", "second", reasoning="why", steps=[{"a": 1}],
                    model="mm", receipts=[{"r": 1}])
    m = _msgs(ns)
    assert len(m) == 2
    assert m[1] == {"role": "assistant", "content": "second", "reasoning": "why",
                    "steps": [{"a": 1}], "receipts": [{"r": 1}], "model": "mm"}
    assert ns.calls[-1] == ("s", "Q", "second", "mm")


def test_upsert_same_say_keeps_content_and_still_calls_mem():
    ns = _ns()
    ghr.hist_record(ns, "s", "q", "same")
    ghr.hist_record(ns, "s", "q", "same")
    assert len(_msgs(ns)) == 2 and len(ns.calls) == 2


def test_steer_user_after_prompt_appends_assistant():
    ns = _ns()
    ns.decks["s"] = collections.deque(
        [{"role": "user", "content": "q"}, {"role": "user", "content": "steer"}], maxlen=100)
    ghr.hist_record(ns, "s", "q", "ans")
    m = _msgs(ns)
    assert [x["role"] for x in m] == ["user", "user", "assistant"]
    assert ns.calls == [("s", "q", "ans", "")]


def test_user_only_found_appends_assistant_without_user_dup():
    ns = _ns()
    ns.decks["s"] = collections.deque([{"role": "user", "content": "q"}], maxlen=100)
    ghr.hist_record(ns, "s", "q", "ans")
    assert [x["role"] for x in _msgs(ns)] == ["user", "assistant"]


def test_older_turn_appends_fresh_pair():
    ns = _ns()
    ghr.hist_record(ns, "s", "q", "a1")
    ghr.hist_record(ns, "s", "other", "a2")
    ghr.hist_record(ns, "s", "q", "a3")
    m = _msgs(ns)
    assert [x["content"] for x in m] == ["q", "a1", "other", "a2", "q", "a3"]


def test_max_messages_deque_drops_oldest():
    ns = _ns()
    ns.maxlen = 4
    for i in range(3):
        ghr.hist_record(ns, "s", "u%d" % i, "a%d" % i)
    assert [x["content"] for x in _msgs(ns)] == ["u1", "a1", "u2", "a2"]


def test_conv_mem_error_swallowed():
    def boom(*a):
        raise RuntimeError("x")
    ns = _ns(_conv_mem_add_turn=boom)
    assert ghr.hist_record(ns, "s", "u", "a") is None
    assert len(_msgs(ns)) == 2


def test_sess_deque_error_swallowed():
    ns = _ns(_sess_deque=lambda sid: 1 / 0)
    assert ghr.hist_record(ns, "s", "u", "a") is None


def test_wrapper_forwards_kwargs(monkeypatch):
    seen = {}

    def fake(h, sid, utext, say, **kw):
        seen.update(h=h, sid=sid, utext=utext, say=say, kw=kw)
        return "r"

    monkeypatch.setattr(g, "_hist_record_core", fake)
    out = g._hist_record("s1", "u", "a", reasoning="r", steps=[1], model="m", receipts=[2])
    assert out == "r"
    assert seen["h"] is g and seen["sid"] == "s1" and seen["utext"] == "u" and seen["say"] == "a"
    assert seen["kw"] == {"reasoning": "r", "steps": [1], "model": "m", "receipts": [2]}


def test_wrapper_defaults(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_hist_record_core", lambda h, sid, u, s, **kw: seen.update(kw=kw))
    g._hist_record("s", "u", "a")
    assert seen["kw"] == {"reasoning": "", "steps": None, "model": "", "receipts": None}
