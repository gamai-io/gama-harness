# -*- coding: utf-8 -*-
"""Characterization tests for extracted gama_intent_guard (offline, fake harness)."""
import os
import re
import sys
import types

import pytest

import gama_harness as g
import gama_intent_guard as igm


def make_h(tmp_path, files=None, node="n1", internal=False, llm=None, search=None,
           doc_path="DOC", pdf=None):
    calls = {"doc": [], "pdf": [], "llm": [], "search": [], "files": []}

    def make_doc(kind, title, paras):
        calls["doc"].append((kind, title, paras))
        return {"path": doc_path} if doc_path else {}

    def make_pdf(docx_path=None):
        calls["pdf"].append(docx_path)
        return pdf

    def eg_files_in(folder):
        calls["files"].append(folder)
        return (files or [], node)

    def llm_chat(msgs, model=None, timeout=None):
        calls["llm"].append((msgs, model, timeout))
        if isinstance(llm, Exception):
            raise llm
        return llm

    def web_search(q, n):
        calls["search"].append((q, n))
        if isinstance(search, Exception):
            raise search
        return search

    h = types.SimpleNamespace(
        DATA_DIR=str(tmp_path), _LAST_FILE=[None], _eg_files_in=eg_files_in,
        _folda=lambda s: s, _internal_signal=lambda t: internal, _re=re,
        llm_chat=llm_chat, make_doc=make_doc, make_pdf=make_pdf, os=os,
        web_search=web_search)
    h.calls = calls
    return h


def test_empty_and_invalid(tmp_path):
    h = make_h(tmp_path)
    assert igm.eval_intent_guard(h, "") is None
    assert igm.eval_intent_guard(h, "   ") is None
    assert igm.eval_intent_guard(h, None) is None
    assert igm.eval_intent_guard(h, "nothing relevant here") is None
    h._folda = lambda s: 1 / 0
    assert igm.eval_intent_guard(h, "pdf napravi") is None


def test_non_str_text(tmp_path):
    h = make_h(tmp_path)
    assert igm.eval_intent_guard(h, 123) is None


def test_pdf_success(tmp_path):
    h = make_h(tmp_path, pdf={"ok": True, "file": "/x/a.pdf"})
    r = igm.eval_intent_guard(h, 'napravi pdf "Moj naslov" tekstom: Zdravo   svijete.')
    assert r["ok"] is True and r["fastpath"] == "eval_pdf" and r["engine"] == "doc"
    assert r["file"] == "/x/a.pdf" and r["files"] == ["/x/a.pdf"] and r["steps"] == 1
    assert "[FILE: /x/a.pdf]" in r["say"] and "/download?path=/x/a.pdf" in r["say"]
    assert r["trajectory"] == [{"tool": "make_pdf", "args": {"title": "Moj naslov"}, "ok": True}]
    assert h.calls["doc"] == [("docx", "Moj naslov", ["Zdravo svijete"])]
    assert h.calls["pdf"] == ["DOC"]
    assert h._LAST_FILE[0] == "/x/a.pdf"


def test_pdf_default_body_and_naslov(tmp_path):
    h = make_h(tmp_path, pdf={"ok": True, "file": "f.pdf"})
    r = igm.eval_intent_guard(h, "kreiraj pdf naslovom: Izvjestaj")
    assert r["fastpath"] == "eval_pdf"
    assert h.calls["doc"][0][1:] == ("Izvjestaj", ["Dokument je napravljen na zahtjev korisnika."])


def test_pdf_last_file_failure_ignored(tmp_path):
    h = make_h(tmp_path, pdf={"ok": True, "file": "f.pdf"})
    h._LAST_FILE = None
    r = igm.eval_intent_guard(h, 'napravi pdf "Naslov"')
    assert r["fastpath"] == "eval_pdf"


