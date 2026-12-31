"""Offline characterization tests for gama_route_v2.route_v2 and harness wrapper g._route_v2."""
import re
import types

import pytest

import gama_route_v2 as rv
import gama_harness as g


def _ns(**over):
    logs, calls = [], []

    def mk(name, ret=None):
        def f(*a, **k):
            calls.append(name)
            return ret
        return f

    d = dict(
        _artikal_full=lambda code: [],
        _artikal_say=lambda rows, codes, naslov="": "%s:%s:%s" % (naslov, rows, codes),
        _biz_fp_allowed=lambda: True,
        _cur_sid_now=lambda: "sid1",
        _db_from_text=lambda t: "appdb",
        _fastpath_off=lambda: False,
        _folda=lambda s: s,
        _local_sql=lambda q, db=None: None,
        _looks_compound=lambda s: False,
        _ponuda_compare_req=lambda s: False,
        _ponuda_context_req=lambda s: False,
        _ponuda_drop_req=lambda s: False,
        _ponuda_has_items_hint=lambda s: False,
        _ponuda_info_req=lambda s: False,
        _ponuda_last_get=lambda sid: None,
        _re=re,
        _single_intent=lambda s: True,
        _sql_fp_allowed=lambda s: True,
        _truncate=lambda s, n: s[:n],
        log=lambda m: logs.append(m),
    )
    for n in ("capital_pct", "doc", "freeapi", "kontiraj", "qr", "remote", "research", "sistem", "web"):
        d["try_fast_" + n] = mk(n)
    d.update(over)
    ns = types.SimpleNamespace(**d)
    ns.logs, ns.calls = logs, calls
    return ns


def _rec(ns, name, ret):
    def f(raw):
        ns.calls.append(name)
        if isinstance(ret, Exception):
            raise ret
        return ret
    setattr(ns, "try_fast_" + name, f)


def test_fastpath_off():
    assert rv.route_v2(_ns(_fastpath_off=lambda: True), "qr kod") is None


def test_folda_raises_returns_none():
    def boom(s):
        raise ValueError("x")
    ns = _ns(_folda=boom)
    assert rv.route_v2(ns, "qr kod") is None
    assert ns.logs == [] and ns.calls == []


def test_non_string_text_is_str_converted():
    seen = []
    ns = _ns(_looks_compound=lambda s: seen.append(s) or False)
    assert rv.route_v2(ns, 123) is None
    assert seen == ["123"]


def test_compound_logs_and_returns_none():
    ns = _ns(_looks_compound=lambda s: True)
    assert rv.route_v2(ns, "x" * 200) is None
    assert ns.logs == ["COMPOUND -> agent loop (bez fastpatha): " + "x" * 80]
    assert ns.calls == []


def test_not_single_intent_returns_none():
    ns = _ns(_single_intent=lambda s: False)
    _rec(ns, "qr", {"ok": True})
    assert rv.route_v2(ns, "qr kod") is None
    assert ns.calls == []
    assert ns.logs and ns.logs[0].startswith("COMPOUND")


def test_ponuda_ask_when_no_items():
    r = rv.route_v2(_ns(), "napravi ponudu za kupca")
    assert r["fastpath"] == "ponuda-ask" and r["ok"] is True and r["steps"] == 1
    assert "kupac i stavke" in r["say"]


def test_predracun_ask():
    assert rv.route_v2(_ns(), "predracun molim")["fastpath"] == "ponuda-ask"


def test_ponuda_compare_drop_return_none():
    assert rv.route_v2(_ns(_ponuda_compare_req=lambda s: True), "ponuda uporedi") is None
    assert rv.route_v2(_ns(_ponuda_drop_req=lambda s: True), "ponuda obrisi") is None


def test_ponuda_context_needs_last_get():
    ns = _ns(_ponuda_context_req=lambda s: True, _ponuda_last_get=lambda sid: {"id": sid})
    assert rv.route_v2(ns, "ponuda dodaj jos") is None
    ns2 = _ns(_ponuda_context_req=lambda s: True, _ponuda_last_get=lambda sid: None)
    assert rv.route_v2(ns2, "ponuda dodaj jos")["fastpath"] == "ponuda-ask"


def test_ponuda_with_items_hint_falls_through_to_none():
    ns = _ns(_ponuda_has_items_hint=lambda s: True)
    assert rv.route_v2(ns, "ponuda za acme AB12 x2") is None


def test_ponuda_info_req_skips_branch_unless_compare():
    ns = _ns(_ponuda_info_req=lambda s: True)
    assert rv.route_v2(ns, "ponuda info") is None
    ns2 = _ns(_ponuda_info_req=lambda s: True, _ponuda_compare_req=lambda s: True)
    assert rv.route_v2(ns2, "ponuda info") is None


