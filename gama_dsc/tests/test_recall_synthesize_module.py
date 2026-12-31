"""Offline characterization tests for gama_recall_synthesize.recall_synthesize and harness wrapper."""
import re
import sys
import types

import pytest

from gama_recall_synthesize import recall_synthesize


class FakeTime:
    def __init__(self, step=0.25):
        self.t = 100.0
        self.step = step

    def time(self):
        v = self.t
        self.t += self.step
        return v


def make_h(llm=None, snippets=None, step=0.25):
    h = types.SimpleNamespace()
    h.logs = []
    h.llm_calls = []
    h.snip_calls = []

    def _nt_llm(prompt, **kw):
        h.llm_calls.append((prompt, kw))
        if isinstance(llm, Exception):
            raise llm
        return llm

    def _recall_snippets(hits, n):
        h.snip_calls.append((hits, n))
        return snippets

    h._nt_llm = _nt_llm
    h._recall_snippets = _recall_snippets
    h._re = re
    h.log = h.logs.append
    h.time = FakeTime(step)
    return h


HITS = [
    {"ref": "doc1", "text": "Alpha fact"},
    {"ref": "memory_search", "content": "Beta\nfact"},
    {"ref": "doc1", "text": "dup"},
    {"ref": "doc2", "text": "Gamma"},
]


def test_empty_and_unusable_hits_return_none_without_llm():
    h = make_h({"ok": True, "text": "x"})
    assert recall_synthesize(h, "q", []) is None
    assert recall_synthesize(h, "q", [{"ref": "a"}, {"text": ""}, {"text": None, "content": None}]) is None
    assert h.llm_calls == []


def test_none_hits_raises():
    with pytest.raises(TypeError):
        recall_synthesize(make_h(), "q", None)


def test_q_none_without_ent_raises_on_success_path():
    h = make_h({"ok": True, "text": "- a"})
    with pytest.raises(TypeError):
        recall_synthesize(h, None, HITS)


def test_q_none_with_ent_ok():
    h = make_h({"ok": True, "text": "- a"})
    r = recall_synthesize(h, None, HITS, "Ent")
    assert r["say"].startswith("**Šta znamo o Ent:**")


def test_q_empty_without_ent():
    h = make_h({"ok": True, "text": "- a"})
    r = recall_synthesize(h, "", HITS)
    assert r["say"].startswith("**Šta znamo o :**")


@pytest.mark.parametrize("ent,shown", [(None, "myq"), ({}, "myq"), ("", "myq"), ("Ent", "Ent")])
def test_ent_variants(ent, shown):
    h = make_h({"ok": True, "text": "- a\n- b"})
    r = recall_synthesize(h, "myq", HITS, ent)
    assert r["say"].startswith("**Šta znamo o %s:**" % shown)
    assert "o: %s\n" % shown in h.llm_calls[0][0]


def test_ent_nonempty_dict_stringified():
    h = make_h({"ok": True, "text": "- a"})
    r = recall_synthesize(h, "q", HITS, {"k": 1})
    assert "{'k': 1}" in r["say"]


def test_q_truncated_in_say_but_not_prompt():
    h = make_h({"ok": True, "text": "- a"})
    q = "z" * 100
    r = recall_synthesize(h, q, HITS)
    assert "o %s:**" % ("z" * 60) in r["say"]
    assert q in h.llm_calls[0][0]


def test_prompt_and_llm_kwargs():
    h = make_h({"ok": True, "text": "- a"})
    hits = HITS + [{"ref": "e", "text": "E"}, {"ref": "f", "text": "F"}]
    recall_synthesize(h, "q", hits)
    p, kw = h.llm_calls[0]
    assert kw == {"timeout": 20.0, "max_tokens": 380, "temperature": 0.1}
    assert "[doc1] Alpha fact" in p and "[memory_search] Beta fact" in p
    assert "[e] E" in p and "[f] F" not in p  # only first 5 hits (4 + e)
    assert "NEMA PODATKA" in p


def test_text_truncated_and_ref_default():
    h = make_h({"ok": True, "text": "- a"})
    recall_synthesize(h, "q", [{"text": "x" * 500}])
    p = h.llm_calls[0][0]
    assert "[?] " + "x" * 400 in p and "x" * 401 not in p


def test_success_bullets_and_refs():
    h = make_h({"ok": True, "text": "• - one\n- two\n- three\n- four\nnoise"})
    r = recall_synthesize(h, "q", HITS)
    assert r == {
        "ok": True,
        "say": "**Šta znamo o q:**\n- one\n- two\n- three\n_Izvori: doc1, doc2_",
        "synth": True, "llm_ms": 250, "llm_ok": True,
    }
    assert h.logs == [] and h.snip_calls == []


