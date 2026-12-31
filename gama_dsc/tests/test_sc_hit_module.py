"""Offline characterization tests for gama_sc_hit.sc_hit and harness wrapper g._sc_hit."""
import contextvars
import re
import threading
import types

import pytest

import gama_sc_hit as m
import gama_harness as g


def make_harness(saved=7, ctx_sid=None, cur_sid="", decision=None, **over):
    sid_var = contextvars.ContextVar("sid_t", default=cur_sid)
    ns = types.SimpleNamespace()
    ns.logs = []
    ns.ledger = []
    ns.calc = []
    ns.ctx_calls = []
    ns._CUR_SID_V = sid_var
    ns._SC_COUNTER = {"shortcircuits": 0, "saved_tokens_est": 0}
    ns._SC_LOCK = threading.Lock()
    ns._re = re

    def calc_set(sid, val):
        ns.calc.append((sid, val))

    def llm_ctx_get(k, *a):
        ns.ctx_calls.append(k)
        return ctx_sid

    ns._calc_ctx_set = calc_set
    ns._get_cur_decision = lambda: decision
    ns._llm_ctx_get = llm_ctx_get
    ns._sc_saved_tokens_est = lambda: saved
    ns._token_ledger_record = lambda **kw: ns.ledger.append(kw)
    ns.log = lambda msg: ns.logs.append(msg)
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


def test_basic_none_extra():
    h = make_harness(saved=11)
    out = m.sc_hit(h, "time_date", None)
    assert out == {"ok": True, "engine": "deterministic", "shortcircuit": "time_date",
                   "saved_tokens_est": 11, "steps": 1,
                   "trajectory": [{"tool": "time_date", "ok": True}]}
    assert h._SC_COUNTER["shortcircuits"] == 1
    assert h._SC_COUNTER["saved_tokens_est"] == 11
    assert h._SC_COUNTER["by_pattern"] == {"time_date": 1}
    assert h.logs == ["STRUCTURED_SHORTCIRCUIT_V1: time_date saved_tokens_est=11"]


def test_counter_accumulates_and_lock_released():
    h = make_harness(saved=3)
    m.sc_hit(h, "a", None)
    m.sc_hit(h, "a", None)
    m.sc_hit(h, "b", {})
    assert h._SC_COUNTER["shortcircuits"] == 3
    assert h._SC_COUNTER["saved_tokens_est"] == 9
    assert h._SC_COUNTER["by_pattern"] == {"a": 2, "b": 1}
    assert h._SC_LOCK.acquire(blocking=False)
    h._SC_LOCK.release()


def test_counter_none_by_pattern_value_and_missing_keys():
    h = make_harness(saved=2)
    h._SC_COUNTER["by_pattern"] = {"x": None}
    m.sc_hit(h, "x", None)
    assert h._SC_COUNTER["by_pattern"]["x"] == 1
    # counter errors swallowed (missing keys)
    h2 = make_harness()
    h2._SC_COUNTER = {}
    out = m.sc_hit(h2, "x", None)
    assert out["shortcircuit"] == "x"
    assert h2._SC_COUNTER == {}


def test_counter_lock_error_swallowed():
    h = make_harness(_SC_LOCK=None)
    out = m.sc_hit(h, "p", None)
    assert out["ok"] is True
    assert h._SC_COUNTER["shortcircuits"] == 0


def test_ledger_with_decision():
    h = make_harness(saved=5, ctx_sid="S1", decision={"tier": "T2", "route": "R"})
    m.sc_hit(h, "fleet_status", None)
    assert h.ledger == [dict(
        sid="S1", engine="deterministic", tier="T2", route="R", tools_sent=0, schema_bytes=0,
        prompt_tokens=0, completion_tokens=0, model="shortcircuit:fleet_status",
        shortcircuit=1, cache_hit=0)]
    assert "sid" in h.ctx_calls


def test_ledger_sid_fallbacks():
    h = make_harness(ctx_sid=None, cur_sid="CUR", decision=None)
    m.sc_hit(h, "p", None)
    assert h.ledger[0]["sid"] == "CUR"
    assert h.ledger[0]["tier"] == "" and h.ledger[0]["route"] == ""
    h = make_harness(ctx_sid="", cur_sid="")
    m.sc_hit(h, "p", None)
    assert h.ledger[0]["sid"] == "default"


def test_decision_none_values():
    h = make_harness(ctx_sid="s", decision={"tier": None, "route": None})
    m.sc_hit(h, "p", None)
    assert h.ledger[0]["tier"] == "" and h.ledger[0]["route"] == ""


def test_ledger_error_swallowed():
    def boom(**kw):
        raise RuntimeError("x")
    h = make_harness(_token_ledger_record=boom)
    out = m.sc_hit(h, "p", None)
    assert out["shortcircuit"] == "p"
    assert h.logs[-1].startswith("STRUCTURED_SHORTCIRCUIT_V1")


def test_saved_estimator_error_propagates():
    def boom():
        raise RuntimeError("est")
    h = make_harness(_sc_saved_tokens_est=boom)
    with pytest.raises(RuntimeError):
        m.sc_hit(h, "p", None)