def test_ponuda_excluded_by_doc_keywords():
    assert rv.route_v2(_ns(), "ponuda u excel") is None


def test_ponuda_branch_skipped_when_biz_not_allowed():
    assert rv.route_v2(_ns(_biz_fp_allowed=lambda: False), "napravi ponudu") is None


def test_ipak_with_items_hint_enters_branch():
    ns = _ns(_ponuda_has_items_hint=lambda s: False, _ponuda_context_req=lambda s: True,
             _ponuda_last_get=lambda sid: 1)
    assert rv.route_v2(ns, "ipak dodaj") is None
    ns2 = _ns(_ponuda_has_items_hint=lambda s: s == "ipak dodaj", _ponuda_context_req=lambda s: True,
              _ponuda_last_get=lambda sid: 1)
    assert rv.route_v2(ns2, "ipak dodaj") is None


def test_doc_success_none_and_raise():
    ns = _ns()
    _rec(ns, "doc", {"ok": True, "say": "d"})
    assert rv.route_v2(ns, "napravi word dokument") == {"ok": True, "say": "d"}
    ns = _ns()
    _rec(ns, "doc", None)
    assert rv.route_v2(ns, "napravi word dokument") is None and ns.calls == ["doc"]
    ns = _ns()
    _rec(ns, "doc", RuntimeError("bad boom"))
    assert rv.route_v2(ns, "napravi word dokument") is None
    assert ns.logs == ["ROUTER_V2 greska: bad boom"]


def test_doc_not_called_when_business_words():
    ns = _ns()
    _rec(ns, "doc", {"ok": True})
    assert rv.route_v2(ns, "napravi word faktura") is None
    assert ns.calls == []


def test_kontiraj_string_result_and_none():
    ns = _ns()
    _rec(ns, "kontiraj", "KONTO")
    assert rv.route_v2(ns, "kontiraj racun") == "KONTO"
    ns = _ns()
    _rec(ns, "kontiraj", None)
    assert rv.route_v2(ns, "kontiraj racun") is None and ns.calls == ["kontiraj"]


def test_sql_count_success():
    ns = _ns(_local_sql=lambda q, db=None: {"ok": True, "rows": [[42]]} if "COUNT" in q and db == "appdb" else None)
    r = rv.route_v2(ns, "koliko kupac u sql bazi")
    assert r == {"ok": True, "say": "Kupaca u appdb: 42", "steps": 1, "fastpath": "sql_count"}


def test_sql_count_no_rows_or_blocked():
    ns = _ns(_local_sql=lambda q, db=None: {"ok": True, "rows": []})
    assert rv.route_v2(ns, "koliko kupac u sql bazi") is None
    ns = _ns(_sql_fp_allowed=lambda s: False, _local_sql=lambda q, db=None: {"ok": True, "rows": [[1]]})
    assert rv.route_v2(ns, "koliko kupac u sql bazi") is None


def test_sql_raises_logged():
    def boom(q, db=None):
        raise RuntimeError("db down")
    ns = _ns(_local_sql=boom)
    assert rv.route_v2(ns, "koliko kupac u sql bazi") is None
    assert ns.logs == ["ROUTER_V2 greska: db down"]


def test_remote_and_masin():
    for txt in ("koliko cvor ima", "koliko masina online"):
        ns = _ns()
        _rec(ns, "remote", {"fastpath": "remote"})
        assert rv.route_v2(ns, txt) == {"fastpath": "remote"}
    ns = _ns()
    _rec(ns, "remote", None)
    assert rv.route_v2(ns, "masina") is None and ns.calls == []


def test_sistem_variants():
    for txt in ("koji je glavni link", "ko si ti", "kiss the futur"):
        ns = _ns()
        _rec(ns, "sistem", {"s": 1})
        assert rv.route_v2(ns, txt) == {"s": 1}


def test_freeapi_and_chain_to_none():
    ns = _ns()
    _rec(ns, "freeapi", {"f": 1})
    assert rv.route_v2(ns, "kurs eura") == {"f": 1}
    ns = _ns()
    _rec(ns, "freeapi", None)
    assert rv.route_v2(ns, "kurs eura") is None and ns.calls == ["freeapi"]


def test_capital_pct():
    ns = _ns()
    _rec(ns, "capital_pct", {"c": 1})
    assert rv.route_v2(ns, "glavni grad francuske") == {"c": 1}
    ns = _ns()
    _rec(ns, "capital_pct", "")
    assert rv.route_v2(ns, "glavni grad francuske") is None


