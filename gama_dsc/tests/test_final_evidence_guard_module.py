# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_final_evidence_guard."""
import gama_harness as g
import gama_final_evidence_guard as feg
import gama_p1


def _base(monkeypatch):
    monkeypatch.setattr(g, "_harbor_bridge_active", lambda: False)
    monkeypatch.setattr(g, "log", lambda *a, **k: None)
    monkeypatch.setattr(gama_p1, "p1b_enabled", lambda: False)
    monkeypatch.setattr(g, "_failed_test_after_last_green", lambda tr: False)
    monkeypatch.setattr(g, "_green_after_last_write", lambda tr: False)
    monkeypatch.setattr(g, "_gate_fail", lambda out, gate: None)


def test_non_dict_passthrough(monkeypatch):
    _base(monkeypatch)
    assert feg.final_evidence_guard(g, "x") == "x"
    assert feg.final_evidence_guard(g, None) is None


def test_harbor_bridge_passthrough(monkeypatch):
    _base(monkeypatch)
    monkeypatch.setattr(g, "_harbor_bridge_active", lambda: True)
    out = {"verified": True, "engine": "agent"}
    assert feg.final_evidence_guard(g, out) is out
    assert out["verified"] is True


def test_fastpath_passthrough(monkeypatch):
    _base(monkeypatch)
    out = {"verified": True, "engine": "agent", "fastpath": "greet"}
    assert feg.final_evidence_guard(g, out) is out
    assert out["verified"] is True


def test_already_unverified_say_passthrough(monkeypatch):
    _base(monkeypatch)
    out = {"verified": True, "engine": "agent", "say": "**Nije potvrdjeno (dokaz):** x"}
    assert feg.final_evidence_guard(g, out) is out
    assert out["verified"] is True


def test_not_verified_returns(monkeypatch):
    _base(monkeypatch)
    out = {"verified": False, "engine": "agent", "say": "hi"}
    assert feg.final_evidence_guard(g, out) is out
    assert out["verified"] is False
    assert "note" not in out


def test_verified_no_evidence_agent_weak(monkeypatch):
    _base(monkeypatch)
    out = {"verified": True, "engine": "agent", "say": "done", "trajectory": []}
    r = feg.final_evidence_guard(g, out)
    assert r["verified"] is False
    assert r["note"] == "weak_evidence"


def test_verified_with_proof_stays(monkeypatch):
    _base(monkeypatch)
    out = {"verified": True, "engine": "agent", "proof": {"checks": 1}}
    assert feg.final_evidence_guard(g, out)["verified"] is True


def test_failed_test_flips(monkeypatch):
    _base(monkeypatch)
    calls = []
    monkeypatch.setattr(g, "_failed_test_after_last_green", lambda tr: True)
    monkeypatch.setattr(g, "_gate_fail", lambda out, gate: calls.append(gate))
    out = {"verified": True, "ok": True, "engine": "agent", "say": "done", "proof": {"checks": 1}}
    r = feg.final_evidence_guard(g, out)
    assert r["ok"] is False and r["verified"] is False
    assert r["gate"] == "test_failed"
    assert r["note"] == "test_failed"
    assert r["say"].startswith("**Nije potvrdjeno (zadnji test je pao):**")
    assert calls == ["test_failed"]


def test_live_seam_log_and_harbor(monkeypatch):
    _base(monkeypatch)
    logs = []
    monkeypatch.setattr(g, "log", lambda *a, **k: logs.append(a[0]))
    out = {"verified": True, "engine": "agent", "trajectory": []}
    feg.final_evidence_guard(g, out)
    assert any("FINAL_EVIDENCE_GUARD_V2" in m for m in logs)
    monkeypatch.setattr(g, "_harbor_bridge_active", lambda: True)
    out2 = {"verified": True, "engine": "agent", "trajectory": []}
    feg.final_evidence_guard(g, out2)
    assert out2["verified"] is True


def test_wrapper_delegation(monkeypatch):
    seen = {}

    def fake(h, out):
        seen["h"] = h
        seen["out"] = out
        return "R"

    monkeypatch.setattr(g, "_final_evidence_guard_core", fake)
    o = {"a": 1}
    assert g._final_evidence_guard(o) == "R"
    assert seen["h"] is g and seen["out"] is o
