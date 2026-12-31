"""Offline characterization tests for gama_unverified_number_guard.unverified_number_guard and harness wrapper."""
import json
import re
import types

import pytest

import gama_unverified_number_guard as gu
import gama_harness as g


def _variants(tok):
    t = str(tok or "")
    v = {t, t.replace(".", "").replace(",", ""), t.replace(",", "."),
         t.replace(".", "").replace(",", ".")}
    return {x for x in v if x}


def ns(profile="business", **kw):
    d = dict(
        _BIZ_NUM_TOOLS=frozenset(("sql", "read", "web_search")),
        _NUM_GUARD_RE=re.compile(r"\d+(?:[.,]\d+)*"),
        _num_variants=_variants,
        _profile=lambda: profile,
        _re=re,
        json=json,
    )
    d.update(kw)
    return types.SimpleNamespace(**d)


def run(say, tools=None, h=None, **kw):
    if tools is None:
        tools = [{"tool": "sql", "args": {"q": "x"}}]
    return gu.unverified_number_guard(h or ns(), say, tools, **kw)


# ---- gates ----
def test_non_business_profile_empty():
    assert run("Total 98765", h=ns(profile="dev")) == []


def test_math_engine_skipped_case_insensitive():
    assert run("Total 98765", engine="MathSolver") == []
    assert run("Total 98765", engine=None) == ["98765"]


def test_empty_or_numberless_say():
    assert run("") == []
    assert run(None) == []
    assert run("no digits here") == []


def test_no_tools_or_non_dict_tools():
    assert run("98765", tools=[]) == []
    assert gu.unverified_number_guard(ns(), "98765", None) == []
    assert run("98765", tools=["sql", 3]) == []


def test_non_business_tool_skipped():
    assert run("98765", tools=[{"tool": "bash"}]) == []


def test_business_tool_by_name_key_and_prefix():
    assert run("98765", tools=[{"name": "SQL"}]) == ["98765"]
    assert run("98765", tools=[{"tool": "read:file"}]) == ["98765"]
    assert run("98765", tools=[{"tool": "  "}]) == []


# ---- evidence extraction ----
def test_number_in_text_is_verified():
    assert run("Total 98765", text="rows: 98765") == []


def test_number_in_sources_str_and_obj():
    assert run("Total 98765", sources=["abc 98765"]) == []
    assert run("Total 98765", sources=[{"v": 98765}]) == []
    assert run("Total 98765", sources=[{"v": 11111}]) == ["98765"]


def test_number_in_tool_args_and_result():
    assert run("Total 98765", tools=[{"tool": "sql", "args": {"n": 98765}}]) == []
    assert run("Total 98765", tools=[{"tool": "sql", "result": "98765 rows"}]) == []


def test_sources_unserializable_falls_back_to_str():
    class Bad:
        def __str__(self):
            return "val 98765"
    # default=str handles it
    assert run("Total 98765", sources=[Bad()]) == []


def test_tools_json_failure_falls_back_to_str():
    class J:
        def dumps(self, *a, **k):
            raise ValueError("boom")
    h = ns(json=types.SimpleNamespace(dumps=J().dumps))
    # tools str fallback still contains number; sources str fallback too
    assert run("Total 98765", tools=[{"tool": "sql", "n": 98765}], h=h) == []
    assert run("Total 98765", tools=[{"tool": "sql"}], sources=[{"a": 98765}], h=h) == []


# ---- variants / formatting ----
def test_variants_thousand_separators_and_decimal():
    assert run("Iznos 1.234,50 EUR", text="1234.50") == []
    assert run("Iznos 1,234.50", text="1234.50") == []
    assert run("Iznos 1234.50", text="1.234,50") == []
    assert run("Iznos 1.234,50", text="9999") == ["1.234,50"]


def test_percent_and_currency_symbols_ignored_in_token():
    assert run("Rast 15.5% i 123.45€", text="15.5 123.45") == []
    assert run("Rast 15.5%", text="nothing") == ["15.5"]


def test_decimal_small_is_significant():
    assert run("Vrijednost 1,5") == ["1,5"]
    assert run("Vrijednost 0.7") == ["0.7"]


# ---- ignored ----
def test_small_integers_ignored():
    assert run("Ima 5 i 42 stavki") == []


def test_three_digit_integer_flagged():
    assert run("Ima 123 stavki") == ["123"]


def test_years_ignored_but_other_four_digit_flagged():
    assert run("U 2024 i 1900 i 2100") == []
    assert run("U 1899 i 2101 i 1234") == ["1899", "2101", "1234"]


def test_lines_with_equals_ignored():
    assert run("a = 98765\nb 55555") == ["55555"]


# ---- result shape/order ----
def test_order_preserved_and_deduped():
    assert run("111 222 111\n333 222") == ["111", "222", "333"]


def test_capped_at_20():
    say = " ".join(str(1000 + i * 7 + 100000) for i in range(30))
    out = run(say)
    assert len(out) == 20
    assert out == say.split()[:20]


def test_returns_list_type():
    assert isinstance(run("98765"), list)
    assert isinstance(run("nothing"), list)


# ---- errors ----
def test_profile_raising_returns_empty():
    def boom():
        raise RuntimeError("x")
    assert run("98765", h=ns(_profile=boom)) == []


def test_num_variants_raising_in_evidence_returns_empty():
    def boom(t):
        raise RuntimeError("x")
    assert run("98765", text="98765", h=ns(_num_variants=boom)) == []


def test_missing_harness_attr_raises():
    h = ns()
    del h._BIZ_NUM_TOOLS
    with pytest.raises(AttributeError):
        run("98765", h=h)


def test_variants_failing_only_for_token_skips_it():
    calls = {"n": 0}

    def flaky(t):
        calls["n"] += 1
        if t == "55555":
            raise RuntimeError("x")
        return _variants(t)
    # evidence pass has no digits (text/tools without numbers) -> then token check raises -> skipped
    out = run("55555 66666", tools=[{"tool": "sql", "a": "b"}], h=ns(_num_variants=flaky))
    assert out == ["66666"]


# ---- wrapper ----
def test_wrapper_defaults_and_forwarding(monkeypatch):
    seen = {}

    def fake(h, say, tools, text=None, sources=None, engine=""):
        seen.update(h=h, say=say, tools=tools, text=text, sources=sources, engine=engine)
        return ["z"]
    monkeypatch.setattr(g, "_unverified_number_guard_core", fake)
    assert g._unverified_number_guard("s", [1]) == ["z"]
    assert seen["h"] is g
    assert (seen["say"], seen["tools"]) == ("s", [1])
    assert seen["text"] is None and seen["sources"] is None and seen["engine"] == ""
    g._unverified_number_guard("s2", [], text="t", sources=["a"], engine="math")
    assert (seen["text"], seen["sources"], seen["engine"]) == ("t", ["a"], "math")


def test_wrapper_live_harness_math_engine_and_numberless(monkeypatch):
    monkeypatch.setattr(g, "_profile", lambda: "business")
    assert g._unverified_number_guard("no digits", [{"tool": "sql"}]) == []
    assert g._unverified_number_guard("98765", [{"tool": "sql"}], engine="math") == []
    assert g._unverified_number_guard("98765", [{"tool": "sql"}]) == ["98765"]
    assert g._unverified_number_guard("98765", [{"tool": "sql"}], text="98765") == []
