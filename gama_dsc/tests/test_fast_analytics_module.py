"""Offline characterization tests for gama_fast_analytics.fast_analytics and harness wrapper g.try_fast_analytics."""
import json
import re
import types

import pytest

import gama_fast_analytics as fa
import gama_harness as g


def _ns(rows=None, **kw):
    """Fake harness. rows: list (fixed result), callable(sql)->rows, or None (empty)."""
    sqls, logs = [], []

    def _sql_rows(sql, *a, **k):
        sqls.append(sql)
        if callable(rows):
            return rows(sql)
        return rows if rows is not None else []

    ns = types.SimpleNamespace(
        _INT_DB_R32_RE=kw.pop("r32", re.compile(r"(?!x)x")),
        _fastcheck=kw.pop("fastcheck", lambda s: s),
        _fastpath_off=kw.pop("off", lambda: False),
        _label_for=kw.pop("label_for", lambda k, text: k.upper()),
        _re=re,
        _requested_json_keys=kw.pop("rjk", lambda text: []),
        _sql_fp_allowed=kw.pop("allowed", lambda text: True),
        _sql_rows=_sql_rows,
        _typo_fix=kw.pop("typo", lambda s: s),
        _wants_json=kw.pop("wj", lambda text: False),
        json=json,
        log=lambda m: logs.append(m),
    )
    assert not kw
    ns.sqls, ns.logs = sqls, logs
    return ns


# ---------- gates ----------
def test_fastpath_off_returns_none():
    h = _ns(off=lambda: True)
    assert fa.fast_analytics(h, "top 5 kupaca") is None
    assert h.sqls == []


def test_sql_fp_not_allowed_returns_none():
    h = _ns(allowed=lambda t: False)
    assert fa.fast_analytics(h, "top 5 kupaca") is None
    assert h.sqls == []


def test_non_analytics_returns_none():
    h = _ns()
    assert fa.fast_analytics(h, "zdravo, kako si") is None
    assert h.sqls == []


def test_code_intent_guard():
    h = _ns()
    assert fa.fast_analytics(h, "napisi python skriptu za top 5 kupaca") is None
    assert h.sqls == []


def test_none_text_returns_none():
    h = _ns(typo=lambda s: s)
    assert fa.fast_analytics(h, None) is None


# ---------- typo fix / fastcheck ----------
def test_typo_fix_and_fastcheck_called_and_lowercased():
    seen = {}
    h = _ns(rows=[("K1", "Acme", 3)],
            typo=lambda s: seen.setdefault("typo", s) and "TOP 3 KUPCA",
            fastcheck=lambda s: seen.setdefault("fc", s) and s)
    out = fa.fast_analytics(h, "tpo 3 kupca")
    assert seen["typo"] == "tpo 3 kupca"
    assert seen["fc"] == "TOP 3 KUPCA"
    assert out["fastpath"] == "analytics"
    assert "TOP 3 " in h.sqls[0]


# ---------- top kupci ----------
ROWS_K = [("K1", "Acme", 100.5), ("K2", "Beta", 50)]


def test_top_kupci_table():
    h = _ns(rows=ROWS_K)
    out = fa.fast_analytics(h, "top 2 kupca 2024")
    assert out["ok"] and out["engine"] == "db" and out["steps"] == 1
    assert "**Top 2 kupaca po prometu" in out["say"]
    assert "| # | konto | kupac | neto KM |" in out["say"]
    assert "| 1 | K1 | Acme | 100.5 |" in out["say"]
    assert "TOP 2 " in h.sqls[0] and "'2024-01-01'" in h.sqls[0] and "<'2025-01-01'" in h.sqls[0]


def test_top_kupci_clamp():
    h = _ns(rows=ROWS_K)
    fa.fast_analytics(h, "top 999 kupaca")
    assert "TOP 50 " in h.sqls[0]
    h2 = _ns(rows=ROWS_K)
    fa.fast_analytics(h2, "top 0 kupaca")
    assert "TOP 1 " in h2.sqls[0]


def test_top_kupci_default_n_5():
    h = _ns(rows=ROWS_K)
    fa.fast_analytics(h, "najbolji kupci")
    assert "TOP 5 " in h.sqls[0]


def test_top_kupci_json_plain():
    h = _ns(rows=ROWS_K, wj=lambda t: True)
    out = fa.fast_analytics(h, "top 2 kupca json")
    data = json.loads(out["say"])
    assert data == [{"rang": 1, "konto": "K1", "kupac": "Acme", "neto": 100.5},
                    {"rang": 2, "konto": "K2", "kupac": "Beta", "neto": 50}]
    assert out["fastpath"] == "analytics"


