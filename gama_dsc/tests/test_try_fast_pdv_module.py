"""Offline characterization tests for gama_try_fast_pdv.try_fast_pdv and harness wrapper g.try_fast_pdv."""
import sys
import types
from decimal import Decimal

import pytest

import gama_try_fast_pdv as mod
import gama_harness as g


def _num(s):
    s = str(s).strip().rstrip(".,")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    return Decimal(s)


def _fmt(d):
    return "%s" % Decimal(d).quantize(Decimal("0.01"))


def _ns(allow=True, num=_num, fmt=_fmt, calls=None):
    def allows(key, text):
        if calls is not None:
            calls.append((key, text))
        return allow

    return types.SimpleNamespace(_fmt_sr=fmt, _num_sr=num, _turn_allows=allows)


def run(text, **kw):
    return mod.try_fast_pdv(_ns(**kw), text)


def test_turn_disallowed_returns_none_and_gate_key():
    calls = []
    assert run("PDV 17% na 100", allow=False, calls=calls) is None
    assert calls == [("math.pdv", "PDV 17% na 100")]


def test_single_amount_shape():
    r = run("izracunaj PDV 17% na 100")
    assert r == {
        "ok": True, "say": "117.00", "steps": 1, "engine": "fast-pdv", "fastpath": "pdv",
        "trajectory": [{"tool": "pdv_math", "ok": True,
                        "args": {"neto": "100", "stopa": "17"}}],
    }


@pytest.mark.parametrize("text,say", [
    ("PDV 17% na 100,50", "117.59"),
    ("pdv 17% od neto 100.50", "117.59"),
    ("PDV 17 % na 1.234,56", "1444.44"),
    ("PDV 17% na 0,01", "0.01"),
    ("PDV 17% na 100 KM", "117.00"),
])
def test_single_amount_parsing(text, say):
    r = run(text)
    assert r["fastpath"] == "pdv"
    assert r["say"] == say


def test_rounding_half_up():
    # 0.03*17/100 = 0.0051 -> 0.01 ; total 0.04
    assert run("PDV 17% na 0.03")["say"] == "0.04"


def test_multiple_amounts_table():
    r = run("PDV 17% na 100, 200 i 50")
    assert r["fastpath"] == "pdv_multi"
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "fast-pdv"
    lines = r["say"].split("\n")
    assert lines[0] == "| Osnovica (KM) | PDV 17% (KM) | Ukupno s PDV-om (KM) |"
    assert lines[1] == "|---:|---:|---:|"
    assert lines[2] == "| 100.00 | 17.00 | 117.00 |"
    assert lines[4] == "| 50.00 | 8.50 | 58.50 |"
    assert lines[-1] == "| **Ukupno** | **59.50** | **409.50** |" or "**" in lines[-1]
    assert lines[-1] == "| **Ukupno** | **59.50** | **409.50** |"
    assert r["trajectory"] == [{"tool": "pdv_math", "ok": True,
                                "args": {"rate": "17", "amounts": ["100", "200", "50"]}}]


def test_multi_dedup_and_rate_value_skipped():
    r = run("PDV 17% na 100, 100, 17, 200")
    assert r["trajectory"][0]["args"]["amounts"] == ["100", "200"]


def test_dedup_leaving_single_amount_is_single_path():
    r = run("PDV 17% na 100 i 100")
    assert r["fastpath"] == "pdv"
    assert r["say"] == "117.00"


def test_amounts_capped_at_eight():
    r = run("PDV 17% na " + " ".join(str(i) for i in range(100, 112)))
    assert len(r["trajectory"][0]["args"]["amounts"]) == 8
    assert len(r["say"].split("\n")) == 2 + 8 + 1


def test_decimal_rate_header_formatting():
    r = run("PDV 8.5% na 100 i 200")
    assert r["say"].split("\n")[0].startswith("| Osnovica (KM) | PDV 8.5% (KM)")
    r = run("PDV 8,50% na 100 i 200")
    assert "PDV 8.5% (KM)" in r["say"]


def test_uses_injected_fmt_and_num():
    seen = []

    def fmt(d):
        return "F<%s>" % d

    def num(s):
        seen.append(s)
        return _num(s)

    r = run("PDV 17% na 100 i 200", fmt=fmt, num=num)
    assert "| F<100> | F<17.00> | F<117.00> |" in r["say"]
    assert seen[0] == "17" and "100" in seen and "200" in seen


@pytest.mark.parametrize("text", [
    "kolika je stopa",
    "PDV na 100",
    "PDV 17% bez iznosa",
    "PDV 17% na ",
    "PDV 0% na 100",
    "PDV 17% na 0",
    "PDV 17% na 17",
    "",
    None,
    "100 + 17% = ?",
])
def test_non_pdv_or_no_amount_returns_none(text):
    assert run(text) is None


@pytest.mark.parametrize("text", [
    "procitaj fajl PDV 17% na 100",
    "pročitaj PDV 17% na 100",
    "PDV 17% na 100 /tmp/x",
    "read workspace/a.txt PDV 17% na 100",
    "PDV 17% na 100 skripta.py",
    "nije mijenjan PDV 17% na 100",
])
def test_file_markers_blocked(text):
    assert run(text) is None


def test_non_string_input_coerced():
    assert run(12345) is None
    assert run(None) is None


def test_unicode_text_ok():
    r = run("Izračunaj PDV 17% na 100 KM — čšž")
    assert r["say"] == "117.00"


def test_bad_amount_token_skipped_but_others_used():
    def num(s):
        if s == "999":
            raise ValueError("bad")
        return _num(s)

    r = run("PDV 17% na 999 i 100", num=num)
    assert r["fastpath"] == "pdv"
    assert r["say"] == "117.00"


def test_errors_swallowed_to_none():
    def boom(s):
        raise RuntimeError("x")

    assert run("PDV 17% na 100", num=boom) is None

    def gate(k, t):
        raise RuntimeError("gate")

    ns = types.SimpleNamespace(_fmt_sr=_fmt, _num_sr=_num, _turn_allows=gate)
    assert mod.try_fast_pdv(ns, "PDV 17% na 100") is None


def test_missing_harness_attr_raises():
    with pytest.raises(AttributeError):
        mod.try_fast_pdv(types.SimpleNamespace(), "PDV 17% na 100")


def test_fmt_error_in_multi_returns_none():
    def bad(d):
        raise RuntimeError("fmt")

    assert run("PDV 17% na 100 i 200", fmt=bad) is None


def test_wrapper_forwards_module_and_text(monkeypatch):
    if getattr(g.try_fast_pdv, "__name__", "") != "try_fast_pdv":
        pytest.skip("external profile overrides try_fast_pdv")
    got = []

    def fake(h, t):
        got.append((h, t))
        return {"sentinel": 1}

    monkeypatch.setattr(g, "try_fast_pdv_core", fake)
    assert g.try_fast_pdv("abc") == {"sentinel": 1}
    assert got == [(sys.modules[g.__name__], "abc")]


def test_wrapper_live_harness_smoke():
    r = g.try_fast_pdv("nije PDV tekst")
    assert r is None