def test_no_refs_suffix_when_only_placeholders():
    h = make_h({"ok": True, "text": "- a"})
    r = recall_synthesize(h, "q", [{"ref": "memory_search", "text": "t"}, {"text": "u"}])
    assert "Izvori" not in r["say"]


def test_refs_capped_at_three():
    hits = [{"ref": "r%d" % i, "text": "t"} for i in range(5)]
    h = make_h({"ok": True, "text": "- a"})
    assert recall_synthesize(h, "q", hits)["say"].endswith("_Izvori: r0, r1, r2_")


def test_prose_converted_to_three_sentences():
    h = make_h({"ok": True, "text": "First one. Second one!\nThird? Fourth."})
    r = recall_synthesize(h, "q", HITS)
    assert r["say"].startswith("**Šta znamo o q:**\n- First one.\n- Second one!\n- Third?\n")
    assert "Fourth" not in r["say"]


def test_nema_podatka_case_insensitive_q80():
    h = make_h({"ok": True, "text": "nema podatka"})
    r = recall_synthesize(h, "q" * 100, HITS)
    assert r == {
        "ok": True,
        "say": "NO DATA — memory has insufficient information about: **%s**." % ("q" * 80),
        "synth": True, "llm_ms": 250, "llm_ok": True,
    }


def test_nema_podatka_uses_ent():
    r = recall_synthesize(make_h({"ok": True, "text": "NEMA PODATKA"}), "q", HITS, "Ent")
    assert "**Ent**" in r["say"]


@pytest.mark.parametrize("resp", [
    None, {}, {"ok": False, "err": "boom"}, {"ok": True, "text": "   "},
    {"ok": True, "text": None}, {"ok": False, "text": "- a"},
])
def test_llm_failure_fallback_snippets(resp):
    h = make_h(resp, snippets="- s1\n- s2")
    r = recall_synthesize(h, "q", HITS)
    assert r == {"ok": True, "say": "**Iz sjećanja (bez sinteze):**\n- s1\n- s2",
                 "synth": False, "llm_ms": 250, "llm_ok": False}
    assert h.snip_calls == [(HITS, 2)]
    assert len(h.logs) == 1 and h.logs[0].startswith("RECALL_SYNTH_V1: LLM pao (")


def test_llm_failure_err_logged_truncated():
    h = make_h({"ok": False, "err": "e" * 300}, snippets="s")
    recall_synthesize(h, "q", HITS)
    assert h.logs == ["RECALL_SYNTH_V1: LLM pao (%s) -> top-2 snippeta" % ("e" * 120)]


def test_llm_raises_logged_and_truncated():
    h = make_h(TimeoutError("t" * 400), snippets="s")
    r = recall_synthesize(h, "q", HITS)
    assert r["synth"] is False and r["llm_ok"] is False
    assert h.logs == ["RECALL_SYNTH_V1: LLM pao (%s) -> top-2 snippeta" % ("t" * 120)]


@pytest.mark.parametrize("fb", [None, ""])
def test_failure_and_empty_snippets_returns_none(fb):
    h = make_h({"ok": False}, snippets=fb)
    assert recall_synthesize(h, "q", HITS) is None
    assert len(h.logs) == 1


def test_no_bullets_after_parse_uses_snippets_llm_ok_true():
    h = make_h({"ok": True, "text": "•\n*"}, snippets="snip")
    r = recall_synthesize(h, "q", HITS)
    assert r == {"ok": True, "say": "**Iz sjećanja (bez sinteze):**\nsnip",
                 "synth": False, "llm_ms": 250, "llm_ok": True}
    assert h.logs == []


def test_no_bullets_after_parse_and_no_snippets_none():
    h = make_h({"ok": True, "text": "•\n*"}, snippets=None)
    assert recall_synthesize(h, "q", HITS) is None


def test_llm_ms_from_fake_clock():
    h = make_h({"ok": True, "text": "- a"}, step=1.5)
    assert recall_synthesize(h, "q", HITS)["llm_ms"] == 1500


def test_wrapper_default_ent_and_forwarding(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake_core(harness, q, hits, ent=None):
        seen.update(harness=harness, q=q, hits=hits, ent=ent)
        return "R"

    monkeypatch.setattr(gh, "_recall_synthesize_core", fake_core)
    assert gh._recall_synthesize("q", ["h"]) == "R"
    assert seen["harness"] is sys.modules[gh.__name__]
    assert seen["ent"] is None and seen["q"] == "q" and seen["hits"] == ["h"]
    gh._recall_synthesize("q2", [], ent="E")
    assert seen["ent"] == "E"
    gh._recall_synthesize("q3", [], "pos")
    assert seen["ent"] == "pos"