def test_qr_research_web_chain_order_falls_through():
    ns = _ns()
    for n in ("qr", "research", "web"):
        _rec(ns, n, None)
    assert rv.route_v2(ns, "qr istrazi pretrazi") is None
    assert ns.calls == ["qr", "research", "web"]


def test_chain_stops_at_first_success():
    ns = _ns()
    _rec(ns, "qr", None)
    _rec(ns, "research", {"r": 1})
    _rec(ns, "web", {"w": 1})
    assert rv.route_v2(ns, "qr istrazi pretrazi") == {"r": 1}
    assert ns.calls == ["qr", "research"]


def test_chain_full_order_freeapi_before_qr():
    ns = _ns()
    for n in ("freeapi", "capital_pct", "qr", "research", "web"):
        _rec(ns, n, None)
    assert rv.route_v2(ns, "kurs glavni grad qr istrazi na webu") is None
    assert ns.calls == ["freeapi", "capital_pct", "qr", "research", "web"]


def test_web_raise_logged_none():
    ns = _ns()
    _rec(ns, "web", ValueError("net"))
    assert rv.route_v2(ns, "pretrazi nesto") is None
    assert ns.logs == ["ROUTER_V2 greska: net"]


def test_log_truncates_error_to_120():
    ns = _ns()
    _rec(ns, "web", ValueError("e" * 300))
    rv.route_v2(ns, "guglaj nesto")
    assert ns.logs == ["ROUTER_V2 greska: " + "e" * 120]


def test_kupac_search_success_and_quote_rejected():
    sqls = []

    def ls(q, db=None):
        sqls.append((q, db))
        return {"ok": True, "rows": [["1", "Acme", "Tuzla"], ["2", "Beta", "Bihac"]]}
    ns = _ns(_local_sql=ls)
    r = rv.route_v2(ns, "nadji kupca Acme")
    assert r == {"ok": True, "say": "Kupci: 1 Acme (Tuzla) | 2 Beta (Bihac)", "steps": 1, "fastpath": "kupac"}
    assert "LIKE '%Acme%'" in sqls[0][0] and sqls[0][1] == "appdb"
    # regex intentionally only allows [0-9A-Za-z. - &] in the name, so apostrophe does not match
    assert rv.route_v2(_ns(_local_sql=ls), "nadji kupca O'Neil") is None


def test_kupac_search_no_rows_falls_to_none():
    ns = _ns(_local_sql=lambda q, db=None: {"ok": True, "rows": []})
    assert rv.route_v2(ns, "nadji kupca Acme") is None


def test_kupac_search_blocked_without_biz():
    ns = _ns(_biz_fp_allowed=lambda: False, _local_sql=lambda q, db=None: {"ok": True, "rows": [["1", "A", "B"]]})
    assert rv.route_v2(ns, "nadji kupca Acme") is None


def test_artikal_success():
    seen = []
    ns = _ns(_artikal_full=lambda c: seen.append(c) or [("r",)])
    r = rv.route_v2(ns, "cijena ab123 ?")
    assert seen == ["ab123"]
    assert r["fastpath"] == "artikal" and r["engine"] == "db" and r["steps"] == 1 and r["ok"] is True
    assert r["say"] == "Artikal:[('r',)]:['AB123']"


def test_artikal_no_rows_or_excluded():
    assert rv.route_v2(_ns(), "cijena AB123") is None
    ns = _ns(_artikal_full=lambda c: [("r",)])
    assert rv.route_v2(ns, "promijeni cijenu AB123") is None
    assert rv.route_v2(_ns(_artikal_full=lambda c: [1], _biz_fp_allowed=lambda: False), "cijena AB123") is None


def test_artikal_raises_logged():
    def boom(c):
        raise RuntimeError("fail")
    ns = _ns(_artikal_full=boom)
    assert rv.route_v2(ns, "cijena AB123") is None
    assert ns.logs == ["ROUTER_V2 greska: fail"]


def test_no_match_returns_none():
    ns = _ns()
    assert rv.route_v2(ns, "zdravo") is None
    assert ns.calls == [] and ns.logs == []


def test_wrapper_forwards_harness_module_and_text(monkeypatch):
    if getattr(g._route_v2, "__name__", "") != "_route_v2":
        pytest.skip("external profile overrides _route_v2")
    got = []
    monkeypatch.setattr(g, "_route_v2_core", lambda h, t: got.append((h, t)) or {"ok": 1})
    assert g._route_v2("hello") == {"ok": 1}
    assert got == [(g, "hello")]


def test_wrapper_core_is_extracted_function():
    assert g._route_v2_core is rv.route_v2
