# -*- coding: utf-8 -*-
"""Wrapper delegation tests for extracted gama_agent_p2.run_agent_p2."""
import gama_agent_p2 as p2
import gama_harness as g


def test_run_agent_p2_wrapper_delegates(monkeypatch):
    assert p2.run_agent_p2 is g._run_agent_p2_core
    seen = {}
    def fake(harness, text, sid, max_steps=12, model=None, mode="write"):
        seen.update(harness=harness, text=text, sid=sid, max_steps=max_steps, model=model, mode=mode)
        return {"ok": True}
    monkeypatch.setattr(g, "_run_agent_p2_core", fake)
    assert g._run_agent_p2("hi", "s1", max_steps=3, model="m", mode="plan") == {"ok": True}
    assert seen == {"harness": g, "text": "hi", "sid": "s1", "max_steps": 3, "model": "m", "mode": "plan"}
