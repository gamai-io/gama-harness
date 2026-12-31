"""Offline characterization tests for gama_db_count.db_count and harness wrapper g.db_count."""
import json
import os
import re
import sys
import time as _time
import types
import unicodedata

import pytest

import gama_db_count as m
import gama_harness as g


def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").replace("đ", "dj")


def _ns(**kw):
    calls = []
    rows_result = kw.pop("result", {"result": {"rows": [[7]]}})
    ns = types.SimpleNamespace(
        _DB_COUNT_CACHE=kw.pop("cache", {}),
        _folda=_fold,
        _re=re,
        _sql_fp_allowed=kw.pop("allowed", lambda t: True),
        _strip_json_req=kw.pop("strip", lambda t: t),
        _wants_json=kw.pop("wj", lambda t: False),
        json=json,
        mcp_call=None,
        os=os,
        time=kw.pop("time", _time),
    )

    def _mcp(tool, args):
        calls.append((tool, args))
        if isinstance(rows_result, Exception):
            raise rows_result
        return rows_result

    ns.mcp_call = _mcp
    ns.calls = calls
    return ns


def test_gate_denied_returns_none():
    ns = _ns(allowed=lambda t: False)
    assert m.db_count(ns, "koliko kupaca ima u bazi") is None
    assert ns.calls == []


@pytest.mark.parametrize("text", [None, "", "zdravo", "pozdrav svijete"])
def test_no_trigger_words(text):
    ns = _ns()
    assert m.db_count(ns, text) is None
    assert ns.calls == []


@pytest.mark.parametrize("text", [
    "koliko kupaca ima za Mostar",
    "koliko ima kupaca KONTO",
    "koliko kupaca ima u sarajevu",
    "koliko ima artikala marke nike",
    "koliko ima artikala na stanju",
    "koliko ima faktura ovaj mjesec",
    "koliko kupaca promet",
    "koliko stolica ima",
    "broj nadji kupaca",
])
def test_rejections(text):
    ns = _ns()
    assert m.db_count(ns, text) is None
    assert ns.calls == []


@pytest.mark.parametrize("text,table,label", [
    ("koliko kupaca ima u bazi", "customers", "kupaca"),
    ("koliko ima artikala", "mat", "artikala"),
    ("koliko imamo faktura", "kalk", "faktura"),
    ("koliko ima racuna", "kalk", "faktura"),
    ("broj dokumenata", "kalk", "faktura"),
    ("koliko ima dobavljaca", "customers", "dobavljaca"),
])
def test_table_extraction_and_sql(text, table, label):
    ns = _ns()
    r = m.db_count(ns, text)
    assert r["ok"] is True and r["engine"] == "db" and r["fastpath"] == "dbcount" and r["verified"] is True
    assert r["say"] == "Ukupno **7 %s** u bazi." % label
    assert "cached" not in r
    tool, args = ns.calls[0]
    assert tool == "sql" and args["db"] == "appdb"
    expect = "SELECT COUNT(*) AS n FROM %s" % table
    if label == "dobavljaca":
        expect += " WHERE RTRIM(konto) LIKE '4%'"
    assert args["query"] == expect
    tq = r["trajectory"][0]
    assert tq["tool"] == "sql" and tq["ok"] is True and tq["args"]["db"] == "appdb"
    assert tq["args"]["query"].startswith("SELECT COUNT(*) FROM %s" % table)
    assert ns._DB_COUNT_CACHE["appdb|%s|global" % table][1] == 7


def test_json_output_and_strip():
    seen = []

    def strip(t):
        seen.append(t)
        return "koliko ima artikala"

    ns = _ns(wj=lambda t: True, strip=strip)
    r = m.db_count(ns, "koliko ima artikala u JSON")
    assert seen == ["koliko ima artikala u JSON"]
    assert json.loads(r["say"]) == {"broj_artikala": 7, "tabela": "mat"}


@pytest.mark.parametrize("raw,exp", [("12", 12), (" -3 ", -3), (5.0, 5), (5.5, 5.5), ("abc", "abc")])
def test_number_normalization(raw, exp):
    ns = _ns(result={"rows": [[raw]]})
    r = m.db_count(ns, "koliko ima artikala")
    assert "Ukupno **%s artikala**" % exp in r["say"]


def test_rows_top_level_and_fallback_shapes():
    assert m.db_count(_ns(result={"rows": [[3]]}), "koliko ima artikala")["say"].startswith("Ukupno **3")
    ns = _ns(result={"result": "str", "rows": [[4]]})
    assert m.db_count(ns, "koliko ima artikala")["say"].startswith("Ukupno **4")


@pytest.mark.parametrize("res", [{}, {"rows": []}, {"rows": [[]]}, {"result": {"rows": []}}, Exception("boom")])
def test_none_paths(res):
    ns = _ns(result=res)
    assert m.db_count(ns, "koliko ima artikala") is None
    assert ns._DB_COUNT_CACHE == {}


def test_cache_hit_and_expiry():
    t = [1000.0]
    ns = _ns(time=types.SimpleNamespace(time=lambda: t[0]))
    r1 = m.db_count(ns, "koliko ima artikala")
    assert "cached" not in r1 and len(ns.calls) == 1
    t[0] += 10
    r2 = m.db_count(ns, "koliko ima artikala")
    assert r2["cached"] is True and len(ns.calls) == 1 and r2["say"] == r1["say"]
    t[0] += 100
    r3 = m.db_count(ns, "koliko ima artikala")
    assert "cached" not in r3 and len(ns.calls) == 2


def test_ttl_env(monkeypatch):
    t = [0.0]
    ns = _ns(time=types.SimpleNamespace(time=lambda: t[0]))
    monkeypatch.setenv("GAMA_DBCOUNT_TTL", "1000")
    m.db_count(ns, "koliko ima artikala")
    t[0] = 500
    assert m.db_count(ns, "koliko ima artikala")["cached"] is True
    monkeypatch.setenv("GAMA_DBCOUNT_TTL", "garbage")  # falls back to 45
    assert "cached" not in m.db_count(ns, "koliko ima artikala")


def test_prepopulated_cache_used():
    ns = _ns(cache={"appdb|customers|global": (_time.time(), "9")})
    r = m.db_count(ns, "koliko kupaca ima u bazi")
    assert r["cached"] is True and "**9 kupaca**" in r["say"] and ns.calls == []


def test_wrapper_forwards(monkeypatch):
    seen = []

    def fake(h, t):
        seen.append((h, t))
        return "X"

    monkeypatch.setattr(g, "db_count_core", fake)
    assert g.db_count("abc") == "X"
    assert seen == [(sys.modules[g.__name__], "abc")]
