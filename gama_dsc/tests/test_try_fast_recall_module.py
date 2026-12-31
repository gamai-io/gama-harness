"""Offline characterization tests for gama_try_fast_recall.try_fast_recall and harness wrapper."""
import os
import re
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_try_fast_recall as mod  # noqa: E402

RECALL_RE = re.compile(r"(?i)(podsjeti\s+me|\bsjećaš\b|sje[cć]a[sš]\s+se|[sš]ta\s+znamo|\bznamo\b|\bradili\b|\bpretra[zž]i\b)")


def make_h(**over):
    h = types.SimpleNamespace()
    h._RECALL_RE = RECALL_RE
    h._re = re
    h.re = re
    h._mem_answer = lambda q, k: ""
    h._recall_entity = lambda t: ""
    h._recall_hits = lambda r: (r or {}).get("hits", []) if isinstance(r, dict) else []
    h._recall_relevant = lambda hit, ent: ent.lower() in str(hit).lower()
    h._recall_synthesize = lambda q, hits, ent: None
    h.calls = []

    def exec_tool(name, args):
        h.calls.append((name, args))
        return {"hits": h.hits}

    h.hits = []
    h.exec_tool = exec_tool
    h.logs = []
    h.log = lambda m: h.logs.append(m)
    h.try_eval_guard_v2 = lambda t: None
    for k, v in over.items():
        setattr(h, k, v)
    return h


def test_eval_guard_returns_value():
    h = make_h(try_eval_guard_v2=lambda t: {"ok": True, "say": "guard"})
    assert mod.try_fast_recall(h, "podsjeti me na x") == {"ok": True, "say": "guard"}
    assert h.calls == []


def test_eval_guard_exception_ignored():
    def boom(t):
        raise RuntimeError("x")
    h = make_h(try_eval_guard_v2=boom)
    r = mod.try_fast_recall(h, "podsjeti me na nešto")
    assert r["fastpath"] == "recall" and r["hits"] == 0


@pytest.mark.parametrize("t", ["Objasni mi podsjeti me", "kako radi znamo", "šta je znamo", "zašto znamo", "analiziraj radili"])
def test_explain_prefix_none(t):
    h = make_h()
    assert mod.try_fast_recall(h, t) is None
    assert h.calls == []


def test_memory_word_without_recall_phrase_none():
    h = make_h()
    assert mod.try_fast_recall(h, "memorija je puna") is None


def test_memory_word_with_recall_phrase_continues():
    h = make_h()
    r = mod.try_fast_recall(h, "podsjeti me iz memorije na ugovor")
    assert r is not None and h.calls


@pytest.mark.parametrize("t", ["šta znamo po memorij procesa", "ram memorija radili znamo", "memorija procesa znamo"])
def test_system_memory_none(t):
    h = make_h()
    assert mod.try_fast_recall(h, t) is None


def test_no_recall_match_none():
    h = make_h()
    assert mod.try_fast_recall(h, "hello world") is None
    assert h.calls == []


def test_none_text_none():
    assert mod.try_fast_recall(make_h(), None) is None


def test_whatsapp_short_owner():
    h = make_h()
    r = mod.try_fast_recall(h, "šta znamo whatsapp")
    assert r == {"ok": True, "say": "WhatsApp is not configured in this build.", "steps": 0,
                 "fastpath": "recall_owner", "trajectory": []}
    assert h.calls == []


def test_whatsapp_with_search_verb_goes_on():
    h = make_h()
    r = mod.try_fast_recall(h, "pretraži whatsapp")
    assert r["fastpath"] == "recall" and h.calls


def test_whatsapp_long_goes_on():
    h = make_h()
    r = mod.try_fast_recall(h, "šta znamo o whatsapp stvarima koje smo radili prošle sedmice ovdje")
    assert h.calls and r["fastpath"] == "recall"


def test_empty_honest_answer_and_log():
    h = make_h()
    r = mod.try_fast_recall(h, "šta znamo o ugovor")
    assert r["say"] == "No data in memory about: **šta znamo o ugovor**."
    assert r["steps"] == 0 and r["hits"] == 0 and r["query"] == "šta znamo o ugovor"
    assert r["trajectory"] == [{"tool": "memory_search", "args": {"query": "šta znamo o ugovor", "k": 3}, "ok": True}]
    assert h.calls == [("memory_search", {"query": "šta znamo o ugovor", "k": 3})]
    assert h.logs == ["RECALL_BRAINSEARCH_V1: nema relevantnog (q=šta znamo o ugovor)"]


def test_query_uses_entity_and_strips_prefix():
    h = make_h(_recall_entity=lambda t: "pretraži našu memoriju za Alfa")
    r = mod.try_fast_recall(h, "pretraži memoriju Alfa znamo")
    assert r["query"] == "Alfa"


def test_query_entity_fallback_when_strip_empty():
    h = make_h(_recall_entity=lambda t: "pretraži memoriju")
    r = mod.try_fast_recall(h, "pretraži memoriju")
    assert r["query"] == "pretraži memoriju"


def test_log_truncates_query_60():
    h = make_h()
    t = "pretraži " + "a" * 100
    mod.try_fast_recall(h, t)
    assert h.logs[0] == "RECALL_BRAINSEARCH_V1: nema relevantnog (q=%s)" % t[:60]


