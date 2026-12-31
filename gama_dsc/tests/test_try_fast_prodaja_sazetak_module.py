"""Offline characterization tests for gama_try_fast_prodaja_sazetak.try_fast_prodaja_sazetak
and the harness wrapper g.try_fast_prodaja_sazetak."""
import json as _json
import re as _real_re
import sys
import types

import pytest

import gama_try_fast_prodaja_sazetak as m
import gama_harness as g

TXT = "prodaja sazetak"


def _ns(rows=None, logs=None, calls=None, **over):
    """rows: list of results returned by successive _sql_rows calls (or callable)."""
    logs = [] if logs is None else logs
    calls = [] if calls is None else calls
    seq = list(rows) if isinstance(rows, (list, tuple)) else None

    def sql(q):
        calls.append(q)
        if callable(rows):
            return rows(q)
        if seq is None:
            return None
        i = len(calls) - 1
        v = seq[i] if i < len(seq) else None
        if isinstance(v, Exception):
            raise v
        return v

    d = dict(
        _biz_fp_allowed=lambda: True,
        _business_signal=lambda t: True,
        _fastpath_off=lambda: False,
        _folda=lambda s: s,
        _re=_real_re,
        _sql_rows=sql,
        _wants_json=lambda t: False,
        json=_json,
        log=lambda msg: logs.append(msg),
    )
    d.update(over)
    return types.SimpleNamespace(**d), logs, calls


GOOD = [
    [(1000.5, 4)],
    [("2026-03", 400)],
    [("K1", "Kupac Jedan", 300), ("K2", "Kupac Dva", 200)],
]


def test_success_text():
    ns, logs, calls = _ns(GOOD)
    r = m.try_fast_prodaja_sazetak(ns, TXT)
    assert r["ok"] is True and r["steps"] == 1
    assert r["fastpath"] == "prodaja_sazetak" and r["engine"] == "db"
    say = r["say"]
    assert "**1000.5 KM**" in say
    assert "Broj faktura: **4**" in say
    assert "Prosječna faktura: **250.12 KM**" in say or "250.13" in say
    assert "Najbolji mjesec: **2026-03** (400 KM)" in say
    assert "| 1 | K1 | Kupac Jedan | 300 |" in say
    assert "| 2 | K2 | Kupac Dva | 200 |" in say
    assert len(calls) == 3 and "2026-01-01" in calls[0]
    assert logs == []


def test_no_month_no_top_omitted():
    ns, _, _ = _ns([[(10, 2)], [], None])
    say = m.try_fast_prodaja_sazetak(ns, TXT)["say"]
    assert "Najbolji mjesec" not in say and "Top 3" not in say
    assert "Prosječna faktura: **5.00 KM**" in say


def test_empty_first_row_month():
    ns, _, _ = _ns([[(10, 2)], [()], None])
    say = m.try_fast_prodaja_sazetak(ns, TXT)["say"]
    assert "Najbolji mjesec" not in say and "Top 3" not in say


def test_empty_top_row_tuple_logged():
    ns, logs, _ = _ns([[(10, 2)], None, [()]])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert "greska" in logs[0]


def test_json_output():
    ns, _, _ = _ns(GOOD, _wants_json=lambda t: True)
    r = m.try_fast_prodaja_sazetak(ns, TXT)
    assert r["ok"] and r["fastpath"] == "prodaja_sazetak" and r["engine"] == "db"
    d = _json.loads(r["say"])
    assert d["ukupan_promet"] == 1000.5 and d["fakture"] == 4
    assert d["prosjecna_faktura"] == "250.12" or d["prosjecna_faktura"] == "250.13"
    assert d["najbolji_mjesec"] == "2026-03"
    assert d["top_kupci"][0] == {"konto": "K1", "kupac": "Kupac Jedan", "neto": 300}
    assert len(d["top_kupci"]) == 2


def test_json_no_month_no_top():
    ns, _, _ = _ns([[(10, 2)], None, None], _wants_json=lambda t: True)
    d = _json.loads(m.try_fast_prodaja_sazetak(ns, TXT)["say"])
    assert d["najbolji_mjesec"] is None and d["top_kupci"] == []


def test_json_ensure_ascii_false():
    ns, _, _ = _ns([[(10, 2)], [("2026-01", 1)], [("K", "Šćepan", 1)]],
                   _wants_json=lambda t: True)
    assert "Šćepan" in m.try_fast_prodaja_sazetak(ns, TXT)["say"]


def test_avg_unparseable_is_question_mark():
    ns, _, _ = _ns([[("abc", 2)], None, None])
    say = m.try_fast_prodaja_sazetak(ns, TXT)["say"]
    assert "Prosječna faktura: **? KM**" in say


def test_avg_zero_invoices_uses_max1():
    ns, _, _ = _ns([[(10, 0)], None, None])
    assert "Prosječna faktura: **10.00 KM**" in m.try_fast_prodaja_sazetak(ns, TXT)["say"]


