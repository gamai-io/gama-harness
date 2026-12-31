"""Offline characterization tests for gama_try_fast_price_lookup.try_fast_price_lookup and the harness wrapper."""
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_price_lookup import try_fast_price_lookup  # noqa: E402

ROW = {"sifra": "XHD211", "naziv": "Hard disk", "mpc": 123.5, "vpc": 100}
Q = "koja je cijena XHD211 u bazi"


def make_h(result=None, off=None, compound=False, compound_raises=False, exec_raises=None):
    logs, calls = [], []

    def exec_tool(name, args):
        calls.append((name, args))
        if exec_raises:
            raise exec_raises
        return result

    def looks_compound(t):
        if compound_raises:
            raise RuntimeError("boom")
        return compound

    h = types.SimpleNamespace(
        _TL_FAST=types.SimpleNamespace(off=off),
        _looks_compound=looks_compound,
        _re=re,
        exec_tool=exec_tool,
        log=lambda msg, *a, **k: logs.append(msg),
    )
    h.logs, h.calls = logs, calls
    return h


def run(text=Q, **kw):
    h = make_h(**kw)
    return try_fast_price_lookup(h, text), h


# ---------- toggle ----------

def test_fastpath_off_returns_none_without_calls():
    r, h = run(result={"rows": [ROW]}, off=True)
    assert r is None and h.calls == []


def test_off_non_true_values_do_not_disable():
    r, _ = run(result={"rows": [ROW]}, off="yes")
    assert r is not None
    r, _ = run(result={"rows": [ROW]}, off=False)
    assert r is not None


# ---------- gates ----------

@pytest.mark.parametrize("text", [
    None, "", "zdravo svijete",
    "XHD211",                              # no price/db word
    "baza XHD211",                         # no price word
    "promijeni cijenu XHD211 u bazi",      # mutation
    "update cijena XHD211 baza",
    "set mpc XHD211 baza",
    "napravi pdf cijena XHD211 baza",      # document
    "posalji mail cijena XHD211 baza",
    "cijena u bazi bez sifre",             # no sku
    "cijena u bazi " + "x" * 400,          # too long
])
def test_gates_return_none_without_exec(text):
    r, h = run(text, result={"rows": [ROW]})
    assert r is None and h.calls == []


def test_compound_rejected():
    r, h = run(result={"rows": [ROW]}, compound=True)
    assert r is None and h.calls == []


def test_compound_exception_ignored():
    r, h = run(result={"rows": [ROW]}, compound_raises=True)
    assert r is not None and len(h.calls) == 1


def test_stop_prefix_trimmed_to_question():
    long_prefix = "stani " + "a" * 450 + " samo reci cijena XHD211 u bazi"
    r, h = run(long_prefix, result={"rows": [ROW]})
    assert r is not None and r["price"]["sifra"] == "XHD211"


def test_stop_prefix_without_cut_uses_rest():
    r, h = run("stop cijena XHD211 u bazi", result={"rows": [ROW]})
    assert r is not None


def test_stop_alone_falls_back_to_original_and_none():
    r, h = run("stop", result={"rows": [ROW]})
    assert r is None


# ---------- sku / query ----------

def test_lowercase_sku_uppercased_and_query_shape():
    r, h = run("cijena xhd211 u bazi", result={"rows": [ROW]})
    assert r is not None
    name, args = h.calls[0]
    assert name == "sql"
    assert args["query"] == ("SELECT TOP 3 RTRIM(sifmat) AS sifra, RTRIM(nazivmat) AS naziv, mpc, vpc "
                             "FROM dbo.mat WHERE RTRIM(sifmat) = 'XHD211' OR eancod LIKE '%XHD211%'")


def test_numeric_sku_fallback():
    r, h = run("mpc artikla 12345678 u bazi", result={"rows": [ROW]})
    assert r is not None
    assert "'12345678'" in h.calls[0][1]["query"]


def test_short_numeric_not_sku():
    r, h = run("mpc artikla 123 u bazi", result={"rows": [ROW]})
    assert r is None and h.calls == []


# ---------- result shape ----------

