# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_numeric_claim_gate (offline, fake harness)."""
import json as _json
import os as _os
import re
import types

import gama_harness as g
import gama_numeric_claim_gate as ncg

Q = "Koliko stanovnika ima Zorgland?"
SAY = "Zorgland ima 70000000 stanovnika."
LLM_FIX = "Nemam taj podatak jer nije provjerljiv."


class Ctx:
    def __init__(self, v=""):
        self.v = v

    def get(self):
        return self.v


def make_h(sid="", facts=None, hist=None, weaker=True, llm=None, tools=(1, 2, 3),
           llm_raise=False, facts_raise=False):
    calls = types.SimpleNamespace(fail=[], weaker=[], llm=[], logs=[])

    def _gate_fail(out, name):
        calls.fail.append(name)

    def _gate_weaker(out, n):
        calls.weaker.append(n)
        return weaker

    def llm_chat(msgs, **kw):
        calls.llm.append((msgs, kw))
        if llm_raise:
            raise RuntimeError("boom")
        return llm

    def sid_fact_get(s):
        if facts_raise:
            raise RuntimeError("facts")
        return facts

    h = types.SimpleNamespace(
        TOOLS=list(tools), _CUR_SID_V=Ctx(sid), _gate_fail=_gate_fail, _gate_weaker=_gate_weaker,
        _has_dsml=lambda s: "DSML" in s, _re=re, _sane_model=lambda m: "san:" + m,
        _sess_deque=lambda s: list(hist or []), _sid_fact_get=sid_fact_get,
        json=_json, llm_chat=llm_chat, log=lambda m, lvl="info": calls.logs.append(m), os=_os)
    return h, calls


def llm_reply(s):
    return {"message": {"content": s}}


def run(text=Q, out=None, **kw):
    h, calls = make_h(**kw)
    if out is None:
        out = {"say": SAY}
    return ncg.numeric_claim_gate(h, text, out), calls, out


def test_non_dict_and_empty_say():
    assert run(out=[])[0] == []
    assert run(out=None)[0] == {"say": SAY}  # None -> default
    h, _ = make_h()
    assert ncg.numeric_claim_gate(h, Q, "str") == "str"
    o = {"say": "   "}
    r, c, _ = run(out=o)
    assert r is o and c.llm == []


def test_recall_fastpath_passthrough():
    for fp in ("recall", "recall_synth", "recall_local", "recall_owner", "recall_empty"):
        o = {"say": SAY, "fastpath": fp}
        r, c, _ = run(out=o)
        assert r is o and c.llm == [] and "say" in o and o["say"] == SAY


def test_memory_question_passthrough():
    r, c, o = run(text="Koliko je bilo ranije u ovoj sesiji?")
    assert o["say"] == SAY and c.llm == [] and c.weaker == []


def test_not_a_fact_question_passthrough():
    r, c, o = run(text="Napisi pjesmu")
    assert o["say"] == SAY and c.llm == []


def test_verified_or_engine_or_fastpath_proof():
    for extra in ({"verified": True}, {"engine": "sql_count"}, {"engine": "math"},
                  {"engine": "pct"}, {"engine": "deterministic"}, {"fastpath": "db"},
                  {"fastpath": "dbcount"}):
        o = dict({"say": SAY}, **extra)
        r, c, _ = run(out=o)
        assert r["say"] == SAY and c.llm == [] and c.fail == []


def test_no_big_number_passthrough():
    r, c, o = run(out={"say": "Ima ih 12."})
    assert o["say"] == "Ima ih 12." and c.llm == []


def test_big_number_variants_trigger_llm():
    for say in ("Ima 1.234.567 ljudi", "Ima 70 miliona ljudi", "Godina 2024 je bila", "Ima 5,5 milijardi"):
        r, c, o = run(out={"say": say}, llm=llm_reply(LLM_FIX))
        assert len(c.llm) == 1, say
        assert o["numeric_claim_fixed"] is True


def test_system_state_trusted_date_and_tools_count():
    import datetime
    d = datetime.datetime.now().strftime("%Y-%m-%d")
    r, c, o = run(text="Koji je danas datum?", out={"say": "Danas je " + d + " 12345"})
    assert c.llm == [] and o["say"].startswith("Danas")
    r, c, o = run(text="Koliko alata imas?", out={"say": "Imam 1000 alata"}, tools=range(1000))
    assert c.llm == [] and o["say"] == "Imam 1000 alata"


def test_gate_weaker_false_no_clobber():
    r, c, o = run(weaker=False, llm=llm_reply(LLM_FIX))
    assert c.weaker == [60] and c.llm == [] and o["say"] == SAY


def test_tool_success_trajectory_passthrough():
    o = {"say": SAY, "trajectory": [{"ok": False}, {"ok": True}]}
    r, c, _ = run(out=o, llm=llm_reply(LLM_FIX))
    assert c.llm == [] and o["say"] == SAY
    o = {"say": SAY, "trajectory": [{"ok": False}, "x"]}
    r, c, _ = run(out=o, llm=llm_reply(LLM_FIX))
    assert len(c.llm) == 1


def test_llm_rewrites_and_mutates_out():
    r, c, o = run(llm=llm_reply("Nemam taj podatak."), out={"say": SAY, "verified": True, "engine": "x"})
    # verified=True is proof -> untouched
    assert o["say"] == SAY
    r, c, o = run(llm=llm_reply("Nemam taj podatak."))
    assert r is o
    assert o["say"] == "Nemam taj podatak."
    assert o["numeric_claim_fixed"] is True and o["verified"] is False
    assert c.fail == ["numeric_claim"]
    assert any("prepravljen" in m for m in c.logs)
    msgs, kw = c.llm[0]
    assert kw["tools"] is None and kw["timeout"] == 30 and kw["temperature"] == 0.1
    assert kw["model"].startswith("san:")
    assert Q in msgs[1]["content"] and "(nema historije)" in msgs[1]["content"]


