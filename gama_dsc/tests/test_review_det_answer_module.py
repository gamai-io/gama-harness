# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_review_det_answer (offline, fake harness)."""
import types
from collections import deque

import pytest

import gama_harness as g
import gama_review_det_answer as m

BLOCK = "DETERMINISTICKI NALAZI\nfoo.py:12 problem\ntests: 5 passed"


def make_h(llm=None, claude=None, guard=True, emit_exc=False, deque_exc=False, sys_prompt="SYS"):
    calls = {"llm": [], "claude": [], "emit": [], "log": [], "guard": [], "sys": 0, "sess": []}
    q = deque()

    def llm_chat(msgs, timeout=None):
        calls["llm"].append((msgs, timeout))
        if isinstance(llm, Exception):
            raise llm
        return llm

    def claude_ask(ask, timeout=None):
        calls["claude"].append((ask, timeout))
        if isinstance(claude, Exception):
            raise claude
        return claude

    def guard_fn(o, block):
        calls["guard"].append((o, block))
        return guard(o, block) if callable(guard) else guard

    def emit(msg):
        calls["emit"].append(msg)
        if emit_exc:
            raise RuntimeError("emit")

    def sess(sid):
        calls["sess"].append(sid)
        if deque_exc:
            raise RuntimeError("dq")
        return q

    def sp():
        calls["sys"] += 1
        return sys_prompt

    h = types.SimpleNamespace(
        _review_answer_guard=guard_fn, _sess_deque=sess, _sys_prompt=sp,
        claude_ask=claude_ask, emit_gama=emit, llm_chat=llm_chat,
        log=lambda s: calls["log"].append(s))
    return h, calls, q


def rd_(**kw):
    d = {"block": BLOCK, "target": "foo.py", "tests": 5, "degraded": False}
    d.update(kw)
    return d


def ok(content):
    return {"ok": True, "message": {"content": content}}


def test_local_answer_passthrough():
    h, c, q = make_h(llm=ok("  Review: foo.py:12 bad  "))
    r = m.review_det_answer(h, "pregledaj", rd_(), sid="s1")
    assert r["say"] == "Review: foo.py:12 bad"
    assert r["model"] == "review_det:local"
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "review_det"
    assert r["review_det"] == {"target": "foo.py", "tests": 5, "degraded": False}
    assert r["evidence_sources"] == [BLOCK]
    assert r["trajectory"] == [{"tool": "review_det", "args": {}, "ok": True}]
    assert "review_fallback" not in r
    assert c["claude"] == []
    assert c["guard"] == [("Review: foo.py:12 bad", BLOCK)]


def test_llm_messages_and_sys_prompt():
    h, c, q = make_h(llm=ok("x"), sys_prompt="BASE")
    m.review_det_answer(h, "T", rd_())
    msgs, to = c["llm"][0]
    assert to == 60 and c["sys"] == 1
    assert msgs[0]["role"] == "system"
    assert msgs[0]["content"].startswith("BASE\nREVIEW_DETERMINISTIC_V1:")
    assert msgs[1]["role"] == "user"
    assert msgs[1]["content"].startswith("T\n\n" + BLOCK)
    assert "Zadatak: napravi code review" in msgs[1]["content"]


def test_sess_deque_updates_and_sid():
    h, c, q = make_h(llm=ok("ans"))
    m.review_det_answer(h, 42, rd_(), sid="abc")
    assert c["sess"] == ["abc"]
    assert list(q) == [{"role": "user", "content": "42"}, {"role": "assistant", "content": "ans"}]


def test_sid_default_none():
    h, c, q = make_h(llm=ok("ans"))
    m.review_det_answer(h, "t", rd_())
    assert c["sess"] == [None]


def test_sess_deque_exception_swallowed():
    h, c, q = make_h(llm=ok("ans"), deque_exc=True)
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == "ans"


def test_emit_and_log_calls():
    h, c, q = make_h(llm=ok("a\n  b   c"))
    m.review_det_answer(h, "t", rd_())
    assert c["emit"] == ["review_det a b c"]
    assert c["log"] == ["REVIEW_DETERMINISTIC_V1 via=review_det:local target=foo.py tests=5"]


def test_emit_truncated_120():
    h, c, q = make_h(llm=ok("w " * 200))
    m.review_det_answer(h, "t", rd_())
    assert len(c["emit"][0]) == len("review_det ") + 120


def test_emit_exception_swallowed():
    h, c, q = make_h(llm=ok("ans"), emit_exc=True)
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == "ans" and len(q) == 2


def test_guard_blocks_falls_to_evidence_only_no_claude():
    h, c, q = make_h(llm=ok("hallucinated 99 tests"), guard=False)
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == BLOCK
    assert r["model"] == "review_det:evidence_only"
    assert c["claude"] == []
    assert "review_fallback" not in r


@pytest.mark.parametrize("phrase", [
    "I can't review this", "Cannot review without code", "I don't have access",
    "do not have access", "please paste the code", "ne mogu pregledati", "Nemam pristup"])