def test_gate_business_signal_false_skips_everything():
    ns, logs, calls = _ns(GOOD, _business_signal=lambda t: False)
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert calls == [] and logs == []


def test_business_signal_receives_text():
    seen = []
    ns, _, _ = _ns(GOOD, _business_signal=lambda t: seen.append(t) or False)
    m.try_fast_prodaja_sazetak(ns, "abc")
    assert seen == ["abc"]


def test_fastpath_off():
    ns, _, calls = _ns(GOOD, _fastpath_off=lambda: True)
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None and calls == []


def test_biz_fp_not_allowed():
    ns, _, calls = _ns(GOOD, _biz_fp_allowed=lambda: False)
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None and calls == []


@pytest.mark.parametrize("text", [
    "prodaja sazetak", "analiza prodaje", "najbolji mjesec prodaje",
    "prosjecna faktura", "koliko faktura ima u bazi", "pregled prodaje",
    "izvjestaj o poslovanju", "PRODAJA SAZETAK",
])
def test_intent_positive(text):
    ns, _, calls = _ns(GOOD)
    r = m.try_fast_prodaja_sazetak(ns, text)
    assert r is not None and r["fastpath"] == "prodaja_sazetak"
    assert len(calls) == 3


@pytest.mark.parametrize("text", [
    "", None, "hello world", "prodaja",            # no action word
    "sazetak vremena",                              # no sales word
    "sazetak prodaje artikla cement",               # leftover long word
    "pregled prodaje po komercijalistima",
    "trend prometa", "ukratko promet", "sazmi prodaju",  # leftovers 'trend'/'ukratko'/'sazmi'
    "sumiraj promet", "rezime kupaca",              # leftovers 'sumiraj'/'rezime'
])
def test_intent_negative(text):
    ns, logs, calls = _ns(GOOD)
    assert m.try_fast_prodaja_sazetak(ns, text) is None
    assert calls == [] and logs == []


def test_folda_applied_to_lowercased():
    seen = []
    ns, _, _ = _ns(GOOD, _folda=lambda s: seen.append(s) or s)
    m.try_fast_prodaja_sazetak(ns, "PRODAJA Sazetak")
    assert seen == ["prodaja sazetak"]


@pytest.mark.parametrize("first", [None, [], [()], [(None, 3)]])
def test_first_query_empty_returns_none(first):
    ns, logs, calls = _ns([first])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert len(calls) == 1 and logs == []


def test_first_query_raises_logged():
    ns, logs, _ = _ns([RuntimeError("db down " + "x" * 300)])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert len(logs) == 1
    assert logs[0].startswith("try_fast_prodaja_sazetak greska: db down")
    assert len(logs[0]) <= len("try_fast_prodaja_sazetak greska: ") + 140


def test_second_query_raises_logged():
    ns, logs, _ = _ns([[(10, 2)], ValueError("boom")])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert logs == ["try_fast_prodaja_sazetak greska: boom"]


def test_third_query_raises_logged():
    ns, logs, calls = _ns([[(10, 2)], None, KeyError("k")])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert len(calls) == 3 and "greska" in logs[0]


def test_wants_json_raises_logged():
    def bad(t):
        raise RuntimeError("wj")
    ns, logs, _ = _ns(GOOD, _wants_json=bad)
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert logs == ["try_fast_prodaja_sazetak greska: wj"]


def test_malformed_top_row_logged():
    ns, logs, _ = _ns([[(10, 2)], [("2026-01", 1)], [("K",)]])
    assert m.try_fast_prodaja_sazetak(ns, TXT) is None
    assert "greska" in logs[0]


def test_sql_queries_shape():
    ns, _, calls = _ns(GOOD)
    m.try_fast_prodaja_sazetak(ns, TXT)
    assert "COUNT(DISTINCT k.brkalk)" in calls[0]
    assert calls[1].startswith("SELECT TOP 1") and "ORDER BY" in calls[1]
    assert calls[2].startswith("SELECT TOP 3") and "customers" in calls[2]


def test_namespace_missing_dep_raises_attribute_error():
    ns, _, _ = _ns(GOOD)
    del ns.log
    with pytest.raises(AttributeError):
        m.try_fast_prodaja_sazetak(ns, TXT)


_wrapper = getattr(g, "try_fast_prodaja_sazetak", None)


@pytest.mark.skipif(getattr(_wrapper, "__name__", None) != "try_fast_prodaja_sazetak"
                    or getattr(_wrapper, "__module__", None) != g.__name__,
                    reason="wrapper overridden by external profile")
def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, text):
        seen["h"], seen["text"] = h, text
        return {"sentinel": 1}

    monkeypatch.setattr(g, "try_fast_prodaja_sazetak_core", fake)
    assert g.try_fast_prodaja_sazetak("xyz") == {"sentinel": 1}
    assert seen["h"] is sys.modules[g.__name__]
    assert seen["text"] == "xyz"
