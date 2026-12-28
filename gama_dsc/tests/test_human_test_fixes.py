"""Regression tests for bugs found in the 2026-12-28 30-minute human test."""
import json

import gama_harness as g
import gama_ctx


def test_otp_mask_masks_real_codes_but_keeps_test_ids():
    cases = {
        "Tvoj kod: 123456": "Tvoj kod: ***",
        "OTP 4821 ok": "OTP *** ok",
        "kod je 998877.": "kod je ***.",
        "auth code: 1234": "auth code: ***",
        "kod testa je TURSKA-2026-ALFA": "kod testa je TURSKA-2026-ALFA",
        "testni-kod-TURSKA-2026-ALFA": "testni-kod-TURSKA-2026-ALFA",
        "TURSKA-2026-ALFA / 4719": "TURSKA-2026-ALFA / 4719",
    }
    for src, want in cases.items():
        assert g._otp_mask(src) == want, (src, g._otp_mask(src))


def test_numeric_claim_gate_skips_context_recall_and_recall_fastpath():
    text = "Bez alata: koji je kod testa i kontrolni broj koje sam ti rekao na početku razgovora? Koliko je 2^20 * 3 - 7^5?"
    say = "**Kod testa:** TURSKA-2026-ALFA, kontrolni broj 4719. 2^20 * 3 - 7^5 = 3.128.921."
    out = {"say": say, "engine": "agent", "verified": False, "trajectory": []}
    res = g._numeric_claim_gate(text, dict(out))
    assert res["say"] == say
    assert not res.get("numeric_claim_fixed")
    # recall fastpath must also bypass
    out2 = {"say": say, "engine": "agent", "fastpath": "recall_local", "verified": False}
    res2 = g._numeric_claim_gate("Koji je glavni grad Australije? 431380", dict(out2))
    assert res2["say"] == say


def test_tool_modes_keep_30_and_expose_subagent_trio():
    for mode in ("general", "code"):
        tools = g._TOOL_MODE_LISTS[mode]
        assert len(tools) == 30, (mode, len(tools))
        assert len(set(tools)) == 30, (mode, "duplicates")
        for need in ("subagent", "subagent_batch", "subagent_bg", "subagent_status"):
            assert need in tools, (mode, need)
    # existing code-mode tools remain available
    for need in ("fs_read", "shell", "test_run", "worktree"):
        assert need in g._TOOL_MODE_CODE


def test_can_write_tools_respects_toolset():
    tok = g._TOOLSET_V.set({"fs_read", "shell", "subagent"})
    old_raw = getattr(g._TOOLSPEC_TLS, "raw", None)
    try:
        g._TOOLSPEC_TLS.raw = None
        assert g._can_write_tools() is False
        g._TOOLSET_V.set({"fs_read", "fs_write"})
        assert g._can_write_tools() is True
    finally:
        g._TOOLSPEC_TLS.raw = old_raw
        g._TOOLSET_V.reset(tok)


def test_no_progress_stop_does_not_trip_on_todo_write_updates():
    # todo_write with items counts as a mutation (progress)
    prev, streak, stop = g._no_progress_update(None, 0, "todo_write", {"items": [{"text": "a", "status": "todo"}]},
                                               {"ok": True, "items": [{"text": "a", "status": "done"}]}, mutated=True)
    assert stop is False and streak == 0
    # even without mutated flag, semantic streak must not stop state tools
    state = None
    streak = 0
    for i in range(4):
        state, streak, stop = g._no_progress_update(
            state, streak, "todo_write",
            {"items": [{"text": "a", "status": "todo" + str(i)}]},
            {"ok": True, "items": [{"text": "a", "status": "todo"}]}, mutated=False)
        assert stop is False, (i, streak)


def test_compaction_preserves_tools_used_anchor():
    msgs = [
        {"role": "system", "content": "SYS " + "x" * 500},
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "", "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "web_search", "arguments": "{}"}},
            {"id": "c2", "type": "function", "function": {"name": "subagent_batch", "arguments": "{}"}},
        ]},
        {"role": "tool", "tool_call_id": "c1", "name": "web_search", "content": "R" * 3000},
        {"role": "tool", "tool_call_id": "c2", "name": "subagent_batch", "content": "S" * 3000},
        {"role": "assistant", "content": "done " + "y" * 1500},
        {"role": "user", "content": "koje alate si koristio? " + "z" * 1500},
    ]
    out, stats = gama_ctx.compact(msgs, max_chars=1200, keep_recent=1, hard_limit=True)
    blob = "\n".join(str(m.get("content") or "") for m in out if isinstance(m, dict))
    assert "TOOLS_USED_THIS_SESSION" in blob
    assert "web_search" in blob and "subagent_batch" in blob
    # original messages are not mutated in place
    assert any("R" * 100 in str(m.get("content") or "") for m in msgs)


def test_tool_request_never_uses_explain_fastpath(monkeypatch):
    def _boom(*a, **k):
        raise AssertionError("explain fastpath must not call LLM for tool-request prompts")
    monkeypatch.setattr(g, "llm_chat_stream", _boom)
    monkeypatch.setattr(g, "llm_chat", _boom)
    prompts = [
        "Koristi subagent alat SA sandbox='restricted' da pošalješ pod-zadatak: 'Dokaži kratko da je sqrt(2) iracionalan i izračunaj 47*89'. Zatim sumiraj nalaz subagenta i dodaj svoju provjeru.",
        "VAŽNO: koristi tačno alat `subagent_batch` (ne obični `subagent`) da pošalješ dva taska paralelno: (1) 'Izračunaj 19*23 i vrati broj', (2) 'Navedi 3 okeana'. Spoji rezultate.",
        "Koristi subagent alat da pošalješ pod-zadatak: 'Dokaži kratko da je sqrt(2) iracionalan i izračunaj 47*89'. Zatim sumiraj nalaz subagenta i dodaj svoju provjeru.",
    ]
    for p in prompts:
        assert g.try_fast_explain(p, sid="test-sid") is None, p
