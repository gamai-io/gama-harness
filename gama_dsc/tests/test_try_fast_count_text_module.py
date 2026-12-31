"""Offline characterization tests for gama_try_fast_count_text.try_fast_count_text and harness wrapper."""
import re
import types

import pytest

import gama_try_fast_count_text as mod
import gama_harness as g

DATA = "banana apple banana apple banana pear. "


def _ns(log=None):
    logs = []
    ns = types.SimpleNamespace(_re=re, log=(log if log is not None else logs.append))
    return ns, logs


def _run(text):
    ns, logs = _ns()
    return mod.try_fast_count_text(ns, text), logs


def test_basic_count_shape_and_log():
    r, logs = _run(DATA + "Koliko puta rijec banana?")
    assert r["ok"] is True and r["engine"] == "count" and r["fastpath"] == "count_in_text"
    assert r["steps"] == 1 and r["verified"] is True
    assert "**3**" in r["say"] and "banana" in r["say"]
    assert r["trajectory"] == [{"tool": "count", "args": {"word": "banana", "chars": len(DATA)}, "ok": True}]
    assert logs == ["COUNT_IN_TEXT_V1: 'banana' -> 3"]


@pytest.mark.parametrize("q", [
    "Koliko puta rijec banana?",
    "KOLIKO PUTA RIJEC BANANA?",
    "how many times word banana",
    "Count the occurrences of word banana",
    "prebroj rijec banana",
    "izbroj word banana",
])
def test_intent_variants_case(q):
    r, _ = _run(DATA + q)
    assert r is not None and "**3**" in r["say"]


def test_word_count_intent_captures_literal_word_token():
    r, _ = _run(DATA + 'word count of "apple"')
    assert r is not None
    assert "„count“" in r["say"]
    assert "**0**" in r["say"]


def test_quoted_fallback_without_keyword():
    r, _ = _run(DATA + 'koliko puta "pear" ?')
    assert r is not None and "**1**" in r["say"]


def test_zero_count():
    r, _ = _run(DATA + "Koliko puta rijec kiwi?")
    assert "**0**" in r["say"]


def test_unicode_boundaries():
    data = "čaša čašas čaša šačaša čaša. "
    r, _ = _run(data + "Koliko puta rijec čaša?")
    assert r is not None and "**3**" in r["say"]
    assert "„čaša“" in r["say"]


def test_case_insensitive_counting():
    r, _ = _run("Banana BANANA banana apple pear. Koliko puta rijec banana?")
    assert "**3**" in r["say"]


@pytest.mark.parametrize("text", [
    "", None, 0, [], "short text",
    "x" * 20001,
    "Hello this is a long text without any intent here.",
    "an account of the recorded things " * 2,
    DATA + "Koliko puta?",
    DATA + "Koliko puta rijec se",
    DATA + "Koliko puta rijec a",
])
def test_negative_none(text):
    r, logs = _run(text)
    assert r is None
    assert logs == []


@pytest.mark.parametrize("extra", ["implementiraj", "pytest", "test_x", "foo.py", "app.js", "funkcija", "modul", "repo"])
def test_code_task_guard(extra):
    r, _ = _run(DATA + extra + " Koliko puta rijec banana?")
    assert r is None


def test_short_data_returns_none():
    r, _ = _run("abc. Koliko puta rijec abc?")
    assert r is None


def test_non_string_coerced():
    class T:
        def __str__(self):
            return DATA + "Koliko puta rijec banana?"
    r, _ = _run(T())
    assert r is not None and "**3**" in r["say"]


def test_regex_special_chars_escaped():
    r, _ = _run("a+b a+b aab a+b xxxxxxxxxx. Koliko puta word a+b?")
    assert r is not None and "**3**" in r["say"]


def test_exception_returns_none():
    def boom(_m):
        raise RuntimeError("x")
    ns, _ = _ns(log=boom)
    assert mod.try_fast_count_text(ns, DATA + "Koliko puta rijec banana?") is None


def test_missing_attrs_raises_attribute_error():
    with pytest.raises(AttributeError):
        mod.try_fast_count_text(types.SimpleNamespace(), DATA + "Koliko puta rijec banana?")


def test_wrapper_forwarding(monkeypatch):
    if g._external_profile():
        pytest.skip("external profile override")
    seen = {}

    def fake(h, text):
        seen["a"] = (h, text)
        return {"ok": "sentinel"}
    monkeypatch.setattr(g, "try_fast_count_text_core", fake)
    assert g.try_fast_count_text("t") == {"ok": "sentinel"}
    assert seen["a"][0] is g and seen["a"][1] == "t"
