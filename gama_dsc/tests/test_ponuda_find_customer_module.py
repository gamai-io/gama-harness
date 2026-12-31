"""Offline characterization tests for gama_ponuda_find_customer.ponuda_find_customer and harness wrapper."""
import re
import types
import unicodedata

import gama_harness as g
import gama_ponuda_find_customer as mod


def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


class _Var:
    def __init__(self, v="sid1", exc=False):
        self.v, self.exc = v, exc

    def get(self):
        if self.exc:
            raise LookupError("no ctx")
        return self.v


def _row(konto="10001", naziv="ACME d.o.o.", adr="Ulica 1", mj="Sarajevo", mat="123", tel="061", pdv=1):
    return (konto, naziv, adr, mj, mat, tel, pdv)


def _ns(**kw):
    store = {}
    queries = []
    rows = kw.pop("rows", {})  # callable or list

    def _sql(q):
        queries.append(q)
        if isinstance(rows, Exception):
            raise rows
        if callable(rows):
            return rows(q)
        return list(rows)

    def _get(sid):
        return kw.pop("last", None) if "last" in kw else store.get(sid)

    def _set(sid, v):
        store[sid] = v
        store["_calls"] = store.get("_calls", 0) + 1

    ns = types.SimpleNamespace(
        _CUR_SID_V=kw.pop("sid", _Var()),
        _PONUDA_BRAND_TOK=kw.pop("brand", re.compile(r"^(graco|wagner)$", re.I)),
        _PONUDA_STOP=kw.pop("stop", {"za", "i", "ponuda"}),
        _folda=kw.pop("folda", _fold),
        _last_cust_get=kw.pop("getter", _get),
        _last_cust_set=kw.pop("setter", _set),
        _ponuda_customer_phrases=kw.pop("phrases", lambda raw: [raw] if raw else []),
        _ponuda_sql=_sql,
        _re=re,
    )
    ns.store, ns.queries = store, queries
    return ns


def test_isti_kupac_reuses_last():
    ns = _ns()
    ns.store["sid1"] = {"konto": "1", "naziv": "X"}
    r = mod.ponuda_find_customer(ns, "ponuda za isti kupac")
    assert r == {"konto": "1", "naziv": "X", "ok": True}
    assert r is not ns.store["sid1"]
    assert ns.queries == []


def test_istog_kupca_and_prethodni_variants():
    for txt in ("za istog kupca", "PRETHODNI kupac", "prethodnog kupac"):
        ns = _ns()
        ns.store["sid1"] = {"konto": "9"}
        assert mod.ponuda_find_customer(ns, txt)["ok"] is True


def test_isti_kupac_sid_error_uses_none():
    seen = []
    ns = _ns(sid=_Var(exc=True), getter=lambda sid: seen.append(sid) or {"konto": "5"})
    r = mod.ponuda_find_customer(ns, "isti kupac")
    assert seen == [None] and r == {"konto": "5", "ok": True}


def test_isti_kupac_no_last_falls_through():
    ns = _ns(phrases=lambda raw: [], getter=lambda sid: None)
    assert mod.ponuda_find_customer(ns, "isti kupac") == {"ok": False, "err": "customer not found"}


def test_isti_kupac_getter_exception_falls_through():
    def boom(sid):
        raise RuntimeError("x")
    ns = _ns(getter=boom, phrases=lambda raw: [])
    assert mod.ponuda_find_customer(ns, "isti kupac")["ok"] is False


def test_konto_lookup_success_returns_dict_and_no_last_set():
    ns = _ns(rows=lambda q: [_row("12345", "Firma", pdv=0)])
    r = mod.ponuda_find_customer(ns, "ponuda za 12345")
    assert r == {"ok": True, "konto": "12345", "naziv": "Firma", "adresa": "Ulica 1",
                 "mjesto": "Sarajevo", "matbroj": "123", "telefon": "061", "nosyspdv": 0}
    assert "= '12345'" in ns.queries[0]
    assert "_calls" not in ns.store


def test_konto_lookup_limits_to_four_and_skips_empty():
    ns = _ns(rows=lambda q: [], phrases=lambda raw: [])
    mod.ponuda_find_customer(ns, "11111 22222 33333 44444 55555 123")
    assert len(ns.queries) == 4


def test_konto_short_row_ignored():
    ns = _ns(rows=lambda q: [("1", "n")] if "= '12345'" in q and "LIKE" not in q else [],
             phrases=lambda raw: [])
    assert mod.ponuda_find_customer(ns, "12345")["ok"] is False


def test_konto_sql_error_falls_to_phrases():
    calls = []

    def rows(q):
        calls.append(q)
        if len(calls) == 1:
            raise RuntimeError("db")
        return [_row("1", "Acme")]
    ns = _ns(rows=rows, phrases=lambda raw: ["Acme"])
    r = mod.ponuda_find_customer(ns, "12345 acme")
    assert r["ok"] is True and r["konto"] == "1"


def test_no_phrases_not_found():
    ns = _ns(phrases=lambda raw: [])
    assert mod.ponuda_find_customer(ns, "") == {"ok": False, "err": "customer not found"}
    assert mod.ponuda_find_customer(ns, None) == {"ok": False, "err": "customer not found"}