def test_top_kupci_json_requested_keys_with_labels():
    calls = []

    def lf(k, text):
        calls.append(k)
        return {"konto": "account", "neto": "total", "rang": "rank", "kupac": "customer"}[k]

    h = _ns(rows=[("K1", "Acme", "12.5"), ("K2", "B", "bad")], wj=lambda t: True,
            rjk=lambda t: ["rang", "konto", "neto", "bogus"], label_for=lf)
    out = fa.fast_analytics(h, "top 2 kupca json")
    data = json.loads(out["say"])
    assert data == [{"rank": 1, "account": "K1", "total": 12.5},
                    {"rank": 2, "account": "K2", "total": "bad"}]
    assert calls == ["rang", "konto", "neto"]  # bogus filtered before label


def test_top_kupci_json_kupac_key():
    h = _ns(rows=ROWS_K, wj=lambda t: True, rjk=lambda t: ["kupac"])
    out = fa.fast_analytics(h, "top 2 kupca")
    assert json.loads(out["say"]) == [{"KUPAC": "Acme"}, {"KUPAC": "Beta"}]


def test_top_kupci_empty_rows_falls_through_to_none():
    h = _ns(rows=[])
    assert fa.fast_analytics(h, "top 5 kupaca") is None


# ---------- top artikli ----------
ROWS_A = [("A1", "Art one", 10, 99.9), ("A2", "Art two", 5, 20)]


def test_top_artikli_table():
    h = _ns(rows=ROWS_A)
    out = fa.fast_analytics(h, "top 2 artikla 2023")
    assert "| # | sifra | naziv | kol | neto KM |" in out["say"]
    assert "| 1 | A1 | Art one | 10 | 99.9 |" in out["say"]
    assert "**Top 2 artikala" in out["say"]
    assert "TOP 2 " in h.sqls[0] and "'2023-01-01'" in h.sqls[0]


def test_top_artikli_default_n_10():
    h = _ns(rows=ROWS_A)
    fa.fast_analytics(h, "najprodavaniji artikli")
    assert "TOP 10 " in h.sqls[0]


def test_top_artikli_json_default_and_columns():
    h = _ns(rows=ROWS_A, wj=lambda t: True)
    out = fa.fast_analytics(h, "top 2 artikla json")
    assert json.loads(out["say"])[0] == {"rang": 1, "sifra": "A1", "naziv": "Art one", "kol": 10, "neto": 99.9}
    h2 = _ns(rows=ROWS_A, wj=lambda t: True)
    out2 = fa.fast_analytics(h2, "top 2 artikla json sa poljima šifra, količina, rang")
    assert json.loads(out2["say"])[1] == {"sifra": "A2", "kol": 5, "rang": 2}


# ---------- sales by month ----------
def test_sales_by_month_table_json_empty():
    rows = [("2024-02", 10, 2), ("2024-01", 5, 1)]
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "prodaja po mjesecima 2024")
    assert "**Prodaja po mjesecima (2024):**" in out["say"]
    assert "| mjesec | neto KM | faktura |" in out["say"]
    assert "'2024-01-01'" in h.sqls[0] and "<'2025-01-01'" in h.sqls[0]

    hj = _ns(rows=rows, wj=lambda t: True)
    oj = fa.fast_analytics(hj, "prodaja po mjesecima 2024")
    assert json.loads(oj["say"])[0] == {"mjesec": "2024-02", "neto": 10, "faktura": 2}

    he = _ns(rows=[])
    oe = fa.fast_analytics(he, "prodaja po mjesecima 2024")
    assert oe["ok"] and "no invoices recorded in that year" in oe["say"]


def test_sales_by_month_default_year_is_current():
    import datetime
    h = _ns(rows=[("x", 1, 1)])
    out = fa.fast_analytics(h, "trend prodaje")
    assert "(%d)" % datetime.date.today().year in out["say"]


# ---------- unpaid ----------
def test_unpaid_table_and_json():
    rows = [("K1", "Acme", 3, 117.0)]
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "nenaplaćene fakture")
    assert "Nenaplaćene fakture po kupcu" in out["say"]
    assert "| K1 | Acme | 3 | 117.0 |" in out["say"]
    assert "k.plac=0" in h.sqls[0]
    hj = _ns(rows=rows, wj=lambda t: True)
    oj = fa.fast_analytics(hj, "ko duguje")
    assert json.loads(oj["say"]) == [{"konto": "K1", "kupac": "Acme", "faktura": 3, "bruto": 117.0}]


def test_unpaid_empty_returns_none():
    h = _ns(rows=[])
    assert fa.fast_analytics(h, "nenaplacene fakture") is None


# ---------- suppliers ----------
def test_supplier_table_with_name_filter_and_escape():
    rows = [("D1", "Dob", 4, 10, 1.7)]
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "nabavka po dobavljacima od Acme Corp")
    assert "Nabavka po dobavljaču" in out["say"]
    assert "LIKE '%Acme Corp%'" in h.sqls[0]
    assert "| D1 | Dob | 4 | 10 | 1.7 |" in out["say"]


