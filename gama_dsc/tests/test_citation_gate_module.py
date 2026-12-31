# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_citation_gate."""
import json as _json
import re
import types

import gama_citation_gate as cgm
import gama_harness as g

NOTE = "\n\n⚠️ _Nisam potvrdio navedeni izvor iz alata (ne prikazujem neprovjeren citat)._"
NOTRACE = "\n\n⚠️ _Nisam provjerio izvor: nijedan alat nije koristen u ovom odgovoru._"


def make_h(logs=None, cite=("citat", "source", "link:", "http")):
    logs = [] if logs is None else logs
    return types.SimpleNamespace(_CLAIM_CITE=cite, _re=re, json=_json, log=logs.append), logs


def gate(say, traj, text=None, **kw):
    h, logs = make_h(**kw)
    return cgm.citation_gate(h, say, traj, text=text), logs


def web(url, tool="web_fetch", ok=True):
    return {"tool": tool, "ok": ok, "result": "page " + url}


def test_no_cite_marker_passthrough():
    out, logs = gate("obican odgovor", [web("https://a.com")])
    assert out == "obican odgovor" and logs == []


def test_none_and_empty_say():
    assert gate(None, [])[0] == ""
    assert gate("", None)[0] == ""


def test_no_traj_cite_no_question_returns_say():
    assert gate("source: nesto", [])[0] == "source: nesto"
    assert gate("source: nesto", None, text="bla")[0] == "source: nesto"


def test_no_traj_question_without_cite_adds_warning():
    out, _ = gate("odgovor", [], text="Navedi izvor")
    assert out == "odgovor" + NOTRACE


def test_no_traj_question_with_cite_returns_say():
    assert gate("source: x", [], text="navedi izvor")[0] == "source: x"


def test_traj_non_dicts_ignored():
    out, _ = gate("odgovor", ["x", 1, None], text="source?")
    assert out == "odgovor" + NOTRACE


def test_text_none_vs_explicit_question():
    assert gate("plain", [web("https://a.com")], text=None)[0] == "plain"
    assert gate("plain", [web("https://a.com")], text="citiraj")[0] == "plain"


def test_url_in_web_trace_kept():
    say = "Izvor: https://a.com/x"
    out, logs = gate(say, [web("https://a.com/x")])
    assert out == say and logs == []


def test_url_fragment_and_trailing_punct_normalized():
    say = "Vidi https://a.com/x#sec."
    assert gate(say, [web("https://a.com/x")])[0] == say


def test_unverified_source_line_removed_and_logged():
    say = "Tekst\nIzvor: https://evil.com/p\nKraj"
    out, logs = gate(say, [web("https://a.com")])
    assert out == "Tekst\nKraj" + NOTE
    assert logs == ["CITATION_GATE_V1: uklonjeno 1 nepotvrdjenih citata"]


def test_unverified_plain_url_replaced():
    say = "Pogledaj https://evil.com/p ovdje"
    out, logs = gate(say, [web("https://a.com")])
    # standalone link rewrite is discarded when no citation line was removed
    assert out == say and logs == []


def test_plain_url_rewrite_materializes_with_removed_citation():
    say = "Izvor: https://bad.com\nVidi https://evil.com/p"
    out, logs = gate(say, [web("https://a.com")])
    assert out == "Vidi [link nije provjeren]" + NOTE
    assert "evil.com" not in out and logs == ["CITATION_GATE_V1: uklonjeno 1 nepotvrdjenih citata"]


def test_unverified_plain_url_kept_with_mem_tool():
    say = "Pogledaj https://evil.com/p"
    traj = [{"tool": "memory_search", "ok": True}]
    assert gate(say, traj)[0] == say


def test_blockquote_removed_when_only_failed_tools():
    say = "A\n> citat jedan\nB"
    out, logs = gate(say, [{"tool": "web_fetch", "ok": False}])
    assert out == "A\nB" + NOTE
    assert len(logs) == 1


def test_blockquote_kept_with_other_tool():
    say = "A\n> citat jedan\nB"
    assert gate(say, [{"tool": "fs_read", "ok": True}])[0] == say


