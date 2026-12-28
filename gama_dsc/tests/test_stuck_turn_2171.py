"""Regression tests for 2026-12-28 stuck turn: research prompt forced edits + step 0/40."""
from pathlib import Path

import gama_harness as g
import gama_turnplan as tp


RESEARCH_PROMPT = (
    "De mi istrazi kako mozemo napravit nastavit nas imtmertmi alat koji koze radit "
    "dobro kako konkurencija radi web search za agente"
)


def test_research_how_prompt_is_read_only_research_not_build_app():
    p = tp.classify(RESEARCH_PROMPT)
    assert p["kind"] == "research", p
    assert p["allow_write"] is False, p
    assert "write_force" not in (p.get("allowed_gates") or []), p
    assert g._code_like(RESEARCH_PROMPT) is False


def test_build_prompt_still_write_task():
    p = tp.classify("Napravi alat za web search")
    assert p["kind"] == "code_fix", p
    assert p["allow_write"] is True, p
    assert "write_force" in (p.get("allowed_gates") or []), p
    # explicit imperative after research verb is still a write task
    p2 = tp.classify("istrazi i popravi bug u /tmp/a.py")
    assert p2["kind"] == "code_fix", p2
    assert p2["allow_write"] is True, p2


def test_superadmin_write_force_respects_research_plan(monkeypatch):
    monkeypatch.setattr(g, "_superadmin", lambda sid=None: True)
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    for prof in ("full", "external"):
        monkeypatch.setenv("GAMA_PROFILE", prof)
        assert g._intent_allows("write_force", text=RESEARCH_PROMPT, sid="stuck-s1") is False, prof
        assert g._intent_allows("write_force", text="Popravi bug u /tmp/a.py", sid="stuck-s1") is True, prof


def test_desktop_research_does_not_force_write(monkeypatch):
    monkeypatch.setenv("GAMA_PROFILE", "external")
    monkeypatch.setattr(g, "_superadmin", lambda sid=None: False)
    monkeypatch.setattr(g, "_no_limit", lambda: False)
    assert g._intent_allows("write_force", text=RESEARCH_PROMPT, sid="stuck-s2") is False
    assert g._intent_allows("write_force", text="Popravi bug u /tmp/a.py", sid="stuck-s2") is True


def test_ui_status_step_survives_throttle_and_is_emitted(monkeypatch):
    sid = "stuck-status-test"
    g._ui_reset(sid)
    events = []
    monkeypatch.setattr(g, "emit_event", lambda d: events.append(d))
    g._ui_status("alat: fs_edit", sid=sid, force=True)
    # immediate per-step call would previously be dropped before step update
    g._ui_status("korak 3/40", step=3, max_steps=40, sid=sid)
    _sid, st = g._ui_state(sid)
    assert st["step"] == 3 and st["max_steps"] == 40, st
    # heartbeat-style call with default step=0 must reuse the current step in emitted event
    events.clear()
    g._ui_status("radi… 12s", sid=sid, force=True)
    assert events and events[-1]["step"] == 3 and events[-1]["max_steps"] == 40, events


def test_ui_live_step_assets_keep_step_on_tool_progress():
    root = Path(__file__).resolve().parents[2]
    panels = (root / "ui" / "live-panels.js").read_text(encoding="utf-8")
    app = (root / "ui" / "app.js").read_text(encoding="utf-8")
    assert "LIVE_STEP_KEEP_V1" in panels
    assert 'hasOwnProperty.call(meta, "step")' in panels
    assert '{step: 0}' not in app
