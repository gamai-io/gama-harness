"""Audit (2026-12-29) regression tests: sister review + live conversation findings."""
from pathlib import Path

import gama_harness as g
import gama_turnplan as tp
from gama_agent.loop import run
from gama_agent.types import LoopBudget


def test_research_how_keeps_explicit_write_request():
    p = tp.classify("Istrazi kako mozemo napraviti PDF izvjestaj i spremi ga u /tmp/r.pdf")
    assert p["allow_write"] is True and p["kind"] in ("action", "code_fix"), p
    p2 = tp.classify("Istrazi kako bi se mogao dodati cache pa ga implementiraj")
    assert p2["allow_write"] is True and p2["kind"] == "code_fix", p2
    p3 = tp.classify("istrazi kako radi login i popravi ga")
    assert p3["allow_write"] is True and p3["kind"] == "code_fix", p3
    # pure research stays read-only
    p4 = tp.classify("De mi istrazi kako mozemo napravit nastavit nas alat web search za agente")
    assert p4["kind"] == "research" and p4["allow_write"] is False, p4


def test_prodding_followups_inherit_active_write_plan():
    sid = "audit-prodding-sid"
    p1 = tp.classify("Napravi alat za web search", sid=sid)
    assert p1["allow_write"] is True, p1
    for txt in ("Opet nisi", "Sto si stao", "Nastavi", "Nastavi dalje", "Zavrsi to", "Daj uradi to"):
        p = tp.classify(txt, sid=sid)
        assert p["allow_write"] is True, (txt, p)
        assert p["kind"] == p1["kind"], (txt, p)


def test_code_steps_limit_respects_explicit_small_max_steps():
    assert g._code_steps_limit(5, 40) == 5
    assert g._code_steps_limit(12, 40) == 12
    assert g._code_steps_limit(30, 40) == 40
    assert g._code_steps_limit(100, 40) == 40
    assert g._code_steps_limit(100, 60) == 60


def test_action_narration_postposed_and_false_positives():
    assert g._is_action_narration("Pokrećem testove sada.") is True
    assert g._is_action_narration("Provjeravam rezultat sada.") is True
    assert g._is_action_narration("Izvršavam provjeru.") is True
    assert g._is_action_narration("Sad radim na tome, ali evo odgovor: 42 je odgovor.") is False
    assert g._is_action_narration("Sada šaljem ti poruku — ne, ovo je tekst pisma.") is False


def test_dsml_side_effect_result_is_scrubbed_not_replayed():
    side = {"ok": True, "verified": True, "say": '<TOOL_CALL>x</TOOL_CALL>',
            "trajectory": [{"tool": "fs_write", "ok": True, "args": {"path": "/tmp/x"}}]}
    assert g._dsml_repair_mode(side) == "scrub"
    reads = {"ok": True, "verified": True, "say": '<TOOL_CALL>x</TOOL_CALL>',
             "trajectory": [{"tool": "fs_read", "ok": True}]}
    assert g._dsml_repair_mode(reads) == "retry"


def test_failed_read_is_not_verified_in_agent_loop():
    state = {"n": 0}

    def llm(messages, tools):
        state["n"] += 1
        if state["n"] == 1:
            return {"content": "", "tool_calls": [
                {"name": "fs_read", "args": {"path": "/tmp/definitely_missing_audit_2173.py"}, "id": "r1"}]}
        return {"content": "Fajl ne postoji.", "tool_calls": []}

    def tool(name, args):
        return {"ok": False, "error": "not_found", "output": ""}

    res = run("read /tmp/definitely_missing_audit_2173.py", llm, tool,
              budget=LoopBudget(max_steps=3, wall_s=5, tool_timeout_s=5), read_task=True)
    assert res.status != "verified", res
    assert res.status == "unverified", res


def test_paths_must_exist_requires_real_change(tmp_path):
    f = tmp_path / "must.txt"
    f.write_text("before", encoding="utf-8")

    def make_llm():
        state = {"n": 0}
        def llm(messages, tools):
            state["n"] += 1
            if state["n"] == 1:
                return {"content": "", "tool_calls": [
                    {"name": "fs_write", "args": {"path": str(f), "content": "after"}, "id": "w1"}]}
            return {"content": "done", "tool_calls": []}
        return llm

    # tool claims ok but does not change the pre-existing file -> not verified
    res_fake = run("update file", make_llm(), lambda n, a: {"ok": True, "output": "ok"},
                   budget=LoopBudget(max_steps=3, wall_s=5, tool_timeout_s=5),
                   paths_must_exist=[str(f)])
    assert res_fake.status != "verified", res_fake

    # real write changes the file -> verified
    def tool_real(name, args):
        if name == "fs_write":
            f.write_text(str((args or {}).get("content") or "after"), encoding="utf-8")
        return {"ok": True, "output": "ok"}
    res_real = run("update file", make_llm(), tool_real,
                   budget=LoopBudget(max_steps=3, wall_s=5, tool_timeout_s=5),
                   paths_must_exist=[str(f)])
    assert res_real.status == "verified", res_real


def test_allow_shell_contract_on_readonly_plans():
    for txt, kind in (
        ("De mi istrazi kako mozemo napravit nastavit nas alat web search za agente", "research"),
        ("Uporedi nas web search sa Parallel i Exa", "compare"),
        ("Sta je Python GIL?", "question"),
        ("Pregledaj fajl /tmp/a.py i reci sta radi", "code_read"),
    ):
        p = tp.classify(txt)
        assert p["kind"] == kind, (txt, p)
        assert p["allow_write"] is False, (txt, p)
        assert p["allow_shell"] is True, (txt, p)


def test_dsml_plain_retry_is_reachable_and_partial():
    root = Path(__file__).resolve().parents[2]
    src = (root / "gama_harness.py").read_text(encoding="utf-8") + "\n" + (
        root / "gama_core" / "web" / "post_impl.py").read_text(encoding="utf-8")
    block = src[src.index("# DSML_PLAIN_RETRY_V1"):src.index("# PAGED_LEAK_GUARD_V1")]
    assert 'and not out.get("partial")' not in block
    assert 'partial=True, error="model_invalid_tool_format"' in block
    assert 'out.update(ok=False, verified=False, partial=True' in block


def test_auto_test_uses_bounded_helper_and_phase_gates():
    root = Path(__file__).resolve().parents[2]
    src = (root / "gama_agent" / "loop.py").read_text(encoding="utf-8")
    assert "_bounded_tool_call(_atool, _aargs)" in src
    hsrc = (root / "gama_harness.py").read_text(encoding="utf-8") + "\n" + (
        root / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8")
    assert "PHASE_LOOP_V1" in hsrc and '_phase_ok = (str(_pl_ph.get("kind") or "") == "code_fix"' in hsrc
    assert "CODE_AUTO_VERIFY_V1" in hsrc and "_repo_edited and (not _ran)" in hsrc
    assert "FINISH_NOW_V1" in hsrc and "_finish_now_v" in hsrc