def test_quote_with_unverified_url_removed():
    say = "> citat https://evil.com\nok"
    out, logs = gate(say, [web("https://a.com")])
    assert out == "ok" + NOTE and len(logs) == 1


def test_multiple_removed_count():
    say = "izvor: https://x.com/1\nsource - https://y.com/2\nkeep"
    out, logs = gate(say, [web("https://a.com")])
    assert out == "keep" + NOTE
    assert logs == ["CITATION_GATE_V1: uklonjeno 2 nepotvrdjenih citata"]


def test_doi_and_path_citations_kept_with_ok_tool():
    say = "Izvor: doi:10.1000/182\nCitat: /etc/hosts"
    assert gate(say, [{"tool": "fs_read", "ok": True}])[0] == say


def test_doi_source_line_removed_without_ok_tool():
    say = "Izvor: doi:10.1000/182\nkeep"
    out, _ = gate(say, [{"tool": "fs_read", "ok": False}], text="navedi izvor")
    assert out == "keep" + NOTE


def test_url_present_in_other_tool_dump_ok():
    say = "Vidi https://a.com/doc"
    traj = [{"tool": "web_search", "ok": True, "result": "see https://a.com/doc"}]
    assert gate(say, traj)[0] == say


def test_non_web_trace_url_flagged():
    say = "Link: https://a.com/doc\nIzvor: https://bad.com"
    out, _ = gate(say, [{"tool": "grep", "ok": True, "out": "nothing"}])
    assert "Link: [link nije provjeren]" in out and NOTE in out


def test_inputs_not_mutated():
    traj = [web("https://a.com")]
    snap = _json.dumps(traj)
    say = "Izvor: https://evil.com\nx"
    gate(say, traj)
    assert _json.dumps(traj) == snap and say == "Izvor: https://evil.com\nx"


def test_exception_returns_original_say():
    class Boom:
        def __iter__(self):
            raise RuntimeError("x")

    h, _ = make_h()
    assert cgm.citation_gate(h, "citat x", Boom()) == "citat x"


def test_missing_harness_attr_raises():
    try:
        cgm.citation_gate(types.SimpleNamespace(), "x", [])
        raised = False
    except AttributeError:
        raised = True
    assert raised


def test_log_exception_returns_say():
    def boom(m):
        raise RuntimeError("log fail")

    h = types.SimpleNamespace(_CLAIM_CITE=("citat",), _re=re, json=_json, log=boom)
    say = "izvor: https://evil.com\nx"
    assert cgm.citation_gate(h, say, [web("https://a.com")]) == say


def test_wrapper_delegates_with_harness_module(monkeypatch):
    calls = []

    def fake(h, say, traj, text=None):
        calls.append((h, say, traj, text))
        return "SENT"

    monkeypatch.setattr(g, "_citation_gate_core", fake)
    assert g._citation_gate("s", [1], "q") == "SENT"
    assert g._citation_gate("s2", []) == "SENT"
    assert calls[0] == (g, "s", [1], "q")
    assert calls[1][3] is None


def test_wrapper_text_kwarg_forwarded(monkeypatch):
    seen = {}

    def fake(h, s, t, text=None):
        seen["text"] = text
        return s

    monkeypatch.setattr(g, "_citation_gate_core", fake)
    g._citation_gate("s", [], text="navedi")
    assert seen["text"] == "navedi"


def test_wrapper_live_log_and_patched_cite(monkeypatch):
    logs = []
    monkeypatch.setattr(g, "log", logs.append)
    monkeypatch.setattr(g, "_CLAIM_CITE", ("zzmark",))
    assert g._citation_gate("citat x", [web("https://a.com")]) == "citat x"
    out = g._citation_gate("zzmark\n> q", [{"tool": "web_fetch", "ok": False}])
    assert out == "zzmark" + NOTE
    assert logs == ["CITATION_GATE_V1: uklonjeno 1 nepotvrdjenih citata"]


def test_wrapper_real_end_to_end():
    assert g._citation_gate("hello", []) == "hello"
    assert g._citation_gate("hello", [], "navedi izvor") == "hello" + NOTRACE
