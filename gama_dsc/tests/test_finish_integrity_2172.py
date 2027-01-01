"""Regression tests for 2026-12-29 owner/8433 premature stop + fake completion."""
from pathlib import Path

import gama_harness as g


def test_action_narration_detector():
    yes = [
        "Sada stvarno izvršavam — tri komande paralelno, sa realnim promptom i timeoutom:",
        "Sada ih stvarno pokrećem, sva tri paralelno, sa realnim promptom:",
        "Sada šaljem pravi prompt svakoj sestri, s timeoutom.",
        "Pokrećem sva tri paralelno:",
        "Sada ću provjeriti rezultat.",
    ]
    for s in yes:
        assert g._is_action_narration(s), s
    no = [
        "Provjereno alatom: fajl ima 42 linije.",
        "Završeno — PDF je napravljen i validiran.",
        "Kako mogu pomoći?",
    ]
    for s in no:
        assert not g._is_action_narration(s), s


def test_lean_direct_qa_keeps_tools_for_followups_and_research():
    assert g._lean_direct_qa("Sto si stao") is False
    assert g._lean_direct_qa("Opet nisi") is False
    assert g._lean_direct_qa("Zasto ja ne vidim to nista ne radis") is False
    assert g._lean_direct_qa("De mi istrazi kako mozemo napraviti bolji web search") is False
    assert g._lean_direct_qa("Nastavi") is False
    # genuine standalone knowledge question still qualifies for direct QA
    assert g._lean_direct_qa("Koliko je 2+2?") is True


def test_dsml_is_never_scrubbed_into_fake_completion():
    out = {"ok": True, "verified": True, "say": '<TOOL_CALL><fs_write path="/tmp/x">a</fs_write></TOOL_CALL>',
           "trajectory": [{"tool": "fs_read", "ok": True}]}
    assert g._dsml_repair_mode(out) == "retry"
    assert g._dsml_repair_mode({"ok": True, "verified": True, "say": "normalan odgovor"}) == "none"


def test_partial_status_wins_over_ok_in_task_state(monkeypatch):
    seen = {}
    def fake_save(sid, text, status, traj=None, extra=None):
        seen["status"] = status
        return {"goal": "test"}
    monkeypatch.setattr(g, "_task_state_save", fake_save)
    monkeypatch.setattr(g, "_intent_kind", lambda sid=None: "research")
    out = {"ok": True, "partial": True, "verified": False, "say": "partial", "trajectory": []}
    g._evidence_postprocess(out, sid="finish-integrity-sid", text="De mi istrazi kako mozemo bolji web search")
    assert seen.get("status") == "partial", seen


def test_no_progress_and_final_guards_are_not_premature():
    root = Path(__file__).resolve().parents[2]
    src = (root / "gama_harness.py").read_text(encoding="utf-8") + "\n" + (
        root / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8") + "\n" + (
        root / "gama_core" / "web" / "get_impl.py").read_text(encoding="utf-8") + "\n" + (
        root / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
    # NO_PROGRESS must be a nudge for write tasks, never a forced tools=0 final.
    start = src.index("if step >= 12 and (not _no_progress_done[0]):")
    block = src[start:src.index('log("NO_PROGRESS_V1:', start)]
    assert "_force_final[0] = True" not in block
    assert "_np_ro_task" in block
    # Superadmin/desktop must not be forced to edit on read-only plans.
    assert "_ro_ff = (_kind_ff in" in src
    # Narration gate and DSML retry policy must exist.
    assert "ACTION_NARRATION_V1" in src
    assert "FINAL_TOOLS_ONLY_WHEN_READY_V1" in src
    assert 'out.update(ok=False, verified=False, partial=True, error="model_invalid_tool_format")' in src
    assert "Zavrseno; provjereno izvrsenjem." not in src[src.index("DSML_LEAK_V1"):src.index("DSML_LEAK_V1") + 5000]
