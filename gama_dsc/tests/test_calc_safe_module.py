"""Characterization tests for extracted gama_calc_safe.calc_safe and harness wrapper."""
import math
import os
import re
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import gama_calc_safe as mod  # noqa: E402

H = types.SimpleNamespace(_re=re)


def calc(expr):
    return mod.calc_safe(H, expr)


@pytest.mark.parametrize("expr,expected", [
    ("1+2", 3),
    ("2*3+4", 10),
    ("2+3*4", 14),
    ("(2+3)*4", 20),
    ("10-4-3", 3),
    ("10/4", 2.5),
    ("10%3", 1),
    ("-5+2", -3),
    ("+7", 7),
    ("--3", 3),
    ("  1 + 1  ", 2),
])
def test_arithmetic(expr, expected):
    assert calc(expr) == expected


def test_int_vs_float_types():
    assert isinstance(calc("2+3"), int)
    assert isinstance(calc("4/2"), float)
    assert calc("4/2") == 2.0


@pytest.mark.parametrize("expr,expected", [
    ("2**10", 1024),
    ("2**-1", 0.5),
    ("2**64", 2 ** 64),
    ("2**3**2", 512),
])
def test_pow(expr, expected):
    assert calc(expr) == expected


@pytest.mark.parametrize("expr", ["2**65", "2**100", "2**1000000"])
def test_pow_exponent_too_large(expr):
    with pytest.raises(ValueError, match="eksponent prevelik"):
        calc(expr)


def test_decimals_and_comma():
    assert calc("1.5+2.5") == 4.0
    assert calc("1,5+2") == 3.5  # comma treated as decimal point
    assert calc("0.1*3") == pytest.approx(0.3)
    assert calc("1e3") == 1000.0
    assert math.isfinite(calc("1e3"))


@pytest.mark.parametrize("expr,expected", [
    ("10% of 200", 20.0),
    ("10 % OF 200", 20.0),
    ("15% od 80", 12.0),
    ("12,5% of 8", 1.0),
    ("50 posto od 10", 5.0),
    ("  25%of 4  ", 1.0),
])
def test_percent_forms(expr, expected):
    r = calc(expr)
    assert isinstance(r, float)
    assert r == pytest.approx(expected)


@pytest.mark.parametrize("expr", [
    "abs(-3)", "sin(1)", "__import__('os')", "(1).real", "x+1", "'a'",
    "None", "1 if 1 else 2", "[1]", "{1:2}", "1<2", "1//2", "2<<1",
    "~1", "not 1", "1j", "lambda: 1", "().__class__", "'a'*3", "10% of",
])
def test_disallowed_expressions_valueerror(expr):
    with pytest.raises(ValueError, match="nedozvoljen izraz"):
        calc(expr)


@pytest.mark.parametrize("expr", ["1+", "(", "2 2", "$", "1+*2", "hello world"])
def test_syntax_errors(expr):
    with pytest.raises(SyntaxError):
        calc(expr)


def test_true_constant_is_returned_unchanged():
    # bool is a subclass of int, so _ev accepts Constant(True) and returns it
    assert calc("True") is True


@pytest.mark.parametrize("expr", ["", "   ", None, 0, False])
def test_empty_or_falsy_is_syntax_error(expr):
    with pytest.raises(SyntaxError):
        calc(expr)


@pytest.mark.parametrize("expr", ["1/0", "1%0", "5/(3-3)", "1/0.0"])
def test_division_by_zero(expr):
    with pytest.raises(ZeroDivisionError):
        calc(expr)


def test_injection_not_executed(tmp_path):
    marker = tmp_path / "pwned"
    with pytest.raises(ValueError):
        calc(f"__import__('os').system('touch {marker}')")
    assert not marker.exists()
    with pytest.raises(SyntaxError):
        calc("1; import os")


@pytest.mark.parametrize("expr", ["٣+٤", "2×3", "é", "２+３"])
def test_unicode_inputs_rejected(expr):
    with pytest.raises((SyntaxError, ValueError)):
        calc(expr)


def test_non_str_inputs():
    assert calc(5) == 5
    assert calc(2.5) == 2.5
    with pytest.raises(ValueError):
        calc([1])  # str([1]) -> "[1]" -> list node


def test_uses_harness_re_dependency():
    calls = []

    class FakeRe:
        def match(self, pattern, text):
            calls.append(text)
            return re.match(pattern, text)

    h = types.SimpleNamespace(_re=FakeRe())
    assert mod.calc_safe(h, "10% of 50") == 5.0
    assert calls == ["10% of 50"]
    assert mod.calc_safe(h, "1+1") == 2
    assert calls == ["10% of 50", "1+1", "1+1"]


def test_missing_re_attribute():
    with pytest.raises(AttributeError):
        mod.calc_safe(types.SimpleNamespace(), "1+1")


def test_wrapper_forwarding(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = []

    def fake(harness, expr):
        seen.append((harness, expr))
        return "sentinel"

    monkeypatch.setattr(gh, "_calc_safe_core", fake)
    assert gh._calc_safe("1+1") == "sentinel"
    assert seen == [(sys.modules[gh.__name__], "1+1")]


def test_wrapper_real_result():
    gh = pytest.importorskip("gama_harness")
    assert gh._calc_safe("20% of 50") == 10.0
    assert gh._calc_safe("2**5") == 32
    with pytest.raises(ValueError):
        gh._calc_safe("abs(1)")
