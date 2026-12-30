# -*- coding: utf-8 -*-
"""Characterization tests for the extracted gama_verification_guard module."""
import sys

import pytest

import gama_harness as g
import gama_verification_guard as vg


@pytest.fixture(autouse=True)
def _no_sid(monkeypatch):
    # No active sid -> evidence bundle path is skipped; deterministic.
    monkeypatch.setattr(g, "_CUR_SID_V", type("V", (), {"get": staticmethod(lambda: None)})())
    monkeypatch.setattr(g, "_cur_user", lambda: "")
    monkeypatch.setattr(g, "_delegation_proof", lambda tools: False)


def test_wrapper_delegates(monkeypatch):
    seen = {}

    def fake(harness, say, tools, text=None, _inner=False, _rep_state=None):
        seen.update(h=harness, say=say, tools=tools, text=text, inner=_inner, rs=_rep_state)
        return "X", True

    monkeypatch.setattr(vg, "verification_claim_guard", fake)
    monkeypatch.setattr(g, "_verification_claim_guard_core", fake)
    assert g._verification_claim_guard("a", [], "t", _inner=True, _rep_state={"used": False}) == ("X", True)
    assert seen["h"] is sys.modules["gama_harness"]
    assert seen["inner"] is True and seen["text"] == "t"


def test_empty():
    assert g._verification_claim_guard("", []) == ("", False)
    assert g._verification_claim_guard(None, [{"tool": "run", "ok": True}]) == ("", False)


def test_negative_sentence_unchanged():
    s = "Nisam napravio fajl."
    assert g._verification_claim_guard(s, [{"tool": "x"}]) == (s, False)


def test_sha256_hash_masked():
    h = "a" * 64
    out, hit = g._verification_claim_guard("sha256: %s" % h, [{"tool": "run", "ok": True, "out": "nothing"}])
    assert hit is True
    assert h not in out and "[hash nije provjeren]" in out


def test_sha256_hash_present_in_tools_not_masked():
    h = "b" * 64
    out, hit = g._verification_claim_guard("sha256: %s" % h, [{"tool": "run", "ok": True, "out": h}])
    assert h in out and "[hash nije provjeren]" not in out


def test_fake_proof_scrubbed(monkeypatch):
    import re
    monkeypatch.setattr(g, "_VER_FAKEPROOF_RE", re.compile(r"^\s*Dokaz\s*:.*$", re.I | re.M))
    out, hit = g._verification_claim_guard("Gotovo.\nDokaz: sve ok", [{"tool": "x", "ok": False}], "napravi nesto")
    assert hit is True
    assert "Dokaz" not in out
    assert out.endswith("Nisam potvrdio: u ovom koraku nema izvršene izmjene/provjere (nema dokaza iz alata).")


def test_action_claim_rewritten_without_tool():
    out, hit = g._verification_claim_guard("Poslao sam mail kupcu.", [{"tool": "web_search", "ok": True}], "posalji mail")
    assert hit is True
    assert "Nisam potvrdio" in out


def test_action_claim_allowed_with_matching_tool():
    s = "Poslao sam mail kupcu."
    assert g._verification_claim_guard(s, [{"tool": "mail", "ok": True}], "posalji mail") == (s, False)


def test_read_proof_keeps_verify_claim(monkeypatch):
    import re
    monkeypatch.setattr(g, "_VER_CLAIM_SENT_RE", re.compile(r"[^.!?\n]*\bprovjerio\b[^.!?\n]*[.!?]?", re.I))
    s = "Provjerio sam bazu."
    assert g._verification_claim_guard(s, [{"tool": "sql", "ok": True}], "provjeri bazu") == (s, False)


def test_alias_tools_seam(monkeypatch):
    s = "Poslao sam mail kupcu."
    monkeypatch.setattr(g, "_ALIAS_TOOLS", {"my_mailer": "mail"})
    assert g._verification_claim_guard(s, [{"tool": "my_mailer", "ok": True}], "posalji mail") == (s, False)
    monkeypatch.setattr(g, "_ALIAS_TOOLS", {})
    out, hit = g._verification_claim_guard(s, [{"tool": "my_mailer", "ok": True}], "posalji mail")
    assert hit is True


def test_delegation_seam(monkeypatch):
    monkeypatch.setattr(g, "_delegation_proof", lambda tools: True)
    s = "Poslao sam mail kupcu."
    assert g._verification_claim_guard(s, [{"tool": "zz", "ok": True}], "posalji mail") == (s, False)


def test_draft_path_uses_guard_callback(monkeypatch):
    calls = {}

    def fake_ccg(say, tools, text, guard):
        calls["args"] = (say, tools, text)
        calls["res"] = guard("Poslao sam mail kupcu.", [{"tool": "web_search", "ok": True}], "posalji mail", True)
        return "DRAFT", True

    monkeypatch.setattr(g, "_claim_content_guard", fake_ccg)
    assert g._verification_claim_guard("s", [], "napravi nacrt") == ("DRAFT", True)
    assert calls["args"] == ("s", [], "napravi nacrt")
    out, hit = calls["res"]
    assert hit is True and "Nisam potvrdio" in out
