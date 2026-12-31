"""Offline characterization tests for gama_math_answer.math_answer_core and the harness wrapper."""
import re
from types import SimpleNamespace

import pytest

import gama_math_answer as gm


def _num(s):
    return float(str(s).replace(",", ".").rstrip("."))


def _fmtnum(v):
    v = float(v)
    return str(int(v)) if v == int(v) else ("%.4f" % v).rstrip("0").rstrip(".")


def _ns(**over):
    d = dict(
        _agent_first=lambda: False,
        _f2=lambda v: "%.2f" % v,
        _fmtnum=_fmtnum,
        _is_code_task=lambda t: False,
        _num=_num,
        _re=re,
        _sc_math_ok=lambda t: False,
        _sc_numeric_ok=lambda t: False,
        _turn_route=lambda t: {"allow_fastpath": True, "owner": "math.calc"},
    )
    d.update(over)
    return SimpleNamespace(**d)


def run(text, **over):
    return gm.math_answer_core(_ns(**over), text)


# ---- gating -------------------------------------------------------------

def test_route_not_math_owner_returns_none():
    assert run("2+3", _turn_route=lambda t: {"allow_fastpath": True, "owner": "chat.x"}) is None


def test_route_fastpath_disallowed_returns_none():
    assert run("2+3", _turn_route=lambda t: {"allow_fastpath": False, "owner": "math.calc"}) is None


def test_route_exception_is_ignored():
    def boom(t):
        raise RuntimeError("x")
    assert run("2+3", _turn_route=boom)["say"] == "2+3 = **5**"


def test_chat_without_digits_none():
    assert run("bok, kako si?") is None
    assert run("") is None
    assert run(None) is None


def test_question_with_numbers_returns_none():
    assert run("what is 2 and 3") is None
    assert run("koja je cijena 5 i 6") is None


def test_code_task_none():
    assert run("2+3", _is_code_task=lambda t: True) is None


def test_agent_first_blocks_unless_shortcircuit():
    assert run("2+3", _agent_first=lambda: True) is None
    assert run("2+3", _agent_first=lambda: True, _sc_math_ok=lambda t: True)["say"] == "2+3 = **5**"
    assert run("2+3", _agent_first=lambda: True, _sc_numeric_ok=lambda t: True)["say"] == "2+3 = **5**"


def test_gate_helper_exception_ignored():
    def boom(t):
        raise ValueError
    assert run("2+3", _is_code_task=boom)["fastpath"] == "math"


def test_invoice_words_none():
    assert run("ponuda 10 + 5") is None
    assert run("napravi racun 100") is None


# ---- percent ------------------------------------------------------------

def test_simple_percent():
    r = run("10% od 200")
    assert r == {"ok": True, "say": "10% od 200 = **20.00**", "steps": 0,
                 "engine": "math", "fastpath": "math_pct"}


def test_percent_rounds_half_up_comma_decimal():
    assert run("12,5% od 10")["say"] == "12,5% od 10 = **1.25**"
    assert run("1% od 0.5")["say"].endswith("**0.01**")


def test_nested_percent():
    r = run("10% od (100 + 20% od 50)")
    assert r == {"ok": True, "say": "10% od (100 + 20% od 50) = **11.00**",
                 "engine": "math", "fastpath": "math_nested"}


def test_multiple_percents_without_nesting_none():
    assert run("10% od 100 i 5% od 50") is None
    assert run("5% (3)") is None


# ---- PDV / rabat / marza -----------------------------------------------

def test_vat_default_rate():
    r = run("100 sa pdv")
    assert r["say"] == "100.00 + PDV 17% = **117.00**"
    assert r["fastpath"] == "math"


def test_vat_explicit_rate():
    assert run("200 plus pdv 10")["say"] == "200.00 + PDV 10% = **220.00**"


def test_vat_bez_pdv_extracts():
    r = run("117 bez pdv")
    assert r["fastpath"] == "math_bez_pdv"
    assert "= **100.00** (PDV 17.00)" in r["say"]


def test_rabat():
    r = run("1000 km sa rabatom 10%")
    assert r["fastpath"] == "math"
    assert "**Cijena nakon rabata: 900.00**" in r["say"]


def test_rabat_plus_pdv():
    r = run("1000 km sa rabatom 10% i pdv 17%")
    assert "Ukupno sa PDV: 1053.00" in r["say"]


def test_marza():
    r = run("marza vpc 100 mpc 150")
    assert "50.00 KM" in r["say"]
    assert "50.00%" in r["say"]
    assert "Koeficijent: **1.5000**" in r["say"]


# ---- arithmetic ---------------------------------------------------------

@pytest.mark.parametrize("text,say", [
    ("2+3", "2+3 = **5**"),
    ("koliko je 2 x 3", "2 x 3 = **6**"),
    ("izracunaj 10/4", "10/4 = **2.5**"),
    ("(1+2)*3?", "(1+2)*3 = **9**"),
    ("2 plus 3", None),  # words only normalised between digits -> "2 + 3"
    ("5 puta 4", "5 * 4 = **20**"),
    ("2**3", "2**3 = **8**"),
    ("7%3", "7%3 = **1**"),
    ("1.000+1", "1.000+1 = **1001**"),
])
def test_arithmetic(text, say):
    r = run(text)
    if text == "2 plus 3":
        assert r["say"] == "2 + 3 = **5**"
    else:
        assert r["say"] == say
    assert r["ok"] is True and r["engine"] == "math"


@pytest.mark.parametrize("text", [
    "2+", "1/0", "koliko je 1+(2", "2 ** ", "__import__('os')", "abc", "5 kuna", "1 2 3 a",
])
def test_invalid_or_unsafe_rejected(text):
    assert run(text) is None


def test_missing_namespace_attr_raises():
    ns = _ns()
    del ns._num
    with pytest.raises(AttributeError):
        gm.math_answer_core(ns, "2+3")


# ---- harness wrapper ----------------------------------------------------

def test_wrapper_delegates_with_harness_module(monkeypatch):
    import gama_harness as g
    seen = {}

    def fake(h, text):
        seen["h"], seen["text"] = h, text
        return {"ok": True, "say": "x"}

    monkeypatch.setattr(g, "_math_answer_core_core", fake)
    assert g._math_answer_core("hi") == {"ok": True, "say": "x"}
    assert seen["h"] is g and seen["text"] == "hi"


def test_math_answer_sets_calc_ctx_from_last_bold_number(monkeypatch):
    import gama_harness as g
    if getattr(g.math_answer, "__name__", "") != "math_answer":
        pytest.skip("external profile masks math_answer")
    calls = []
    monkeypatch.setattr(g, "_math_answer_core", lambda t: {"ok": True, "say": "a **1** b **2,50**"})
    monkeypatch.setattr(g, "_calc_ctx_set", lambda sid, v: calls.append(v))
    assert g.math_answer("q")["ok"] is True
    assert calls == [2.5]


def test_math_answer_passthrough_none(monkeypatch):
    import gama_harness as g
    monkeypatch.setattr(g, "_math_answer_core", lambda t: None)
    assert g.math_answer("q") is None
