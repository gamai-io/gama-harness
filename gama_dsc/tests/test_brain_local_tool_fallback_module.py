"""Offline characterization tests for gama_brain_local_tool_fallback.brain_local_tool_fallback and harness wrapper."""
import contextvars
import os
import re
import sys
import types

import pytest

import gama_brain_local_tool_fallback as m
import gama_harness as g

NO_HIT = "Nema lokalnog pogotka (mozak :8065 trenutno ne odgovara)."


def _ms(monkeypatch, recall):
    stub = types.ModuleType("gama_memory_service")
    stub.recall = recall
    monkeypatch.setitem(sys.modules, "gama_memory_service", stub)
    return stub


def _h(tmp_path, own=True, uid="u1", sid=None, scope_exc=None):
    cv = contextvars.ContextVar("sid", default="")
    if sid is not None:
        cv.set(sid)

    def scope():
        if scope_exc:
            raise scope_exc
        return own, uid, "scope"

    return types.SimpleNamespace(_CUR_SID_V=cv, _GAMA_AGENTS_DIR=str(tmp_path), _folda=lambda s: s,
                                 _mem_scope=scope, _re=re, os=os)


def _write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_return_shape_no_hits(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    r = m.brain_local_tool_fallback(_h(tmp_path), "nistaaa", 3)
    assert r == {"ok": True, "count": 0, "text": NO_HIT, "say": NO_HIT, "hits": [],
                 "via": "brain_local_fallback", "degraded": True, "verified": False,
                 "note": "memory service timeout — answer from local memory"}


@pytest.mark.parametrize("q", [None, ""])
def test_empty_q_no_hits(tmp_path, monkeypatch, q):
    _ms(monkeypatch, lambda *a, **kw: [])
    r = m.brain_local_tool_fallback(_h(tmp_path), q)
    assert r["ok"] is True and r["count"] == 0 and r["hits"] == []


def test_k_validation(tmp_path, monkeypatch):
    seen = []

    def rec(q, sid="", k=0, allow_pii=False):
        seen.append(k)
        return []

    _ms(monkeypatch, rec)
    h = _h(tmp_path)
    m.brain_local_tool_fallback(h, "x", 0)
    m.brain_local_tool_fallback(h, "x", None)
    m.brain_local_tool_fallback(h, "x", -4)
    m.brain_local_tool_fallback(h, "x", 7)
    assert seen == [5, 5, 1, 7]
    r = m.brain_local_tool_fallback(h, "x", "abc")
    assert r["ok"] is False and r["via"] == "brain_local_fallback"
    assert r["err"].startswith("brain_local_fallback: ")


def test_memory_scope_error_returns_err(tmp_path):
    r = m.brain_local_tool_fallback(_h(tmp_path, scope_exc=RuntimeError("boom")), "q")
    assert r == {"ok": False, "err": "brain_local_fallback: boom", "via": "brain_local_fallback"}


def test_err_truncated(tmp_path):
    r = m.brain_local_tool_fallback(_h(tmp_path, scope_exc=RuntimeError("x" * 500)), "q")
    assert len(r["err"]) == len("brain_local_fallback: ") + 120


def test_memory_service_hits_and_forwarding(tmp_path, monkeypatch):
    calls = []

    def rec(q, sid="", k=0, allow_pii=False):
        calls.append((q, sid, k, allow_pii))
        return [{"value": "  " + "a" * 1000, "type": "pref", "id": 7, "score": 0.9},
                {"value": "   ", "id": 8},
                {"value": "kratko", "id": 9}]

    _ms(monkeypatch, rec)
    r = m.brain_local_tool_fallback(_h(tmp_path, sid="S1"), "pitanje", 4)
    assert calls == [("pitanje", "S1", 4, False)]
    assert r["count"] == 2
    assert r["hits"][0] == {"kind": "pref", "ref": "memory:7", "text": "a" * 900, "score": 0.9,
                            "status": "local_memory"}
    assert r["hits"][1]["kind"] == "fact" and r["hits"][1]["ref"] == "memory:9"
    assert r["text"] == "- " + "a" * 400 + "\n- kratko"
    assert r["say"] == r["text"]


def test_limit_truncates_service_hits(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [{"value": "v%d" % i, "id": i} for i in range(6)])
    r = m.brain_local_tool_fallback(_h(tmp_path), "q", 2)
    assert r["count"] == 6  # count reflects pre-slice _out length
    assert r["text"] == "- v0\n- v1"
    assert len(r["hits"]) == 2


@pytest.mark.parametrize("q,exp", [("koji je email kupca", True), ("Telefon", True), ("pallet stock", False),
                                   ("tel", True), ("klijent X", True)])
def test_pii_gating(tmp_path, monkeypatch, q, exp):
    calls = []
    _ms(monkeypatch, lambda q, sid="", k=0, allow_pii=False: calls.append(allow_pii) or [])
    m.brain_local_tool_fallback(_h(tmp_path), q)
    assert calls == [exp]


def test_sid_getter_failure_defaults_empty(tmp_path, monkeypatch):
    calls = []
    _ms(monkeypatch, lambda q, sid="", k=0, allow_pii=False: calls.append(sid) or [])
    h = _h(tmp_path)
    h._CUR_SID_V = object()  # no .get
    m.brain_local_tool_fallback(h, "q")
    assert calls == [""]


def test_memory_service_exception_falls_to_files(tmp_path, monkeypatch):
    def rec(*a, **kw):
        raise RuntimeError("down")

    _ms(monkeypatch, rec)
    f = _write(tmp_path / "memory" / "a.md", "skladiste paleta lokacija A1\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "skladiste paleta")
    assert r["count"] == 1
    assert r["hits"][0]["ref"] == "%s:1" % f
    assert r["hits"][0]["kind"] == "memory" and r["hits"][0]["score"] == 1.0


def test_service_hits_skip_file_search(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [{"value": "svc", "id": 1}])
    _write(tmp_path / "memory" / "a.md", "skladiste paleta\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "skladiste paleta")
    assert r["count"] == 1 and r["hits"][0]["ref"] == "memory:1"


def test_file_filters_and_scope_own(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    mem = tmp_path / "memory"
    _write(mem / "ok.md", "Q: skladiste paleta\nA: skladiste paleta\nsid: skladiste paleta\n"
                          "tags: skladiste paleta\n| skladiste paleta |\n- | skladiste paleta\n"
                          "---\nsamo skladiste\n\nprava skladiste paleta linija\n")
    _write(mem / "private" / "p.md", "skladiste paleta privatno\n")
    _write(mem / "sessions" / "s.md", "skladiste paleta sesija\n")
    _write(mem / "transakcije" / "t.md", "skladiste paleta transakcija\n")
    _write(mem / "x.txt", "skladiste paleta txt\n")
    r = m.brain_local_tool_fallback(_h(tmp_path, own=True), "skladiste paleta", 10)
    assert r["count"] == 1
    assert r["hits"][0]["ref"] == "%s:10" % (mem / "ok.md")
    assert r["text"] == "- prava skladiste paleta linija"


def test_file_scope_user_only_private_dir(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    _write(tmp_path / "memory" / "pub.md", "skladiste paleta javno\n")
    mine = _write(tmp_path / "memory" / "private" / "user" / "u1" / "n.md", "skladiste paleta moje\n")
    _write(tmp_path / "memory" / "private" / "user" / "u2" / "n.md", "skladiste paleta tudje\n")
    r = m.brain_local_tool_fallback(_h(tmp_path, own=False, uid="u1"), "skladiste paleta", 10)
    assert [x["ref"] for x in r["hits"]] == ["%s:1" % mine]


def test_missing_memroot(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    r = m.brain_local_tool_fallback(_h(tmp_path, own=False, uid="nobody"), "skladiste paleta")
    assert r["ok"] is True and r["count"] == 0 and r["hits"] == []


def test_stopwords_only_query_no_search(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    _write(tmp_path / "memory" / "a.md", "koji kako the\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "koji kako the")
    assert r["count"] == 0


def test_single_token_query(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    f = _write(tmp_path / "memory" / "a.md", "nista\nrijetkarijec ovdje\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "RijetkaRijec")
    assert [x["ref"] for x in r["hits"]] == ["%s:2" % f]


def test_ranking_and_limit(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    _write(tmp_path / "memory" / "a.md", "alfa bravo\nalfa bravo charlie\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "alfa bravo charlie", 5)
    assert r["hits"][0]["text"] == "alfa bravo charlie"
    assert r["hits"][1]["text"] == "alfa bravo"
    r1 = m.brain_local_tool_fallback(_h(tmp_path), "alfa bravo charlie", 1)
    assert r1["count"] == 1 and len(r1["hits"]) == 1
    assert r1["hits"][0]["text"] == "alfa bravo charlie"


def test_line_truncation(tmp_path, monkeypatch):
    _ms(monkeypatch, lambda *a, **kw: [])
    _write(tmp_path / "memory" / "a.md", "alfa bravo " + "z" * 1200 + "\n")
    r = m.brain_local_tool_fallback(_h(tmp_path), "alfa bravo")
    assert len(r["hits"][0]["text"]) == 900
    assert len(r["text"]) == 2 + 400


def test_subprocess_error_swallowed(tmp_path, monkeypatch):
    import subprocess
    _ms(monkeypatch, lambda *a, **kw: [])
    _write(tmp_path / "memory" / "a.md", "alfa bravo\n")

    def boom(*a, **kw):
        raise subprocess.TimeoutExpired("rg", 2)

    monkeypatch.setattr(subprocess, "run", boom)
    r = m.brain_local_tool_fallback(_h(tmp_path), "alfa bravo")
    assert r["ok"] is True and r["count"] == 0


def test_wrapper_default_and_keyword_forwarding(monkeypatch):
    seen = []

    def core(h, q, k=5):
        seen.append((h, q, k))
        return {"ok": True}

    monkeypatch.setattr(g, "_brain_local_tool_fallback_core", core)
    assert g._brain_local_tool_fallback("abc") == {"ok": True}
    assert g._brain_local_tool_fallback("abc", k=9) == {"ok": True}
    assert g._brain_local_tool_fallback("abc", 3) == {"ok": True}
    mod = sys.modules[g.__name__]
    assert seen == [(mod, "abc", 5), (mod, "abc", 9), (mod, "abc", 3)]