def test_extra_merge_overrides_and_non_dict_ignored():
    h = make_harness(saved=1)
    out = m.sc_hit(h, "p", {"say": "hi", "steps": 5, "ok": False, "k": [1]})
    assert out["say"] == "hi" and out["steps"] == 5 and out["ok"] is False and out["k"] == [1]
    assert out["trajectory"] == [{"tool": "p", "ok": True}]
    for bad in ("str", ["x"], 5, ""):
        o = m.sc_hit(make_harness(), "p", bad)
        assert set(o) == {"ok", "engine", "shortcircuit", "saved_tokens_est", "steps", "trajectory"}


def test_extra_trajectory_override_then_sql_replaces():
    h = make_harness()
    out = m.sc_hit(h, "sql_count", {"query": "SELECT 1", "rows": [1, 2], "trajectory": ["z"]})
    assert out["trajectory"] == [{"tool": "sql", "args": {"query": "SELECT 1", "db": "appdb"},
                                  "ok": True, "rows": 2}]
    assert out["evidence_sources"] == [{"type": "sql", "db": "appdb", "query": "SELECT 1", "rows": 2}]
    assert out["verified"] is True and out["verified_by"] == "db"


def test_sql_by_db_key_non_sql_pattern():
    out = m.sc_hit(make_harness(), "other", {"query": "q", "db": "erp", "rows": "notalist"})
    assert out["trajectory"][0]["rows"] == 0
    assert out["trajectory"][0]["args"]["db"] == "erp"
    assert out["evidence_sources"][0]["db"] == "erp"
    assert out["verified_by"] == "db"


def test_sql_requires_query_and_pattern_or_db():
    o = m.sc_hit(make_harness(), "sql_x", {"rows": [1]})
    assert "verified" not in o
    o = m.sc_hit(make_harness(), "other", {"query": "q"})
    assert "verified" not in o
    o = m.sc_hit(make_harness(), "sql_x", {"query": "q", "rows": None})
    assert o["trajectory"][0]["rows"] == 0 and o["trajectory"][0]["args"]["db"] == "appdb"


def test_math_stores_last_number_and_logs():
    h = make_harness(ctx_sid="abc")
    m.sc_hit(h, "math", {"say": "2+2=**4** pa **1,5**"})
    assert h.calc == [("abc", 1.5)]
    assert "CTX_STORE_SC_V1 sid=abc val=1,5" in h.logs
    assert h.logs[-1].startswith("STRUCTURED_SHORTCIRCUIT_V1: math")


def test_math_sid_truncated_and_cur_fallback():
    h = make_harness(ctx_sid=None, cur_sid="x" * 40)
    m.sc_hit(h, "math", {"say": "**3.25**"})
    assert h.calc == [("x" * 40, 3.25)]
    assert "sid=%s val=3.25" % ("x" * 24) in h.logs[0]


@pytest.mark.parametrize("pattern,extra,sid", [
    ("math", {"say": "no numbers"}, "s"),
    ("math", {"say": ""}, "s"),
    ("math", {}, "s"),
    ("math", {"say": "**5**"}, ""),
    ("calc", {"say": "**5**"}, "s"),
    ("math", "**5**", "s"),
])
def test_math_not_stored(pattern, extra, sid):
    h = make_harness(ctx_sid=sid, cur_sid="")
    m.sc_hit(h, pattern, extra)
    assert h.calc == []
    assert not any(l.startswith("CTX_STORE") for l in h.logs)


def test_math_calc_error_swallowed():
    def boom(sid, v):
        raise RuntimeError
    h = make_harness(ctx_sid="s", _calc_ctx_set=boom)
    out = m.sc_hit(h, "math", {"say": "**1**"})
    assert out["say"] == "**1**"


def test_log_error_swallowed():
    def boom(msg):
        raise RuntimeError
    h = make_harness(log=boom)
    assert m.sc_hit(h, "p", None)["ok"] is True


def test_nonstring_pattern_in_ledger_model():
    h = make_harness()
    m.sc_hit(h, None, None)
    assert h.ledger[0]["model"] == "shortcircuit:None"


# ---- harness wrapper ----

def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(harness, pattern, extra):
        seen.append((harness, pattern, extra))
        return {"r": 1}
    monkeypatch.setattr(g, "_sc_hit_core", fake)
    assert g._sc_hit("pp", {"a": 1}) == {"r": 1}
    assert seen == [(g, "pp", {"a": 1})]


def test_wrapper_real_core_live_context(monkeypatch):
    logs = []
    ledger = []
    monkeypatch.setattr(g, "log", lambda msg: logs.append(msg))
    monkeypatch.setattr(g, "_token_ledger_record", lambda **kw: ledger.append(kw))
    monkeypatch.setattr(g, "_sc_saved_tokens_est", lambda: 4)
    monkeypatch.setattr(g, "_get_cur_decision", lambda: None)
    monkeypatch.setattr(g, "_llm_ctx_get", lambda *a: "sidw")
    before = g._SC_COUNTER.get("shortcircuits", 0)
    out = g._sc_hit("time_date", None)
    assert out["shortcircuit"] == "time_date" and out["saved_tokens_est"] == 4
    assert g._SC_COUNTER["shortcircuits"] == before + 1
    assert ledger and ledger[0]["sid"] == "sidw"
    assert logs[-1] == "STRUCTURED_SHORTCIRCUIT_V1: time_date saved_tokens_est=4"