def test_llm_truncates_to_3000():
    r, c, o = run(llm=llm_reply("x" * 5000))
    assert len(o["say"]) == 3000


def test_llm_model_env_override(monkeypatch):
    monkeypatch.setenv("GAMA_EXPLAIN_MODEL", "my/model")
    r, c, o = run(llm=llm_reply(LLM_FIX))
    assert c.llm[0][1]["model"] == "san:my/model"


def test_llm_fallback_empty_none_dsml_and_error():
    for resp in (None, {}, llm_reply(""), llm_reply("   "), llm_reply("DSML junk")):
        r, c, o = run(llm=resp)
        assert o["say"] == SAY and "numeric_claim_fixed" not in o and c.fail == []
    r, c, o = run(llm_raise=True)
    assert r is o and o["say"] == SAY and c.fail == []


def test_already_fixed_marks_unverified_without_llm():
    o = {"say": SAY, "numeric_claim_fixed": True, "verified": True}
    r, c, _ = run(out=o)
    assert c.llm == [] and c.fail == ["numeric_claim"]
    assert o["verified"] is False
    assert o["say"].startswith("_Nije provjereno") and o["say"].endswith(SAY)


def test_history_all_numbers_present_passthrough():
    hist = [{"role": "user", "content": "populacija 70000000"}]
    r, c, o = run(sid="s1", hist=hist, llm=llm_reply(LLM_FIX))
    assert c.llm == [] and o["say"] == SAY


def test_history_digit_normalised_match():
    hist = [{"role": "assistant", "content": "ima 70.000.000 stanovnika"}]
    r, c, o = run(sid="s1", hist=hist, llm=llm_reply(LLM_FIX))
    assert c.llm == [] and o["say"] == SAY


def test_history_partial_hit_nemam_skipped_vs_applied():
    hist = [{"role": "user", "content": "kontekst 70000000"}]
    say = "Ima 70000000 i 98765432 ljudi"
    r, c, o = run(sid="s1", hist=hist, out={"say": say}, llm=llm_reply("Nemam taj podatak."))
    assert o["say"] == say and "numeric_claim_fixed" not in o and c.fail == []
    assert any("skip" in m for m in c.logs)
    # non-"nemam" answer is applied even with hit
    r, c, o = run(sid="s1", hist=hist, out={"say": say}, llm=llm_reply("Ima 70000000."))
    assert o["say"] == "Ima 70000000." and c.fail == ["numeric_claim"]
    # context was passed
    assert "70000000" in c.llm[0][0][1]["content"]


def test_no_history_hit_ignores_nemam_rule():
    hist = [{"role": "user", "content": "nista bitno"}]
    r, c, o = run(sid="s1", hist=hist, llm=llm_reply("Nemam taj podatak."))
    assert o["say"] == "Nemam taj podatak." and c.fail == ["numeric_claim"]


def test_history_non_dict_entries_ignored():
    r, c, o = run(sid="s1", hist=["str", 5, None], llm=llm_reply(LLM_FIX))
    assert "(nema historije)" in c.llm[0][0][1]["content"]


def test_facts_source_passthrough_with_code():
    facts = ["Kontrolni kod ABC-123456 vrijednost 70000000"]
    r, c, o = run(text="Koliko je ABC-123456?", sid="s1", facts=facts, llm=llm_reply(LLM_FIX))
    assert c.llm == [] and o["say"] == SAY and c.weaker == []


def test_facts_source_passthrough_with_keyword():
    r, c, o = run(text="Koliko si rekao u rezime?", facts=["70000000"], llm=llm_reply(LLM_FIX))
    assert c.llm == [] and o["say"] == SAY


def test_facts_without_code_or_keyword_not_short_circuit():
    r, c, o = run(facts=["70000000"], llm=llm_reply(LLM_FIX))
    assert len(c.llm) == 1


def test_facts_error_logged_and_continues():
    r, c, o = run(facts_raise=True, llm=llm_reply(LLM_FIX))
    assert any("NUMERIC_FACTS_SOURCE_V1 skip" in m for m in c.logs)
    assert len(c.llm) == 1 and o["numeric_claim_fixed"] is True


def test_text_none_ok():
    r, c, o = run(text=None)
    assert o["say"] == SAY and c.llm == []


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, text, out):
        seen["a"] = (h, text, out)
        return "RET"

    monkeypatch.setattr(g, "_numeric_claim_gate_core", fake)
    o = {"say": "x"}
    assert g._numeric_claim_gate("t", o) == "RET"
    assert seen["a"][0] is g and seen["a"][1] == "t" and seen["a"][2] is o


def test_wrapper_live_harness_no_crash(monkeypatch):
    monkeypatch.setattr(g, "llm_chat", lambda *a, **k: llm_reply("Nemam taj podatak."))
    monkeypatch.setattr(g, "_gate_weaker", lambda o, n: True)
    monkeypatch.setattr(g, "_gate_fail", lambda o, n: o.setdefault("gf", n))
    o = {"say": SAY}
    r = g._numeric_claim_gate(Q, o)
    assert r is o and o["say"] == "Nemam taj podatak." and o["gf"] == "numeric_claim"