def test_mem_answer_local():
    h = make_h(_mem_answer=lambda q, k: "L" * 3000)
    r = mod.try_fast_recall(h, "šta znamo o ugovor")
    assert r["fastpath"] == "recall_local" and len(r["say"]) == 2500 and r["steps"] == 1
    assert r["trajectory"] == [{"tool": "fs_grep", "args": {"pattern": "šta znamo o ugovor"}, "ok": True}]
    assert h.logs == []


def test_mem_answer_args():
    seen = []
    h = make_h(_mem_answer=lambda q, k: seen.append((q, k)) or "")
    mod.try_fast_recall(h, "šta znamo o x")
    assert seen == [("šta znamo o x", 5)]


def test_non_dict_hits_filtered():
    h = make_h()
    h.hits = ["str", 3, None]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert r["hits"] == 0


def test_relevance_filter_with_entity():
    h = make_h(_recall_entity=lambda t: "alfa")
    h.hits = [{"ref": "a", "text": "Alfa projekt"}, {"ref": "b", "text": "nešto drugo"}]
    r = mod.try_fast_recall(h, "šta znamo o alfa")
    assert r["hits"] == 1
    assert "- a\n  Alfa projekt" in r["say"]
    assert "- b" not in r["say"]


def test_no_entity_no_filter_single_hit_format():
    h = make_h()
    h.hits = [{"ref": "r1", "text": "line1\nline2"}]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert r["say"] == "**Iz sjećanja (1 pogodaka):**\n- r1\n  line1 line2"
    assert r["steps"] == 0 and r["fastpath"] == "recall" and r["hits"] == 1


def test_hit_content_fallback_and_truncation():
    h = make_h()
    h.hits = [{"ref": None, "content": "c" * 500}]
    r = mod.try_fast_recall(h, "šta znamo o x")
    lines = r["say"].split("\n")
    assert lines[1] == "- " and lines[2] == "  " + "c" * 220


def test_more_than_three_hits_capped_without_synth():
    h = make_h()
    h.hits = [{"ref": str(i), "text": "t"} for i in range(5)]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert r["hits"] == 3 and r["say"].startswith("**Iz sjećanja (3 pogodaka):**")


def test_synth_called_with_args_and_result_shape():
    got = []

    def syn(q, hits, ent):
        got.append((q, len(hits), ent))
        return {"say": "S", "synth": True, "llm_ok": True, "llm_ms": 123}
    h = make_h(_recall_synthesize=syn)
    h.hits = [{"ref": str(i), "text": "t"} for i in range(6)]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert got == [("šta znamo o x", 6, "")]
    assert r == {"ok": True, "say": "S", "steps": 1, "fastpath": "recall_synth", "hits": 5,
                 "query": "šta znamo o x", "synth": True, "llm_ms": 123,
                 "trajectory": [{"tool": "memory_search", "args": {"query": "šta znamo o x", "k": 3}, "ok": True},
                                {"tool": "llm", "args": {"model": "deepseek-flash"}, "ok": True, "ms": 123}]}
    assert h.logs == ["RECALL_SYNTH_V1: hits=6 synth=True ms=123"]


def test_synth_without_llm_ok_no_llm_trajectory():
    h = make_h(_recall_synthesize=lambda q, hits, ent: {"say": "S", "synth": False, "llm_ok": False})
    h.hits = [{"ref": "a"}, {"ref": "b"}]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert r["fastpath"] == "recall" and r["synth"] is False and r["hits"] == 2
    assert len(r["trajectory"]) == 1 and r["llm_ms"] is None
    assert h.logs == ["RECALL_SYNTH_V1: hits=2 synth=False ms=None"]


def test_synth_none_falls_back_to_snippets():
    h = make_h()
    h.hits = [{"ref": "a", "text": "x"}, {"ref": "b", "text": "y"}]
    r = mod.try_fast_recall(h, "šta znamo o x")
    assert r["say"].startswith("**Iz sjećanja (2 pogodaka):**") and r["steps"] == 0


def test_single_hit_skips_synth():
    called = []
    h = make_h(_recall_synthesize=lambda *a: called.append(a))
    h.hits = [{"ref": "a"}]
    mod.try_fast_recall(h, "šta znamo o x")
    assert called == []


def test_exec_tool_exception_returns_none():
    def boom(n, a):
        raise RuntimeError("x")
    assert mod.try_fast_recall(make_h(exec_tool=boom), "šta znamo o x") is None


def test_synth_exception_returns_none():
    def boom(*a):
        raise RuntimeError("x")
    h = make_h(_recall_synthesize=boom)
    h.hits = [{"ref": "a"}, {"ref": "b"}]
    assert mod.try_fast_recall(h, "šta znamo o x") is None


def test_missing_dep_returns_attribute_error():
    h = make_h()
    del h.log
    with pytest.raises(AttributeError):
        mod.try_fast_recall(h, "šta znamo o x")


def test_wrapper_forwarding(monkeypatch):
    harness = pytest.importorskip("gama_harness")
    if getattr(harness.try_fast_recall, "__name__", "") != "try_fast_recall":
        pytest.skip("external profile overrides try_fast_recall")
    seen = []
    monkeypatch.setattr(harness, "try_fast_recall_core",
                        lambda ns, text: seen.append((ns, text)) or "sentinel")
    assert harness.try_fast_recall("abc") == "sentinel"
    assert seen == [(sys.modules["gama_harness"], "abc")]
