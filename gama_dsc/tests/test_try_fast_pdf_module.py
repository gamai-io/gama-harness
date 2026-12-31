"""Offline characterization tests for gama_try_fast_pdf.try_fast_pdf and harness wrapper g.try_fast_pdf."""
import os
import re
import types
import pytest

import gama_try_fast_pdf as m
import gama_harness as g

REQ = "Napravi PDF izvjestaj sa tabelom naslov Test dokument sa tekstom: Prvi dio."
SALES = "Napravi PDF izvjestaj o prodaji sa tabelom"


def _ns(tmp_path, off=False, rows=None, sql_exc=None, doc=None, pdf=None):
    calls = types.SimpleNamespace(doc=[], pdf=[], sql=[], logs=[])
    last = [None]

    def sql_rows(q):
        calls.sql.append(q)
        if sql_exc:
            raise sql_exc
        return rows or []

    def make_doc(kind, title, paras):
        calls.doc.append((kind, title, list(paras)))
        return doc if doc is not None else {"ok": True, "path": str(tmp_path / "x.docx")}

    def make_pdf(docx_path=None):
        calls.pdf.append(docx_path)
        return pdf if pdf is not None else {"ok": True, "file": str(tmp_path / "x.pdf")}

    ns = types.SimpleNamespace(
        DATA_DIR=str(tmp_path), _LAST_FILE=last,
        _PDF_MJESECI={1: "Januar", 2: "Februar"},
        _fastcheck=lambda s: s, _fastpath_off=lambda: off,
        _pdf_num=lambda n: "%.2f" % n, _re=re, _sql_rows=sql_rows,
        log=lambda s: calls.logs.append(s), make_doc=make_doc, make_pdf=make_pdf, os=os)
    ns.calls = calls
    return ns


def test_off_empty_nonpdf_none(tmp_path):
    assert m.try_fast_pdf(_ns(tmp_path, off=True), REQ) is None
    ns = _ns(tmp_path)
    assert m.try_fast_pdf(ns, "") is None
    assert m.try_fast_pdf(ns, None) is None
    assert m.try_fast_pdf(ns, "Napravi tabelu o prodaji") is None
    assert m.try_fast_pdf(ns, "pdf izvjestaj") is None
    assert ns.calls.doc == []


def test_rejects_send_numbers_codes(tmp_path):
    ns = _ns(tmp_path)
    assert m.try_fast_pdf(ns, REQ + " i posalji na mail") is None
    assert m.try_fast_pdf(ns, REQ + " 12345") is None
    assert m.try_fast_pdf(ns, REQ + " AB12") is None
    assert ns.calls.doc == []


def test_success_generic_title_body(tmp_path):
    ns = _ns(tmp_path)
    r = m.try_fast_pdf(ns, REQ)
    assert r["ok"] and r["fastpath"] == "pdf" and r["engine"] == "doc" and r["steps"] == 1
    f = str(tmp_path / "x.pdf")
    assert ns._LAST_FILE[0] == f
    assert "[FILE: %s]" % f in r["say"] and "/download?path=" + f in r["say"]
    assert r["trajectory"] == [{"tool": "make_pdf", "args": {"title": "Test dokument", "tabela": False}, "ok": True}]
    kind, title, paras = ns.calls.doc[0]
    assert kind == "docx" and title == "Test dokument"
    assert paras[0] == "Predmet: Test dokument." and paras[1] == "Prvi dio"
    assert any("nema brojcanih" in p for p in paras)
    assert ns.calls.sql == []


def test_default_title_and_o_title(tmp_path):
    ns = _ns(tmp_path)
    m.try_fast_pdf(ns, "Napravi PDF izvjestaj sa tabelom")
    assert ns.calls.doc[0][1] == "Izvještaj"
    assert ns.calls.doc[0][2][1].startswith("Izvještaj generisan")
    m.try_fast_pdf(ns, "Napravi PDF izvjestaj o zivotinjama sa tabelom")
    assert ns.calls.doc[1][1] == "Izvještaj o zivotinjama"


