# -*- coding: utf-8 -*-
"""Characterization tests for extracted claim/content guards."""
import gama_claim_guards as cg
import gama_harness as g


def test_module_reexports_and_wrapper_identity():
    assert callable(cg.claim_content_guard) and callable(cg.deadline_scrub)
    assert callable(cg.dostava_claim_guard) and callable(cg.schedule_claim_guard)
    assert g._claim_content_guard("x", [], "t", lambda *a, **k: ("x", False)) == ("x", False)


def test_claim_content_guard_non_draft_and_draft():
    calls = []
    def guard(s, tools, text, inner=False, _rep_state=None):
        calls.append((s, inner))
        return (s.replace("BAD", "OK"), "BAD" in s)
    assert g._claim_content_guard("hello", [], "text", guard) == ("hello", False)
    assert calls[-1] == ("hello", True)
    out, hit = g._claim_content_guard("BAD", [], "draft text", guard)
    assert out == "OK" and hit is True


def test_deadline_scrub_from_data():
    say = "Rok isporuke: 10 radnih dana."
    assert g._deadline_scrub(say, "isporuka 10 dana") == say
    assert g._deadline_scrub(say, "isporuka") == "Rok isporuke: po dogovoru."
    assert g._deadline_scrub("Rok: po dogovoru", "nista") == "Rok: po dogovoru"
    assert g._deadline_scrub("", "x") == ""


def test_dostava_claim_guard():
    out, hit = g._dostava_claim_guard("Dostava je uključena.")
    assert out == "Dostava: po dogovoru" and hit is True
    out2, hit2 = g._dostava_claim_guard("Isporuka je besplatna")
    assert out2 == "Isporuka: po dogovoru" and hit2 is True
    assert g._dostava_claim_guard("Dostava po dogovoru") == ("Dostava po dogovoru", False)


def test_schedule_claim_guard():
    out, hit = g._schedule_claim_guard("Zakazao sam sastanak.", [], "zakaži sastanak")
    assert hit is True and "Nisam zakazao" in out
    assert g._schedule_claim_guard("Zakazao sam sastanak.", [{"tool": "schedule"}], "zakaži") == ("Zakazao sam sastanak.", False)
    assert g._schedule_claim_guard("Nisam zakazao sastanak.", [], "x") == ("Nisam zakazao sastanak.", False)
    # draft path delegates through claim_content_guard
    seen = {}
    orig = g._claim_content_guard
    def fake_ccg(say, tools, text, guard):
        seen["guard"] = guard
        return guard(say, tools, text, True)
    g._claim_content_guard = fake_ccg
    try:
        out2, hit2 = g._schedule_claim_guard("Zakazao sam.", [], "draft")
        assert hit2 is True and "Nisam zakazao" in out2
        assert callable(seen["guard"])
    finally:
        g._claim_content_guard = orig
