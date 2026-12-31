"""Offline characterization tests for gama_sc_p8_math and its harness wrapper."""

import re
from types import SimpleNamespace

import pytest

import gama_sc_p8_math as gm


def _ns(**over):
    values = {
        "_SC_P8_EXPR_RE": re.compile(r"^[\d\s+\-*/%().,x]+$", re.I),
        "_SC_P8_PCT_RE": re.compile(r"\d+(?:[.,]\d+)?\s*%\s*(?:od|na)\s*\d+", re.I),
        "_is_code_task": lambda value: False,
        "_re": re,
        "_sc_call": lambda name, args: {"ok": True, "value": 5},
        "_sc_math_ok": lambda value: True,
        "math_answer": lambda value: {"ok": True, "say": "answer", "fastpath": "math_pct"},
    }
    values.update(over)
    return SimpleNamespace(**values)


def run(t, raw=None, **over):
    return gm.sc_p8_math(_ns(**over), t, raw=raw)


# ---- trigger regexes -----------------------------------------------------

@pytest.mark.parametrize("text", ["10% od 200", "1,5 % NA 10", "10% od २००"])
def test_percentage_trigger_regex_positive_including_unicode_digits(text):
    assert _ns()._SC_P8_PCT_RE.search(text)


@pytest.mark.parametrize("text", ["10% of 200", "10 percent od 200", "10% 200", "10% od"])
def test_percentage_trigger_regex_negative(text):
    assert not _ns()._SC_P8_PCT_RE.search(text)


@pytest.mark.parametrize("text", ["2+2", "1,5x2", "(10-3)%2", "2 X 3"])
def test_expression_trigger_regex_positive(text):
    assert _ns()._SC_P8_EXPR_RE.fullmatch(text)


@pytest.mark.parametrize("text", ["2 + 2 = 4", "šta 2+2", "2×2", "2 plus 2"])
def test_expression_trigger_regex_negative_including_unicode(text):
    assert not _ns()._SC_P8_EXPR_RE.fullmatch(text)


# ---- input and early gates ----------------------------------------------

@pytest.mark.parametrize("t,raw", [(None, None), ("", None), (23, None)])
def test_none_empty_int_and_empty_raw_variants_are_safe(t, raw):
    assert run(t, raw=raw) is None


def test_empty_raw_falls_back_to_t():
    assert run("2+2", raw="") == {"say": "2+2 = **5**", "engine_math": "safe_calc"}


def test_code_task_skips_before_normalization_and_preserves_raw():
    seen = []

    def is_code(value):
        seen.append(value)
        return True

    assert run("2+2", raw="raw code", _is_code_task=is_code) is None
    assert seen == ["raw code"]


def test_code_task_error_is_ignored():
    def boom(value):
        raise RuntimeError("classifier unavailable")

    assert run("2+2", _is_code_task=boom)["engine_math"] == "safe_calc"


# ---- math_answer branch --------------------------------------------------

def test_math_answer_success_uses_raw_and_returns_projected_shape():
    seen = []

    def answer(value):
        seen.append(value)
        return {"ok": True, "say": "**20**", "fastpath": "math_pct", "extra": 1}

    assert run("10% od 200", raw="original", math_answer=answer) == {
        "say": "**20**", "engine_math": "math_pct"
    }
    assert seen == ["original"]


@pytest.mark.parametrize("result", [None, {}, {"ok": False, "say": "x"},
                                     {"ok": True, "say": ""}, {"ok": True}])
def test_math_answer_none_failure_and_incomplete_shapes_return_none(result):
    assert run("10% od 200", math_answer=lambda value: result) is None


def test_math_answer_error_is_swallowed():
    def boom(value):
        raise ValueError("bad math backend")

    assert run("izracunaj 2+2", math_answer=boom)["engine_math"] == "safe_calc"


def test_prompt_trigger_calls_math_answer_without_percentage():
    seen = []

    def answer(value):
        seen.append(value)
        return {"ok": True, "say": "4", "fastpath": None}

    assert run("koliko je 2+2", math_answer=answer) == {"say": "4", "engine_math": None}
    assert seen == ["koliko je 2+2"]


# ---- PDV branch ----------------------------------------------------------

def test_pdv_success_has_exact_shape_and_does_not_need_math_answer():
    assert run("100 sa pdv", math_answer=lambda value: pytest.fail("not called")) == {
        "say": "100 + PDV 17% = **117.00**", "engine_math": "pdv"
    }


def test_pdv_explicit_percent_and_malformed_pdv_fall_through():
    assert run("200 pdv 10%") == {"say": "200 + PDV 10% = **220.00**", "engine_math": "pdv"}
    assert run("pdv") is None


def test_pdv_decimal_error_is_swallowed():
    assert run("100 sa pdv", _re=SimpleNamespace(
        search=re.search, findall=lambda pattern, text: ["not-a-number"],
        match=lambda pattern, text: None,
    )) is None


# ---- safe_calc branch ----------------------------------------------------

def test_safe_calc_success_projects_zero_value_and_normalizes_expression():
    seen = []

    def call(name, args):
        seen.append((name, args))
        return {"ok": True, "value": 0}

    assert run("koliko je 2×3", _sc_call=call, math_answer=lambda value: None) is None
    assert run("koliko je 2x3", _sc_call=call, math_answer=lambda value: None) == {
        "say": "koliko je 2x3 = **0**", "engine_math": "safe_calc"
    }
    assert seen == [("safe_calc", {"expr": "2*3"})]


@pytest.mark.parametrize("result", [None, {}, {"ok": False, "value": 5},
                                     {"ok": True, "value": None}])
def test_safe_calc_none_failure_and_incomplete_shapes_return_none(result):
    assert run("2+3", _sc_call=lambda name, args: result) is None


def test_safe_calc_error_is_swallowed():
    def boom(name, args):
        raise RuntimeError("calculator unavailable")

    assert run("2+3", _sc_call=boom) is None


def test_sc_math_ok_controls_prefix_stripping_and_errors_fall_back():
    seen = []

    def math_ok(value):
        seen.append(value)
        return True

    def call(name, args):
        assert args == {"expr": "2+3"}
        return {"ok": True, "value": 5}

    assert run("koliko je 2+3", _sc_math_ok=math_ok, _sc_call=call,
               math_answer=lambda value: None)["engine_math"] == "safe_calc"
    assert seen == ["koliko je 2+3"]

    def bad_math_ok(value):
        raise TypeError("bad gate")

    assert run("2+3", _sc_math_ok=bad_math_ok, _sc_call=call)["say"] == "2+3 = **5**"


# ---- harness wrapper -----------------------------------------------------

def test_harness_wrapper_defaults_raw_to_none_and_forwards_keyword(monkeypatch):
    import gama_harness as harness

    seen = []

    def fake(h, t, *, raw=None):
        seen.append((h, t, raw))
        return {"ok": True}

    monkeypatch.setattr(harness, "_sc_p8_math_core", fake)
    assert harness._sc_p8_math("2+2") == {"ok": True}
    assert harness._sc_p8_math("2+2", raw="raw text") == {"ok": True}
    assert seen == [(harness, "2+2", None), (harness, "2+2", "raw text")]