def test_phrase_success_sets_last_and_shape():
    ns = _ns(rows=[_row("1", "Acme d.o.o.", pdv="da")], phrases=lambda raw: ["Acme"])
    r = mod.ponuda_find_customer(ns, "acme")
    assert r == {"ok": True, "konto": "1", "naziv": "Acme d.o.o.", "adresa": "Ulica 1",
                 "mjesto": "Sarajevo", "matbroj": "123", "telefon": "061", "nosyspdv": 1}
    assert ns.store["sid1"] == r


def test_nosyspdv_normalization():
    for v, exp in ((1, 1), ("1", 1), (" TRUE ", 1), ("Da", 1), ("y", 1), (0, 0), ("ne", 0), (None, 0)):
        ns = _ns(rows=[_row(pdv=v)], phrases=lambda raw: ["Acme"])
        assert mod.ponuda_find_customer(ns, "x")["nosyspdv"] == exp


def test_quote_escaped_in_query():
    ns = _ns(rows=[], phrases=lambda raw: ["O'Brien"])
    mod.ponuda_find_customer(ns, "x")
    assert "O''Brien" in ns.queries[0]
    assert "Latin1_General_CI_AI" in ns.queries[0]


def test_candidates_capped_at_six():
    ns = _ns(rows=[], phrases=lambda raw: ["c%d" % i for i in range(10)])
    mod.ponuda_find_customer(ns, "x")
    assert len(ns.queries) == 6


def test_sql_empty_not_found():
    ns = _ns(rows=[], phrases=lambda raw: ["Acme"])
    assert mod.ponuda_find_customer(ns, "x") == {"ok": False, "err": "customer not found"}
    assert "_calls" not in ns.store


def test_sql_error_in_phrase_stage_propagates():
    ns = _ns(rows=RuntimeError("db down"), phrases=lambda raw: ["Acme"])
    try:
        mod.ponuda_find_customer(ns, "x")
        assert False, "expected raise"
    except RuntimeError as e:
        assert "db down" in str(e)


def test_zero_score_not_found():
    ns = _ns(rows=[_row("1", "Zzz")], phrases=lambda raw: ["Acme Corp"])
    assert mod.ponuda_find_customer(ns, "x")["err"] == "customer not found"


def test_diacritics_case_insensitive_match():
    ns = _ns(rows=[_row("1", "ŠUŠNJAR Commerce")], phrases=lambda raw: ["susnjar"])
    r = mod.ponuda_find_customer(ns, "x")
    assert r["ok"] is True and r["naziv"] == "ŠUŠNJAR Commerce"


def test_multiple_rows_best_score_wins():
    rows = [_row("1", "Graco Tech"), _row("2", "ACME Trade")]
    ns = _ns(rows=rows, phrases=lambda raw: ["ACME Graco"])
    r = mod.ponuda_find_customer(ns, "x")
    # primary token ACME -> startswith bonus
    assert r["ok"] is True and r["konto"] == "2"


def test_brand_and_stop_tokens_filtered():
    # tokens: "za" stop, "Graco" brand -> only "Acme" counts
    ns = _ns(rows=[_row("1", "Acme"), _row("2", "Graco za")], phrases=lambda raw: ["za Graco Acme"])
    r = mod.ponuda_find_customer(ns, "x")
    # primary = 'za' (first token) ; neither starts with 'za' except row 2 "Graco za" no -> Acme score 1.0
    assert r["konto"] == "1"


def test_all_tokens_filtered_scores_zero():
    ns = _ns(rows=[_row("1", "Graco")], phrases=lambda raw: ["za graco"])
    # toks empty -> sc 0.0; primary 'za' no match -> not found
    assert mod.ponuda_find_customer(ns, "x")["ok"] is False


def test_ambiguous_tie():
    ns = _ns(rows=[_row("1", "Acme A"), _row("2", "Acme B")], phrases=lambda raw: ["Acme"])
    r = mod.ponuda_find_customer(ns, "x")
    assert r["ok"] is False
    assert r["err"] == "customer is ambiguous:Acme A (1), Acme B (2)"


def test_ambiguous_names_capped_at_four():
    rows = [_row(str(i), "Acme %d" % i) for i in range(6)]
    ns = _ns(rows=rows, phrases=lambda raw: ["Acme"])
    r = mod.ponuda_find_customer(ns, "x")
    assert r["err"].count("(") == 4


def test_same_konto_duplicates_not_ambiguous():
    ns = _ns(rows=[_row("1", "Acme"), _row("1", "Acme")], phrases=lambda raw: ["Acme"])
    assert mod.ponuda_find_customer(ns, "x")["ok"] is True


def test_last_set_exception_swallowed_and_sid_none_on_error():
    seen = []

    def setter(sid, v):
        seen.append(sid)
        raise RuntimeError("x")
    ns = _ns(rows=[_row()], phrases=lambda raw: ["Acme"], setter=setter, sid=_Var(exc=True))
    assert mod.ponuda_find_customer(ns, "x")["ok"] is True
    assert seen == [None]


def test_wrapper_forwarding(monkeypatch):
    seen = {}

    def fake(h, raw):
        seen["a"] = (h, raw)
        return {"ok": True, "tag": 1}
    monkeypatch.setattr(g, "_ponuda_find_customer_core", fake)
    assert g._ponuda_find_customer("abc") == {"ok": True, "tag": 1}
    assert seen["a"][0] is g and seen["a"][1] == "abc"


def test_wrapper_live_isti_kupac(monkeypatch):
    monkeypatch.setattr(g, "_last_cust_get", lambda sid: {"konto": "7"})
    assert g._ponuda_find_customer("isti kupac") == {"konto": "7", "ok": True}
