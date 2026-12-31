"""Offline characterization tests for gama_zbroj.zbroj and gama_harness.zbroj."""
import re
import sys
import types

import pytest

import gama_harness as g
import gama_zbroj as mod


def _harness():
    """Provide only the live harness dependency used by the extracted module."""
    return types.SimpleNamespace(_re=re)


def test_arithmetic_expressions_and_exact_shape():
    h = _harness()
    cases = [
        ("2 + 3 * 4", 14),
        ("(2 + 3) * 4", 20),
        ("-2**3", -8),
        ("17 // 5", 3),
        ("17 % 5", 2),
        ("2 ** 10", 1024),
        ("1,5 + 2,25", 3.75),
    ]
    for expr, value in cases:
        result = mod.zbroj(h, expr)
        assert result == {"ok": True, "expr": expr, "value": value}


@pytest.mark.parametrize("expr", ["", "   ", "2 +", "1 / 0", "unknown", "__import__('os')", "2 < 3"])
def test_invalid_inputs_have_error_shape(expr):
    result = mod.zbroj(_harness(), expr)
    assert set(result) == {"ok", "err"}
    assert result["ok"] is False
    assert result["err"].startswith("zbroj: ")


def test_natural_language_percentage_shape_and_value():
    result = mod.zbroj(_harness(), "15% od 340")
    assert result == {
        "ok": True,
        "expr": "15% od 340",
        "value": 51.0,
        "say": "15% od 340 = 51.00",
    }


def test_precision_is_decimal_for_natural_language_operations():
    result = mod.zbroj(_harness(), "1200 bez PDV")
    assert result["ok"] is True
    assert result["value"] == pytest.approx(1200 / 1.17)
    assert result["say"] == "1200.00 bez PDV = 1025.64 (PDV 174.36)"

    result = mod.zbroj(_harness(), "100 EUR u KM")
    assert result["value"] == pytest.approx(195.583)
    assert result["say"] == "100.00 EUR = 195.58 KM (1 EUR = 1,95583 KM)"


def test_pdv_and_reverse_currency_precision():
    pdv = mod.zbroj(_harness(), "1200 + PDV 17%")
    assert pdv == {"ok": True, "expr": "1200 + PDV 17%", "value": 1404.0,
                  "say": "1200.00 + PDV 17% = 1404.00"}

    eur = mod.zbroj(_harness(), "500 KM u EUR")
    assert eur["value"] == pytest.approx(500 / 1.95583)
    assert eur["say"] == "500.00 KM = 255.65 EUR (1 EUR = 1,95583 KM)"


def test_fake_harness_regex_namespace_is_used():
    class RegexProxy:
        def __init__(self):
            self.calls = []

        def sub(self, pattern, repl, value):
            self.calls.append(("sub", pattern))
            return re.sub(pattern, repl, value)

        def search(self, pattern, value):
            self.calls.append(("search", pattern))
            return re.search(pattern, value)

    regex = RegexProxy()
    result = mod.zbroj(types.SimpleNamespace(_re=regex), "15% od 340")
    assert result["value"] == 51.0
    assert regex.calls and regex.calls[0][0] == "sub"


def test_harness_wrapper_forwards_namespace_and_expression(monkeypatch):
    seen = []

    def fake(harness, expr):
        seen.append((harness, expr))
        return {"sentinel": True}

    monkeypatch.setattr(g, "zbroj_core", fake)
    assert g.zbroj("(7 + 1) * 2") == {"sentinel": True}
    assert seen == [(sys.modules[g.__name__], "(7 + 1) * 2")]