def test_supplier_no_name_and_json():
    h = _ns(rows=[("D1", "Dob", 4, 10, 1.7)], wj=lambda t: True)
    out = fa.fast_analytics(h, "nabavka po dobavljacu")
    assert "LIKE" not in h.sqls[0]
    assert json.loads(out["say"])[0]["dobavljac"] == "Dob"


def test_supplier_via_r32_regex():
    h = _ns(rows=[("D1", "Dob", 1, 2, 3)], r32=re.compile(r"koliko"))
    out = fa.fast_analytics(h, "dobavljaci: koliko")
    assert out and "Nabavka po dobavljaču" in out["say"]


# ---------- kartica ----------
def test_kartica_with_header():
    def rows(sql):
        if "UNION ALL" in sql:
            return [("ULAZ", "2024-01-01", 5, 1.0)]
        return [("Naziv", "kom", 1, 2, 3)]
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "kartica artikla AB-123")
    assert out["kartica"] == "AB-123"
    assert out["say"].startswith("**Naziv** (AB-123) — JM: kom | VPC: 1 | MPC: 2 | stanje: 3")
    assert "**Kartica artikla AB-123 (ulaz + izlaz):**" in out["say"]
    assert "| ULAZ | 2024-01-01 | 5 | 1.0 |" in out["say"]


def test_kartica_numeric_code_no_header_and_no_term():
    def rows(sql):
        return [("IZLAZ", "d", 1, 1)] if "UNION ALL" in sql else []
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "kartica artikla 123456")
    assert out["say"].startswith("**Kartica artikla 123456")
    h2 = _ns(rows=[("x",)])
    # no usable code token -> falls through (no kartica); not otherwise matched -> None
    assert fa.fast_analytics(h2, "kartica robe") is None
    assert h2.sqls == []


# ---------- sales for a customer ----------
def test_customer_sales():
    h = _ns(rows=[("2024-01-01", "F1", "S1", "Art", 1, 2)])
    out = fa.fast_analytics(h, "prodaja kupcu Acme doo")
    assert "**Prodaja kupca 'Acme doo':**" in out["say"] or "**Prodaja kupca" in out["say"]
    assert "naziv LIKE '%Acme%'" in h.sqls[0]


# ---------- list articles ----------
def test_list_articles_table_json_and_doc_guard():
    rows = [("A1", "N", 1, 2, "kom", 3)]
    h = _ns(rows=rows)
    # note: count regex matches "3 artikal" (not "3 artikla"), so use that exact token
    out = fa.fast_analytics(h, "izlistaj 3 artikal")
    assert "**Lista 3 artikala:**" in out["say"]
    assert "TOP 3 " in h.sqls[0]
    hj = _ns(rows=rows, wj=lambda t: True)
    oj = fa.fast_analytics(hj, "prikazi artikle")
    assert json.loads(oj["say"])[0]["stanje"] == 3
    assert "TOP 10 " in hj.sqls[0]
    hd = _ns(rows=rows)
    assert fa.fast_analytics(hd, "prikazi artikle u excel") is None
    assert hd.sqls == []
    hc = _ns(rows=rows)
    fa.fast_analytics(hc, "izlistaj 500 artikala")
    assert "TOP 100 " in hc.sqls[0]


# ---------- promet ----------
def test_promet_year_period():
    h = _ns(rows=[(100, 117, 4)])
    out = fa.fast_analytics(h, "promet 2022")
    assert out["say"] == "**Promet (cijela 2022):** neto **100 KM**, bruto (sa PDV) **117 KM**, faktura: **4**."
    assert "k.datfakt>='2022-01-01' AND k.datfakt<'2023-01-01'" in h.sqls[0]


def test_promet_relative_periods():
    import datetime
    today = datetime.date.today()
    h = _ns(rows=[(1, 2, 3)])
    out = fa.fast_analytics(h, "promet zadnjih 30 dana")
    assert "zadnjih 30 dana (od %s)" % (today - datetime.timedelta(days=30)).isoformat() in out["say"]
    assert "AND k.datfakt<" not in h.sqls[0]
    h2 = _ns(rows=[(1, 2, 3)])
    out2 = fa.fast_analytics(h2, "promet ove godine")
    assert "ova godina (od %s-01-01)" % today.year in out2["say"]
    assert "<'%d-01-01'" % (today.year + 1) in h2.sqls[0]
    h3 = _ns(rows=[(1, 2, 3)])
    out3 = fa.fast_analytics(h3, "koliki je promet")
    assert "ova godina" in out3["say"]


