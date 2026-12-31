"""Offline characterization tests for gama_quick_csv_sum.quick_csv_sum and harness wrapper."""
import os
import re
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_quick_csv_sum import quick_csv_sum  # noqa: E402


def _num_parse(x):
    s = str(x).strip().replace(" ", "")
    if not s:
        return None
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _lang(t):
    # ignore file paths (tmp_path contains pytest-of-root which has English 'of')
    head = re.split(r"\s+/\S*", t, maxsplit=1)[0]
    return "en" if re.search(r"(?i)\b(sum|total|average|mean|column|of)\b", head) else "bs"


def _ns():
    return types.SimpleNamespace(_lang_of_text=_lang, _num_parse=_num_parse, _re=re, os=os)


def _w(tmp_path, name, content):
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return str(p)


def test_length_gates():
    assert quick_csv_sum(_ns(), None) is None
    assert quick_csv_sum(_ns(), "sum") is None
    assert quick_csv_sum(_ns(), "sum /tmp/a.csv " + "x" * 400) is None


def test_keyword_gate(tmp_path):
    p = _w(tmp_path, "a.csv", "a\n1\n2\n")
    assert quick_csv_sum(_ns(), "read file %s please" % p) is None


def test_no_path_or_missing_file(tmp_path):
    assert quick_csv_sum(_ns(), "sum of column a in data.csv") is None
    assert quick_csv_sum(_ns(), "sum of column a in %s/nope.csv" % tmp_path) is None


def test_sum_named_column_en(tmp_path):
    p = _w(tmp_path, "d.csv", "name,price\nx,1\ny,2\nz,3\n")
    r = quick_csv_sum(_ns(), "sum of column price in %s" % p)
    assert r["ok"] is True and r["engine"] == "file_io" and r["fastpath"] == "quick_csv_sum"
    assert r["steps"] == 1 and r["verified"] is True
    assert r["value"] == 6
    assert r["say"] == "6\n\n**Sum** of column `price` in `d.csv` (n=3)."
    assert r["trajectory"] == [{"tool": "fs_read", "args": {"path": p}, "ok": True}]


def test_average_en_two_decimals(tmp_path):
    p = _w(tmp_path, "d.csv", "a,b\n1,x\n2,y\n2,z\n")
    r = quick_csv_sum(_ns(), "average of column a in %s" % p)
    assert r["say"].startswith("1.67\n\n**Average** of column `a`")
    assert abs(r["value"] - 5 / 3) < 1e-9


def test_bs_phrasing_sum_and_avg(tmp_path):
    p = _w(tmp_path, "d.csv", "ime,iznos\na,10\nb,20\n")
    r = quick_csv_sum(_ns(), "saberi kolonu iznos u %s" % p)
    assert r["say"] == "30\n\n**Zbir** kolone `iznos` u `d.csv` (n=2)."
    r = quick_csv_sum(_ns(), "prosjek kolona iznos u %s" % p)
    assert r["say"] == "15\n\n**Prosjek** kolone `iznos` u `d.csv` (n=2)."


def test_decimal_comma(tmp_path):
    p = _w(tmp_path, "d.csv", 'a,b\n"1,5",x\n"2,5",y\n')
    r = quick_csv_sum(_ns(), "sum column a in %s" % p)
    assert r["value"] == 4.0
    assert r["say"].startswith("4\n\n")


def test_column_case_insensitive(tmp_path):
    p = _w(tmp_path, "d.csv", "Price,q\n1.5,1\n2,1\n")
    r = quick_csv_sum(_ns(), "sum column PRICE in %s" % p)
    assert r["say"].startswith("3.50\n\n**Sum** of column `Price`")


def test_tsv_delimiter(tmp_path):
    p = _w(tmp_path, "d.tsv", "a\tb\n1\t5\n2\t6\n")
    r = quick_csv_sum(_ns(), "total of column b in %s" % p)
    assert r["value"] == 11 and "`d.tsv`" in r["say"]


def test_auto_column_detection(tmp_path):
    p = _w(tmp_path, "d.csv", "name,val\nx,1\ny,2\nz,3\n")
    r = quick_csv_sum(_ns(), "total %s" % p)
    assert r["value"] == 6 and "`val`" in r["say"]


def test_auto_detect_fails_without_numeric(tmp_path):
    p = _w(tmp_path, "d.csv", "a,b\nx,y\nz,w\n")
    assert quick_csv_sum(_ns(), "total %s" % p) is None


def test_missing_column_falls_back_to_auto(tmp_path):
    p = _w(tmp_path, "d.csv", "a,b\nx,1\ny,2\n")
    r = quick_csv_sum(_ns(), "sum of column zzz in %s" % p)
    assert r["value"] == 3 and "`b`" in r["say"]


def test_named_column_no_numbers(tmp_path):
    p = _w(tmp_path, "d.csv", "a,b\nx,1\ny,2\n")
    assert quick_csv_sum(_ns(), "sum column a in %s" % p) is None


def test_header_only_and_empty(tmp_path):
    assert quick_csv_sum(_ns(), "sum column a in %s" % _w(tmp_path, "h.csv", "a,b\n")) is None
    assert quick_csv_sum(_ns(), "sum column a in %s" % _w(tmp_path, "e.csv", "")) is None


def test_short_rows_skipped(tmp_path):
    p = _w(tmp_path, "d.csv", "a,b\n1,2\n3\n4,5\n")
    r = quick_csv_sum(_ns(), "sum column b in %s" % p)
    assert r["value"] == 7 and "(n=2)" in r["say"]


def test_exception_returns_none(tmp_path):
    p = _w(tmp_path, "d.csv", "a\n1\n2\n")
    ns = _ns()
    ns._num_parse = lambda x: 1 / 0
    assert quick_csv_sum(ns, "sum column a in %s" % p) is None
    del ns._re
    with pytest.raises(AttributeError):
        quick_csv_sum(ns, "sum column a in %s" % p)


def test_wrapper_forwarding(monkeypatch):
    import gama_harness as gh
    seen = {}

    def fake(h, text):
        seen["h"], seen["t"] = h, text
        return {"x": 1}

    monkeypatch.setattr(gh, "_quick_csv_sum_core", fake)
    assert gh._quick_csv_sum("hello") == {"x": 1}
    assert seen["h"] is sys.modules[gh.__name__] and seen["t"] == "hello"