def test_pdf_no_title_or_send_falls_through(tmp_path):
    h = make_h(tmp_path, pdf={"ok": True, "file": "f.pdf"})
    assert igm.eval_intent_guard(h, "napravi pdf bez naslova") is None
    assert igm.eval_intent_guard(h, 'napravi pdf "Naslov" i posalji mail') is None
    assert h.calls["doc"] == []


def test_pdf_fallback_soffice(tmp_path, monkeypatch):
    import subprocess
    h = make_h(tmp_path, pdf={"ok": False}, doc_path=str(tmp_path / "d.docx"))
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        (tmp_path / "out").mkdir(exist_ok=True)
        (tmp_path / "out" / "d.pdf").write_text("x")
    monkeypatch.setattr(subprocess, "run", fake_run)
    r = igm.eval_intent_guard(h, 'napravi pdf "Test"')
    assert r["fastpath"] == "eval_pdf"
    assert r["file"] == os.path.join(str(tmp_path), "out", "d.pdf")
    assert seen["cmd"][0] == "soffice"


def test_pdf_fallback_fails(tmp_path, monkeypatch):
    import subprocess
    h = make_h(tmp_path, pdf=None, doc_path=str(tmp_path / "d.docx"))

    def boom(*a, **k):
        raise OSError("no soffice")
    monkeypatch.setattr(subprocess, "run", boom)
    assert igm.eval_intent_guard(h, 'napravi pdf "T"') is None


def test_pdf_no_doc_path(tmp_path):
    h = make_h(tmp_path, doc_path=None)
    assert igm.eval_intent_guard(h, 'napravi pdf "T"') is None
    assert h.calls["pdf"] == []


def test_pdf_make_doc_exception_swallowed(tmp_path):
    h = make_h(tmp_path)
    h.make_doc = lambda *a: 1 / 0
    assert igm.eval_intent_guard(h, 'napravi pdf "T"') is None


def test_list_files_success(tmp_path):
    files = ["f%d.txt" % i for i in range(12)]
    h = make_h(tmp_path, files=files, node="pc1")
    r = igm.eval_intent_guard(h, "izlistaj fajlove u C:\\Data\\Docs")
    assert r["ok"] is True and r["fastpath"] == "eval_list" and r["steps"] == 1
    assert r["files"] == files[:10]
    assert r["say"].startswith("Files in C:\\Data\\Docs (12 total, first 10):\n- f0.txt")
    assert "f10.txt" not in r["say"]
    assert r["trajectory"] == [{"tool": "hc:pc1", "args": {"cmd": "dir C:\\Data\\Docs"}, "ok": True}]
    assert h.calls["files"] == ["C:\\Data\\Docs"]


def test_list_files_empty(tmp_path):
    h = make_h(tmp_path, files=[])
    r = igm.eval_intent_guard(h, "popis fajlova D:/tmp")
    assert r["ok"] is False and r["fastpath"] == "eval_list" and r["trajectory"] == []
    assert "D:/tmp" in r["say"] and "Cannot list" in r["say"]


def test_list_files_helper_exception_falls_through(tmp_path):
    h = make_h(tmp_path)
    h._eg_files_in = lambda f: 1 / 0
    assert igm.eval_intent_guard(h, "listaj fajlove C:\\x") is None


def test_list_without_drive_falls_through(tmp_path):
    h = make_h(tmp_path, files=["a"])
    assert igm.eval_intent_guard(h, "izlistaj fajlove") is None


def test_sql_example(tmp_path):
    r = igm.eval_intent_guard(make_h(tmp_path), "daj primjer sql upita")
    assert r["fastpath"] == "eval_sql_example" and r["ok"] and r["trajectory"] == []
    assert "SELECT TOP 5" in r["say"]


def test_regex_email(tmp_path):
    h = make_h(tmp_path)
    r = igm.eval_intent_guard(h, "napisi regex za email adrese")
    assert r["fastpath"] == "eval_regex" and "EMAIL_RE" in r["say"]
    assert igm.eval_intent_guard(h, "popravi regex za email u /a/b.py") is None