def test_promet_empty_paths():
    for rows in ([], [(None, None, 0)]):
        h = _ns(rows=rows)
        out = fa.fast_analytics(h, "promet 2020")
        assert out["ok"] and "**Revenue (cijela 2020):** no invoices recorded" in out["say"]


# ---------- stock ----------
def test_stock_for_item_code():
    h = _ns(rows=[("AB123", "Naziv", 5)])
    out = fa.fast_analytics(h, "zalihe za AB123")
    assert out["say"] == "**Naziv** (AB123) — na stanju: **5**"
    h0 = _ns(rows=[("AB123", "Naziv", 0)])
    assert fa.fast_analytics(h0, "zalihe AB123")["say"].endswith("  (nema na stanju)")


def test_stock_item_not_found():
    h = _ns(rows=[])
    out = fa.fast_analytics(h, "zalihe AB123")
    assert out == {"ok": False, "say": "Item 'AB123' was not found in the catalog.", "steps": 1}


def test_stock_nonpositive_list():
    def rows(sql):
        if "COUNT(*)" in sql:
            return [(7,)]
        return [("A1", "Art", -1)]
    h = _ns(rows=rows)
    out = fa.fast_analytics(h, "artikli sa zalihom ispod nule")
    assert out["say"].startswith("**Artikala sa zalihom <=0: 7** (prikaz 30)")
    assert "| A1 | Art | -1 |" in out["say"]
    h2 = _ns(rows=lambda sql: [])
    out2 = fa.fast_analytics(h2, "zalihe nema")
    assert out2["say"].endswith("Nema.")
    assert "<=0: 0**" in out2["say"]


# ---------- ulaz ----------
def test_ulaz_table_default_topn_and_item_filter():
    row = ("K1", "2024-01-01", "D1", "Dob", "F1", 10, 1.7)
    h = _ns(rows=[row])
    out = fa.fast_analytics(h, "zadnji ulaz robe")
    assert "**Zadnjih 10 ulaza robe (kalkulacije nabavke):**" in out["say"]
    assert "JOIN vstavke" not in h.sqls[0]
    assert "| kalkulacija | datum | konto | dobavljac | br. fakture | neto KM | PDV KM |" in out["say"]
    h2 = _ns(rows=[row])
    out2 = fa.fast_analytics(h2, "zadnjih 3 ulaza robe ab12")
    assert "TOP 3 " in h2.sqls[0] and "sifmat)='AB12'" in h2.sqls[0]
    assert "Zadnjih 3 ulaza robe za AB12" in out2["say"]


def test_ulaz_empty_returns_none():
    h = _ns(rows=[])
    assert fa.fast_analytics(h, "ulaz robe") is None


# ---------- error path ----------
def test_exception_logged_returns_none():
    def boom(sql):
        raise RuntimeError("db down " + "x" * 300)
    h = _ns(rows=boom)
    assert fa.fast_analytics(h, "top 5 kupaca") is None
    assert len(h.logs) == 1 and h.logs[0].startswith("try_fast_analytics greska: db down")
    assert len(h.logs[0]) <= len("try_fast_analytics greska: ") + 140


# ---------- harness wrapper ----------
def test_wrapper_delegates_to_live_harness(monkeypatch):
    if getattr(g.try_fast_analytics, "__name__", "") != "try_fast_analytics":
        pytest.skip("external profile overrides try_fast_analytics")
    seen = {}

    def core(harness, text):
        seen["h"], seen["t"] = harness, text
        return {"ok": "core"}

    monkeypatch.setattr(g, "_try_fast_analytics_core", core)
    assert g.try_fast_analytics("hello") == {"ok": "core"}
    assert seen["h"] is g and seen["t"] == "hello"


def test_wrapper_uses_live_harness_helpers(monkeypatch):
    sqls = []
    monkeypatch.setattr(g, "_fastpath_off", lambda: False)
    monkeypatch.setattr(g, "_sql_fp_allowed", lambda t: True)
    monkeypatch.setattr(g, "_typo_fix", lambda s: s)
    monkeypatch.setattr(g, "_fastcheck", lambda s: s)
    monkeypatch.setattr(g, "_wants_json", lambda t: False)
    monkeypatch.setattr(g, "_sql_rows", lambda sql: sqls.append(sql) or [("K1", "Acme", 1)])
    out = fa.fast_analytics(g, "top 1 kupac 2024")
    assert out["fastpath"] == "analytics" and "| 1 | K1 | Acme | 1 |" in out["say"]
    assert sqls and "TOP 1 " in sqls[0]


def test_wrapper_fastpath_off_live(monkeypatch):
    monkeypatch.setattr(g, "_fastpath_off", lambda: True)
    monkeypatch.setattr(g, "_sql_rows", lambda sql: pytest.fail("must not query"))
    assert fa.fast_analytics(g, "top 5 kupaca") is None
