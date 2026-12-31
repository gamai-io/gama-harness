"""Offline characterization tests for gama_try_fast_math_check and its wrapper."""
import types

import pytest

import gama_try_fast_math_check as m
import gama_harness as g

H = types.SimpleNamespace()


def run(text):
    return m.try_fast_math_check(H, text)


def test_correct_addition():
    r = run("2+2=4")
    assert r == {"ok": True, "say": "Tačno: 2 + 2 = 4.", "steps": 0,
                 "engine": "fast-math-check", "fastpath": "math_check",
                 "trajectory": [{"tool": "math_check", "ok": True}]}


def test_wrong_addition_shape():
    r = run("2+2=5")
    assert r["ok"] is True and r["steps"] == 0
    assert r["say"] == "Netačno: **2 + 2 = 4**, ne 5."
    assert r["engine"] == "fast-math-check" and r["fastpath"] == "math_check"
    assert r["trajectory"] == [{"tool": "math_check", "ok": True,
                                "args": {"expr": "2+2", "actual": "4"}}]


@pytest.mark.parametrize("text,ok", [
    ("7-10=-3", True), ("6*7=42", True), ("20/4=5", True),
    ("7-10=3", False), ("6*7=41", False), ("20/4=6", False),
])
def test_operators(text, ok):
    r = run(text)
    assert r["say"].startswith("Tačno") == ok
    assert r["say"].startswith("Netačno") == (not ok)


def test_spaces_and_text_around():
    assert run("Da li je 12 * 12 = 144 tačno?")["say"] == "Tačno: 12 * 12 = 144."


def test_decimals_dot_and_comma():
    assert run("0.1+0.2=0.3")["say"].startswith("Tačno")
    assert run("1,5+2,5=4")["say"] == "Tačno: 1.5 + 2.5 = 4."
    assert run("1.5*2=4")["say"] == "Netačno: **1.5 * 2 = 3**, ne 4."


def test_fraction_formatting():
    r = run("1/3=0.5")
    assert r["say"] == "Netačno: **1 / 3 = 0.333333**, ne 0.5."
    assert r["trajectory"][0]["args"] == {"expr": "1/3", "actual": "0.333333"}


def test_division_by_zero_none():
    assert run("5/0=0") is None


def test_parentheses_not_supported():
    assert run("(1+2)=3") is None
    # inner binary equation inside parentheses is still matched by the regex
    r = run("(2+3)=5")
    assert r is None


def test_percent_not_detected():
    assert run("50% of 10 = 5") is None
    assert run("10%=0.1") is None


def test_no_equation_none():
    assert run("koliko je 2+2") is None
    assert run("hello world") is None
    assert run("") is None


@pytest.mark.parametrize("val", [None, 0, [], b"", object, 12345])
def test_nonstring_inputs_do_not_raise(val):
    assert run(val) is None


def test_non_string_with_str_equation():
    class S:
        def __str__(self):
            return "3+4=7"
    assert run(S())["say"] == "Tačno: 3 + 4 = 7."


def test_unicode_text():
    assert run("Šta je 2+2=4? ćčž")["say"].startswith("Tačno")
    assert run("２＋２＝４") is None


def test_negative_numbers():
    assert run("-3+5=2")["say"] == "Tačno: -3 + 5 = 2."
    assert run("5 - -3 = 8")["say"] == "Tačno: 5 - -3 = 8."


def test_guard_long_text():
    assert run("2+2=5 " + "x" * 230) is None


@pytest.mark.parametrize("text", [
    "```\n2+2=4\n```", "TASK.md: 2+2=4", "solution.py 2+2=4",
    "implement 2+2=4", "def f(x): 2+2=4", "implementiraj 2+2=4",
])
def test_guards(text):
    assert run(text) is None


def test_harness_ignored():
    assert m.try_fast_math_check(None, "1+1=2")["say"] == "Tačno: 1 + 1 = 2."


def _wrapper_available():
    w = getattr(g, "try_fast_math_check", None)
    if w is None or getattr(w, "__module__", None) != g.__name__ or w.__name__ != "try_fast_math_check" \
            or "try_fast_math_check_core" not in getattr(getattr(w, "__code__", None), "co_names", ()):
        if g._external_profile():
            pytest.skip("external-profile fastpath overrides try_fast_math_check wrapper")
        pytest.fail("try_fast_math_check wrapper unexpectedly overridden in non-external profile")
    return w


def test_wrapper_forwarding(monkeypatch):
    _wrapper_available()
    calls = []

    def fake(h, text):
        calls.append((h, text))
        return {"sentinel": 1}

    monkeypatch.setattr(g, "try_fast_math_check_core", fake)
    assert g.try_fast_math_check("abc") == {"sentinel": 1}
    assert calls == [(g, "abc")]


def test_wrapper_real_result():
    _wrapper_available()
    assert g.try_fast_math_check("2+2=5")["say"] == "Netačno: **2 + 2 = 4**, ne 5."
    assert g.try_fast_math_check("nothing") is None