def test_refusal_phrases_evidence_only(phrase):
    h, c, q = make_h(llm=ok(phrase))
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == BLOCK and r["model"] == "review_det:evidence_only"
    assert c["claude"] == []


def test_llm_not_ok_uses_claude_fallback():
    h, c, q = make_h(llm={"ok": False}, claude={"ok": True, "answer": " claude ans "})
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == "claude ans"
    assert r["model"] == "review_det:claude"
    assert r["review_fallback"] == "local_failed"
    assert c["claude"][0][1] == 60
    assert c["claude"][0][0].startswith("t\n\n" + BLOCK)
    assert c["log"][0].startswith("REVIEW_DETERMINISTIC_V1 via=review_det:claude")


def test_llm_exception_then_claude():
    h, c, q = make_h(llm=RuntimeError("boom"), claude={"ok": True, "answer": "ca"})
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == "ca" and r["review_fallback"] == "local_failed"


def test_llm_none_result_then_claude():
    h, c, q = make_h(llm=None, claude={"ok": True, "answer": "ca"})
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == "ca"


def test_llm_empty_content_then_claude():
    h, c, q = make_h(llm=ok("   "), claude={"ok": True, "answer": "ca"})
    assert m.review_det_answer(h, "t", rd_())["model"] == "review_det:claude"


def test_llm_message_none_then_claude():
    h, c, q = make_h(llm={"ok": True, "message": None}, claude={"ok": True, "answer": "ca"})
    assert m.review_det_answer(h, "t", rd_())["say"] == "ca"


def test_claude_not_ok_evidence_only_no_fallback_key():
    h, c, q = make_h(llm={"ok": False}, claude={"ok": False})
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == BLOCK and r["model"] == "review_det:evidence_only"
    assert "review_fallback" not in r


def test_claude_empty_answer_evidence_only():
    h, c, q = make_h(llm={"ok": False}, claude={"ok": True, "answer": "  "})
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == BLOCK and "review_fallback" not in r


def test_claude_exception_sets_fallback_truncated():
    h, c, q = make_h(llm={"ok": False}, claude=ValueError("x" * 300))
    r = m.review_det_answer(h, "t", rd_())
    assert r["say"] == BLOCK
    assert r["model"] == "review_det:evidence_only"
    assert r["review_fallback"] == "claude_err:" + "x" * 120


def test_rd_missing_optional_keys():
    h, c, q = make_h(llm=ok("ans"))
    r = m.review_det_answer(h, "t", {"block": BLOCK})
    assert r["review_det"] == {"target": None, "tests": None, "degraded": None}
    assert r["trajectory"] == [{"tool": "review_det", "args": {}, "ok": True}]
    assert c["log"][0].endswith("target=None tests=None")


def test_rd_trajectory_passthrough():
    traj = [{"tool": "x", "args": {"a": 1}, "ok": False}]
    h, c, q = make_h(llm=ok("ans"))
    assert m.review_det_answer(h, "t", rd_(trajectory=traj))["trajectory"] is traj


def test_rd_empty_trajectory_default():
    h, c, q = make_h(llm=ok("ans"))
    r = m.review_det_answer(h, "t", rd_(trajectory=[]))
    assert r["trajectory"] == [{"tool": "review_det", "args": {}, "ok": True}]


def test_rd_block_none_guard_gets_none_and_missing_block_raises():
    h, c, q = make_h(llm=ok("ans"))
    with pytest.raises(KeyError):
        m.review_det_answer(h, "t", {})
    with pytest.raises(TypeError):
        m.review_det_answer(h, "t", {"block": None})


def test_text_none_stringified():
    h, c, q = make_h(llm=ok("ans"))
    m.review_det_answer(h, None, rd_())
    assert c["llm"][0][0][1]["content"].startswith("None\n\n")
    assert q[0]["content"] == "None"


def test_wrapper_default_sid_none_and_forwarding(monkeypatch):
    seen = {}

    def fake(h, text, rd, sid=None):
        seen.update(h=h, text=text, rd=rd, sid=sid)
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "_review_det_answer_core", fake)
    rd = rd_()
    assert g._review_det_answer("t", rd) == {"ok": "sentinel"}
    assert seen["h"] is g and seen["sid"] is None and seen["rd"] is rd
    g._review_det_answer("t2", rd, sid="S")
    assert seen["sid"] == "S" and seen["text"] == "t2"
    g._review_det_answer("t3", rd, "pos")
    assert seen["sid"] == "pos"


def test_wrapper_end_to_end_with_patched_harness(monkeypatch):
    h, c, q = make_h(llm=ok("live ans"))
    for k in ("_review_answer_guard", "_sess_deque", "_sys_prompt", "claude_ask",
              "emit_gama", "llm_chat", "log"):
        monkeypatch.setattr(g, k, getattr(h, k), raising=False)
    r = g._review_det_answer("t", rd_(), sid="z")
    assert r["say"] == "live ans" and c["sess"] == ["z"]