def test_ponuda_info(tmp_path):
    h = make_h(tmp_path)
    r = igm.eval_intent_guard(h, "kako izgleda ponuda?")
    assert r["fastpath"] == "eval_ponuda_info" and "PDV 17%" in r["say"]
    assert igm.eval_intent_guard(h, "kreiraj ponudu, kako izgleda") is None


def test_brendovi(tmp_path):
    r = igm.eval_intent_guard(make_h(tmp_path), "koje brendove prodajete")
    assert r["fastpath"] == "eval_brendovi" and "Graco" in r["say"]
    assert r["trajectory"] == []


SEARCH = {"results": [{"title": "T1", "snippet": "<b>S1</b>", "url": "u1"},
                      {"title": "T2", "desc": "D2", "url": "u2"}]}


def test_web_llm_success(tmp_path):
    h = make_h(tmp_path, search=SEARCH, llm={"message": {"content": " Odgovor. "}})
    r = igm.eval_intent_guard(h, "pretrazi koliko je visok Everest u 2 recenice")
    assert r["fastpath"] == "eval_web" and r["say"] == "Odgovor." and r["ok"]
    assert r["trajectory"] == [{"tool": "web_search", "args": {"q": "koliko je visok Everest"}, "ok": True}]
    assert h.calls["search"] == [("koliko je visok Everest", 6)]
    msgs, model, timeout = h.calls["llm"][0]
    assert model is None and timeout == 45
    assert "- T1: S1 (u1)" in msgs[1]["content"] and "- T2: D2 (u2)" in msgs[1]["content"]


def test_web_llm_say_key(tmp_path):
    h = make_h(tmp_path, search=SEARCH, llm={"say": "via say"})
    assert igm.eval_intent_guard(h, "search python language")["say"] == "via say"


def test_web_llm_failure_variants(tmp_path):
    for llm in (None, {}, {"message": {"content": ""}}, RuntimeError("x"), TimeoutError("t")):
        h = make_h(tmp_path, search=SEARCH, llm=llm)
        r = igm.eval_intent_guard(h, "guglaj python language")
        assert r["fastpath"] == "eval_web"
        assert r["say"].startswith("Rezultati pretrage za 'python language':\n- T1: S1 (u1)")
        assert r["trajectory"][0]["ok"] is True


def test_web_search_fail_or_empty(tmp_path):
    for s in (RuntimeError("down"), None, {"results": []}):
        h = make_h(tmp_path, search=s, llm={"say": "never"})
        r = igm.eval_intent_guard(h, "google python language")
        assert r["say"] == "Rezultati pretrage za 'python language':\nno results"
        assert r["trajectory"][0]["ok"] is False
        assert h.calls["llm"] == []


def test_web_guards(tmp_path):
    h = make_h(tmp_path, search=SEARCH, llm={"say": "x"})
    assert igm.eval_intent_guard(h, "pretrazi abc") is None  # too short
    assert igm.eval_intent_guard(h, "pretrazi memoriju o python") is None
    assert igm.eval_intent_guard(h, "pretrazi python i napravi excel") is None
    assert igm.eval_intent_guard(h, "pretrazi notion stranicu") is None
    h2 = make_h(tmp_path, search=SEARCH, internal=True)
    assert igm.eval_intent_guard(h2, "pretrazi python language") is None
    assert h.calls["search"] == [] and h2.calls["search"] == []


def test_wrapper_forwards(monkeypatch):
    if getattr(g.eval_intent_guard, "__name__", "") != "eval_intent_guard":
        pytest.skip("external profile overrides eval_intent_guard")
    seen = {}

    def fake(harness, text, sid=None):
        seen.update(h=harness, text=text, sid=sid)
        return {"ok": 1}
    monkeypatch.setattr(g, "eval_intent_guard_core", fake)
    assert g.eval_intent_guard("hello", "sid9") == {"ok": 1}
    assert seen["h"] is sys.modules[g.__name__] and seen["text"] == "hello" and seen["sid"] == "sid9"
    g.eval_intent_guard("x")
    assert seen["sid"] is None