def test_success_shape():
    r, h = run(result={"rows": [ROW]})
    assert r["ok"] is True and r["steps"] == 1
    assert r["engine"] == "price_lookup" and r["fastpath"] == "price_lookup"
    assert r["verified"] is True
    assert r["say"] == ("**XHD211 — Hard disk** (baza appdb2)\n- MPC (maloprodajna): **123,50 KM**\n"
                        "- VPC (veleprodajna): **100,00 KM**")
    assert r["proof"] == {"verified": True, "checks": ["sql dbo.mat"], "edited": [],
                          "note": "sifra=XHD211 mpc=123.5 vpc=100"}
    assert r["trajectory"] == [{"tool": "sql", "ok": True,
                                "args": {"query": "SELECT sifra,naziv,mpc,vpc FROM dbo.mat WHERE sifra=XHD211",
                                         "db": "appdb2"}, "rows": 1}]
    assert r["evidence_sources"] == [{"type": "sql", "db": "appdb2", "query": "dbo.mat sifra=XHD211", "rows": 1}]
    assert r["price"] == {"sifra": "XHD211", "naziv": "Hard disk", "mpc": 123.5, "vpc": 100}
    assert any(m.startswith("PRICE_LOOKUP_V1: XHD211 mpc=123.5") for m in h.logs)


def test_data_key_and_nested_result():
    r, _ = run(result={"data": [ROW]})
    assert r["price"]["sifra"] == "XHD211"
    r, _ = run(result={"result": {"result": {"rows": [ROW]}}})
    assert r["price"]["sifra"] == "XHD211"


def test_rows_dict_with_rows():
    r, _ = run(result={"rows": {"rows": [ROW]}})
    assert r["price"]["sifra"] == "XHD211"


def test_too_deep_nesting_is_none():
    r, h = run(result={"result": {"result": {"result": {"rows": [ROW]}}}})
    assert r is None
    assert any("nema redova" in m for m in h.logs)


def test_list_row_zipped():
    r, _ = run(result={"rows": [["A1", "Naziv", "5", "4"]]})
    assert r["price"] == {"sifra": "A1", "naziv": "Naziv", "mpc": "5", "vpc": "4"}
    assert "**5,00 KM**" in r["say"] and "**4,00 KM**" in r["say"]


def test_tuple_row_short_zip():
    r, _ = run(result={"rows": [("A1",)]})
    assert r["price"] == {"sifra": "A1", "naziv": "", "mpc": None, "vpc": None}
    assert r["say"].count("**? KM**") == 2


def test_multiple_rows_uses_first():
    other = {"sifra": "ZZ", "naziv": "x", "mpc": 1, "vpc": 1}
    r, _ = run(result={"rows": [ROW, other]})
    assert r["price"]["sifra"] == "XHD211"


def test_missing_sifra_falls_back_to_sku_and_name_truncated():
    row = {"naziv": "N" * 100, "mpc": "bad", "vpc": None}
    r, _ = run("cijena xhd211 u bazi", result={"rows": [row]})
    assert r["price"]["sifra"] == "XHD211"
    assert r["say"].startswith("**XHD211 — " + "N" * 60 + "**")
    assert r["price"]["naziv"] == "N" * 100
    assert r["say"].count("? KM") == 2


# ---------- None paths ----------

@pytest.mark.parametrize("result", [None, "text", 5, [], {}, {"rows": []}, {"error": "x"},
                                    {"rows": ["string"]}, {"rows": [5]}])
def test_non_usable_results_return_none(result):
    r, h = run(result=result)
    assert r is None
    assert len(h.calls) == 1


def test_no_rows_logs_truncated_response():
    r, h = run(result={"error": "e" * 500})
    assert r is None
    msg = [m for m in h.logs if "nema redova za XHD211" in m][0]
    assert len(msg) < 200


def test_exec_tool_exception_returns_none_and_logs():
    r, h = run(exec_raises=RuntimeError("db down"))
    assert r is None
    assert any("PRICE_LOOKUP_V1 greska: db down" in m for m in h.logs)


def test_exec_exception_and_log_failure_still_none():
    h = make_h(exec_raises=RuntimeError("x"))

    def bad_log(*a, **k):
        raise RuntimeError("log dead")

    h.log = bad_log
    assert try_fast_price_lookup(h, Q) is None


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_price_lookup import try_fast_price_lookup as try_fast_price_lookup_core" in src
    assert ("def try_fast_price_lookup(text):\n"
            "    return try_fast_price_lookup_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour():
    mod = types.ModuleType("fake_harness_pl")
    h = make_h(result={"rows": [ROW]})
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_price_lookup_core = try_fast_price_lookup
    exec("def try_fast_price_lookup(text):\n    return try_fast_price_lookup_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_price_lookup(Q)
        assert r["fastpath"] == "price_lookup"
        assert h.calls and h.calls[0][0] == "sql"
        assert mod.try_fast_price_lookup("zdravo") is None
    finally:
        sys.modules.pop(mod.__name__, None)
