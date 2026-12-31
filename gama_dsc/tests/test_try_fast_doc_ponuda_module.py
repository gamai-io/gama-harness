"""Offline characterization tests for gama_try_fast_doc_ponuda.try_fast_doc_ponuda and the harness wrapper."""
import re
import sys
import types
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_doc_ponuda import try_fast_doc_ponuda  # noqa: E402

Q = "napravi Word sa tom ponudom"


def make_rec(**kw):
    rec = {
        "num": "P-7",
        "kupac": {"naziv": "Kupac d.o.o.", "konto": "2020", "mjesto": "Sarajevo"},
        "items": [
            {"code": "A1", "naziv": "Artikal", "jm": "KOM", "qty": 2, "vpc": "10.00"},
            {"code": "B2", "naziv": "Drugi", "qty": 1, "vpc": 5},
        ],
    }
    rec.update(kw)
    return rec


class Env:
    def __init__(self):
        self.logs = []
        self.doc_calls = []
        self.allowed = True
        self.rec = make_rec()
        self.sid_calls = 0
        self.last_get_args = []
        self.doc_ret = {"ok": True, "path": "/tmp/out.docx"}
        self.doc_exc = None


def make_h(env):
    h = types.SimpleNamespace()
    h._biz_fp_allowed = lambda: env.allowed

    def cur_sid():
        env.sid_calls += 1
        return "sid1"
    h._cur_sid_now = cur_sid
    h._f2 = lambda v: "%.2f" % float(v)
    h._folda = lambda s: s
    h._ponuda_dec = lambda v: Decimal(str(v))

    def last_get(sid):
        env.last_get_args.append(sid)
        return env.rec
    h._ponuda_last_get = last_get
    h._re = re
    h.log = lambda m: env.logs.append(m)

    def make_doc(**kw):
        env.doc_calls.append(kw)
        if env.doc_exc:
            raise env.doc_exc
        return env.doc_ret
    h.make_doc = make_doc
    return h


def run(env, text=Q):
    return try_fast_doc_ponuda(make_h(env), text)


# ---------- gates ----------

def test_profile_gate_blocks_before_anything():
    env = Env()
    env.allowed = False
    assert run(env) is None
    assert env.sid_calls == 0 and env.doc_calls == [] and env.logs == []


def test_no_doc_word_returns_none():
    env = Env()
    assert run(env, "napravi ponudu za kupca") is None
    assert env.doc_calls == []


def test_no_ponuda_word_and_no_last_returns_none():
    env = Env()
    env.rec = None
    assert run(env, "napravi word") is None


def test_no_ponuda_word_but_last_offer_exists_ok():
    env = Env()
    r = run(env, "napravi word dokument")
    assert r["ok"] is True and r["fastpath"] == "doc_ponuda"


def test_predracun_excel_matches():
    env = Env()
    r = run(env, "excel predracun molim")
    assert r["ok"] is True
    assert env.doc_calls[0]["kind"] == "xlsx"


def test_code_qty_pattern_returns_none():
    env = Env()
    assert run(env, "napravi word ponuda abc x 5") is None
    assert run(env, "word ponuda sifra: 12") is None
    assert env.doc_calls == []


def test_empty_last_offer_returns_none():
    env = Env()
    env.rec = None
    assert run(env) is None
    env.rec = {}
    assert run(env) is None
    assert env.doc_calls == []


def test_non_str_text_coerced():
    env = Env()
    assert run(env, 12345) is None  # no doc word
    assert run(env, ["word", "ponuda"]) is not None


def test_uppercase_text_lowered():
    env = Env()
    assert run(env, "NAPRAVI WORD PONUDU")["ok"] is True


# ---------- format detection ----------

def test_format_detection():
    for txt, kind in [("napravi word ponudu", "docx"), ("docx ponuda", "docx"),
                      ("dokument ponuda", "docx"), ("document ponuda", "docx"),
                      ("excel ponuda", "xlsx"), ("xlsx ponuda", "xlsx")]:
        env = Env()
        assert run(env, txt)["ok"], txt
        assert env.doc_calls[0]["kind"] == kind, txt


def test_pdf_alone_is_not_a_doc_trigger():
    env = Env()
    assert run(env, "napravi pdf ponudu") is None
    assert env.doc_calls == []


# ---------- make_doc args / rows ----------

def test_make_doc_args_and_rows():
    env = Env()
    run(env)
    kw = env.doc_calls[0]
    assert kw["kind"] == "docx"
    assert kw["title"] == "Ponuda P-7 — Kupac d.o.o."
    assert kw["cols"] == ["Sifra", "Naziv", "JM", "Kol.", "Cijena (KM)", "Iznos (KM)"]
    assert kw["paras"] == ["Kupac: Kupac d.o.o.", "Konto: 2020", "Mjesto: Sarajevo",
                           "Rok isporuke: po dogovoru", "Placanje: po dogovoru", ""]
    assert kw["rows"][0] == ["A1", "Artikal", "KOM", 2, "10.00", "20.00"]
    assert kw["rows"][1] == ["B2", "Drugi", "KOM", 1, "5.00", "5.00"]
    assert kw["rows"][2:] == [["", "", "", "", "UKUPNO bez PDV", "25.00"],
                              ["", "", "", "", "PDV 17%", "4.25"],
                              ["", "", "", "", "UKUPNO sa PDV", "29.25"]]
    assert env.last_get_args and set(env.last_get_args) == {"sid1"}