def test_sales_rows(tmp_path):
    ns = _ns(tmp_path, rows=[(1, 2, 100.5), (2, 3, "50"), ("x", 1, 1), (None, 1, 1)])
    r = m.try_fast_pdf(ns, SALES)
    paras = ns.calls.doc[0][2]
    assert len(ns.calls.sql) == 1 and r["trajectory"][0]["args"]["tabela"] is True
    assert "Januar | 2 | 100.50" in paras and "Februar | 3 | 50.00" in paras
    assert "UKUPNO | 5 | 150.50" in paras
    assert "Pregled po mjesecima" in paras
    assert any("ukupno 150.50 KM neto kroz 5 faktura" in p for p in paras)
    assert not any("nema brojcanih" in p for p in paras)


def test_sales_unknown_month_and_all_bad_rows(tmp_path):
    ns = _ns(tmp_path, rows=[(7, 1, 10)])
    m.try_fast_pdf(ns, SALES)
    assert "7 | 1 | 10.00" in ns.calls.doc[0][2]
    ns = _ns(tmp_path, rows=[("a", "b", "c")])
    m.try_fast_pdf(ns, SALES)
    assert "UKUPNO | 0 | 0.00" in ns.calls.doc[0][2]


def test_sales_empty_and_error_rows(tmp_path):
    for kw in ({"rows": []}, {"sql_exc": RuntimeError("db")}):
        ns = _ns(tmp_path, **kw)
        r = m.try_fast_pdf(ns, SALES)
        assert r["ok"]
        paras = ns.calls.doc[0][2]
        assert "Pregled po mjesecima" not in paras
        assert paras[-1] == "" or paras[-1]  # no table section
        assert not any("UKUPNO" in p for p in paras)


def test_make_doc_fail_none(tmp_path):
    for d in ({"ok": False}, None, {}):
        ns = _ns(tmp_path, doc=d if d is not None else {})
        if d is None:
            ns.make_doc = lambda *a, **k: None
        assert m.try_fast_pdf(ns, REQ) is None
        assert ns.calls.pdf == []


def test_make_pdf_fail_fallback_soffice(tmp_path, monkeypatch):
    import subprocess
    docx = tmp_path / "x.docx"
    ns = _ns(tmp_path, pdf={"ok": False})
    seen = {}

    def fake_run(cmd, **kw):
        seen["cmd"] = cmd
        out = tmp_path / "out"
        (out / "x.pdf").write_bytes(b"%PDF-abc")
        return None

    monkeypatch.setattr(subprocess, "run", fake_run)
    r = m.try_fast_pdf(ns, REQ)
    lp = str(tmp_path / "out" / "x.pdf")
    assert r["ok"] and ns._LAST_FILE[0] == lp and lp in r["say"]
    assert seen["cmd"][0] == "soffice" and seen["cmd"][-1] == str(docx)


def test_make_pdf_fail_fallback_fail(tmp_path, monkeypatch):
    import subprocess
    ns = _ns(tmp_path, pdf=None)
    ns.make_pdf = lambda docx_path=None: None
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)  # no output file
    assert m.try_fast_pdf(ns, REQ) is None
    assert ns._LAST_FILE[0] is None

    def boom(*a, **k):
        raise OSError("no soffice")

    monkeypatch.setattr(subprocess, "run", boom)
    assert m.try_fast_pdf(ns, REQ) is None


def test_exception_logged_truncated(tmp_path):
    ns = _ns(tmp_path)

    def bad(*a, **k):
        raise ValueError("x" * 500)

    ns.make_doc = bad
    assert m.try_fast_pdf(ns, REQ) is None
    assert len(ns.calls.logs) == 1
    assert ns.calls.logs[0].startswith("try_fast_pdf greska: ")
    assert len(ns.calls.logs[0]) == len("try_fast_pdf greska: ") + 140


def test_long_title_truncated(tmp_path):
    ns = _ns(tmp_path)
    m.try_fast_pdf(ns, "Napravi PDF izvjestaj sa tabelom naslov " + "a" * 100)
    assert len(ns.calls.doc[0][1]) <= 60


def test_wrapper_delegates(monkeypatch):
    if getattr(g.try_fast_pdf, "__name__", "") != "try_fast_pdf":
        pytest.skip("external profile overrides try_fast_pdf")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": "sentinel"}

    monkeypatch.setattr(g, "try_fast_pdf_core", fake)
    assert g.try_fast_pdf("hello") == {"ok": "sentinel"}
    assert seen["a"][0] is g and seen["a"][1] == "hello"
    assert g.try_fast_pdf_core is fake