def test_rabat_applied():
    env = Env()
    env.rec = make_rec(rabat=10)
    run(env)
    kw = env.doc_calls[0]
    assert kw["rows"][0][4:] == ["9.00", "18.00"]
    assert kw["rows"][-3][-1] == "22.50"
    assert kw["rows"][-1][-1] == "26.33"
    assert kw["paras"][-2] == "Placanje: po dogovoru  |  Rabat: 10%"


def test_explicit_totals_override():
    env = Env()
    env.rec = make_rec(net="100", pdv="17", gross="117")
    r = run(env)
    kw = env.doc_calls[0]
    assert kw["rows"][-3][-1] == "100.00"
    assert kw["rows"][-2][-1] == "17.00"
    assert kw["rows"][-1][-1] == "117.00"
    assert "**117.00 KM**" in r["say"]


def test_bad_totals_fall_back_to_computed():
    env = Env()
    env.rec = make_rec(net="abc", pdv="1", gross="2")
    run(env)
    kw = env.doc_calls[0]
    assert kw["rows"][-3][-1] == "25.00"
    assert kw["rows"][-2][-1] == "4.25"
    assert kw["rows"][-1][-1] == "29.25"


def test_bad_item_values_default_zero():
    env = Env()
    env.rec = make_rec(items=[{"code": "X", "naziv": "n", "qty": "zz", "vpc": 3}])
    run(env)
    assert env.doc_calls[0]["rows"][0] == ["X", "n", "KOM", 0, "3.00", "0.00"]

    env = Env()
    env.rec = make_rec(items=[{"code": "X", "naziv": "n", "qty": 2, "vpc": "bad"}])
    run(env)
    assert env.doc_calls[0]["rows"][0][4:] == ["0.00", "0.00"]


def test_no_num_no_mjesto_unknown_customer():
    env = Env()
    env.rec = make_rec(num=None, kupac={}, items=[])
    r = run(env)
    kw = env.doc_calls[0]
    assert kw["title"] == "Ponuda — "
    assert kw["paras"] == ["Kupac: ?", "Konto: ?", "Rok isporuke: po dogovoru", "Placanje: po dogovoru", ""]
    assert kw["rows"] == [["", "", "", "", "UKUPNO bez PDV", "0.00"],
                          ["", "", "", "", "PDV 17%", "0.00"],
                          ["", "", "", "", "UKUPNO sa PDV", "0.00"]]
    assert r["ok"] and "Stavke: 0" in r["say"]
    assert r["say"].startswith("Dokument napravljen iz zadnje ponude — ")


# ---------- result shape ----------

def test_success_result_and_logging():
    env = Env()
    r = run(env)
    assert r == {
        "ok": True,
        "say": ("Dokument napravljen iz zadnje ponude P-7 — Kupac d.o.o.\nStavke: 2\n"
                "Ukupno sa PDV: **29.25 KM**\n[FILE: /tmp/out.docx]"),
        "steps": 1, "fastpath": "doc_ponuda", "file": "/tmp/out.docx", "files": ["/tmp/out.docx"],
        "trajectory": [{"tool": "make_doc",
                        "args": {"kind": "docx", "title": "Ponuda P-7 — Kupac d.o.o."},
                        "ok": True, "file": "/tmp/out.docx"}],
    }
    assert env.logs == ["DOC_PONUDA_FP_V1: /tmp/out.docx (2 stavki)"]


def test_make_doc_error_result():
    env = Env()
    env.doc_ret = {"ok": False, "err": "E" * 300}
    r = run(env)
    assert r == {"ok": False, "say": "Document not created: " + "E" * 200, "err": "E" * 200,
                 "steps": 0, "fastpath": "doc_ponuda", "trajectory": []}
    assert env.logs == []


def test_make_doc_returns_none_or_empty():
    for ret in (None, {}):
        env = Env()
        env.doc_ret = ret
        r = run(env)
        assert r["ok"] is False
        assert r["err"] == "None"
        assert r["say"] == "Document not created: None"


def test_make_doc_ok_without_path():
    env = Env()
    env.doc_ret = {"ok": True}
    r = run(env)
    assert r["ok"] is True and r["file"] is None and r["files"] == [None]
    assert "[FILE: None]" in r["say"]


def test_make_doc_exception_returns_none_and_logs():
    env = Env()
    env.doc_exc = RuntimeError("boom " + "x" * 300)
    assert run(env) is None
    assert len(env.logs) == 1
    assert env.logs[0].startswith("DOC_PONUDA_FP_V1 greska: boom")
    assert len(env.logs[0]) == len("DOC_PONUDA_FP_V1 greska: ") + 150


def test_bad_rabat_returns_none():
    env = Env()
    env.rec = make_rec(rabat="notnum")
    assert run(env) is None
    assert env.logs and env.logs[0].startswith("DOC_PONUDA_FP_V1 greska:")


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_doc_ponuda import try_fast_doc_ponuda as try_fast_doc_ponuda_core" in src
    assert ("def try_fast_doc_ponuda(text):\n"
            "    return try_fast_doc_ponuda_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding():
    env = Env()
    h = make_h(env)
    mod = types.ModuleType("fake_harness_doc_ponuda")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_doc_ponuda_core = try_fast_doc_ponuda
    exec("def try_fast_doc_ponuda(text):\n"
         "    return try_fast_doc_ponuda_core(sys.modules[__name__], text)\n", mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_doc_ponuda(Q)
        assert r["fastpath"] == "doc_ponuda" and r["ok"]
        assert env.doc_calls[0]["kind"] == "docx"
        assert mod.try_fast_doc_ponuda("zdravo") is None
        mod._biz_fp_allowed = lambda: False
        assert mod.try_fast_doc_ponuda(Q) is None
    finally:
        sys.modules.pop(mod.__name__, None)
