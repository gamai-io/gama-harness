"""Offline characterization tests for gama_chat_only.chat_only and the harness wrapper."""
import os
import re
import sys
import types
import unicodedata

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import gama_chat_only  # noqa: E402
from gama_chat_only import chat_only  # noqa: E402


def _fold(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def make_h(**over):
    d = dict(
        _chat_sql_data_signal=lambda t: False,
        _diag_phrase=lambda t: False,
        _folda=lambda s: s,
        _re=re,
        _safety_refuse=lambda t: False,
        _sysinfo_query=lambda t: False,
    )
    d.update(over)
    return types.SimpleNamespace(**d)


def boom(*a, **k):
    raise RuntimeError("boom")


@pytest.mark.parametrize("v", [None, "", "   ", "\n\t "])
def test_empty_whitespace(v):
    assert chat_only(make_h(), v) is False


def test_non_str_numeric_input_is_arithmetic():
    assert chat_only(make_h(), 123) is False


def test_folda_error_falls_back_to_lower():
    assert chat_only(make_h(_folda=boom), "ZDRAVO") is True


def test_folda_applied_to_lowercased_input():
    seen = []
    h = make_h(_folda=lambda s: seen.append(s) or s)
    chat_only(h, "HVALA")
    assert seen == ["hvala"]


def test_folda_result_blank_returns_false():
    assert chat_only(make_h(_folda=lambda s: "  "), "zdravo") is False


def test_safety_refusal():
    assert chat_only(make_h(_safety_refuse=lambda t: True), "zdravo") is False


def test_safety_error_ignored():
    assert chat_only(make_h(_safety_refuse=boom), "zdravo") is True


def test_sysinfo_gate():
    assert chat_only(make_h(_sysinfo_query=lambda t: True), "zdravo") is False


def test_diag_gate():
    assert chat_only(make_h(_diag_phrase=lambda t: True), "zdravo") is False


def test_sysinfo_diag_errors_ignored():
    assert chat_only(make_h(_sysinfo_query=boom, _diag_phrase=boom), "zdravo") is True


def test_sql_signal_gate_and_error():
    assert chat_only(make_h(_chat_sql_data_signal=lambda t: True), "zdravo") is False
    assert chat_only(make_h(_chat_sql_data_signal=boom), "zdravo") is True


def test_gates_receive_folded_text():
    got = {}

    def rec(k):
        def f(t):
            got[k] = t
            return False
        return f

    h = make_h(_safety_refuse=rec("s"), _sysinfo_query=rec("i"),
               _diag_phrase=rec("d"), _chat_sql_data_signal=rec("q"))
    chat_only(h, "Zdravo")
    assert got == {"s": "zdravo", "i": "zdravo", "d": "zdravo", "q": "zdravo"}


@pytest.mark.parametrize("t", ["2+2", "12 * 3", "(1+2)/3", "5 x 6", "10% od 200",
                               "15 % of 20", "koliko je 2 plus 2"])
def test_arithmetic_excluded(t):
    assert chat_only(make_h(), t) is False


@pytest.mark.parametrize("t", ["gama who", "gama sql x", "git status", "systemctl restart x",
                               "curl http://a", "ssh host", "docker ps", "private-net up",
                               "  gama doctor"])
def test_cli_commands_excluded(t):
    assert chat_only(make_h(), t) is False


@pytest.mark.parametrize("t", ["napravi mi nesto", "posalji poruku", "pokreni to", "run it",
                               "please delete this", "ajde", "hajde da", "pogledaj ovo",
                               "write a poem", "zdravo analiziraj"])
def test_imperative_excluded(t):
    assert chat_only(make_h(), t) is False


@pytest.mark.parametrize("t", ["objasni mi sta je ovo", "razlika izmedju a i b",
                               "uporedi dva pristupa", "definisi pojam", "kako radi motor",
                               "definicija toga"])
def test_prose_explain_true(t):
    assert chat_only(make_h(), t) is True


def test_imperative_beats_prose():
    assert chat_only(make_h(), "objasni i napravi plan") is False


def test_live_state_excluded():
    assert chat_only(make_h(), "koji modeli su dostupni") is False
    assert chat_only(make_h(), "koliko gpu ima") is False


def test_prose_wins_over_live_state():
    assert chat_only(make_h(), "sta je gpu") is True


def test_memory_words_excluded():
    assert chat_only(make_h(), "ima li ista u brainu") is False
    assert chat_only(make_h(), "nesto u mozgu") is False


@pytest.mark.parametrize("t", ["ponuda za kupca", "stanje zaliha", "kakvo je vrijeme",
                               "pdv kalkulator", "hvala za fajl", "tvoj kod je dobar",
                               "ima li bug", "https://x.y"])
def test_action_keywords_excluded(t):
    assert chat_only(make_h(), t) is False


@pytest.mark.parametrize("t", ["zdravo", "hvala", "cao", "kako si", "ko si ti", "dobar dan",
                               "super je danas"])
def test_short_chat_true(t):
    assert chat_only(make_h(), t) is True


def test_long_greeting_matches_pattern():
    t = "zdravo, nadam se da si dobro i da ti je dan lijep danas"
    assert len(t.split()) > 6
    assert chat_only(make_h(), t) is True


def test_long_without_pattern_false():
    t = "lorem ipsum dolor sit amet consectetur adipiscing elit sed"
    assert chat_only(make_h(), t) is False


def test_long_opinion_pattern():
    t = "molim te dam ti jedan veoma dug tekst gdje pitam sta mislis o njemu"
    assert chat_only(make_h(), t) is True


@pytest.mark.parametrize("t", ["zdravo", "napravi x", "2+2", "", "gama who",
                               "ponuda za kupca", "objasni mi"])
def test_result_is_bool(t):
    assert isinstance(chat_only(make_h(), t), bool)


def test_missing_dep_raises_attribute_error():
    h = make_h()
    del h._safety_refuse
    with pytest.raises(AttributeError):
        chat_only(h, "zdravo")


def test_re_error_in_arith_gate_swallowed():
    class BadRe:
        def __getattr__(self, n):
            return getattr(re, n)

        def search(self, p, s, *a, **k):
            if p == r"\d":
                raise RuntimeError("x")
            return re.search(p, s, *a, **k)

    assert chat_only(make_h(_re=BadRe()), "zdravo") is True


def test_real_fold_function():
    h = make_h(_folda=_fold)
    assert chat_only(h, "ZDRAVO") is True
    assert chat_only(h, "Šta radiš") is True


def test_module_exports():
    assert callable(gama_chat_only.chat_only)


def test_wrapper_source_forwards_to_module(monkeypatch):
    src = open(os.path.join(ROOT, "gama_harness.py"), encoding="utf-8").read()
    assert "from gama_chat_only import chat_only as _chat_only_core" in src
    m = re.search(r"def _chat_only\(text\):\n    return _chat_only_core\(sys\.modules\[__name__\], text\)", src)
    assert m, "wrapper shape changed"
    calls = []
    ns = {"sys": sys, "__name__": "fake_mod_chat_only",
          "_chat_only_core": lambda h, t: calls.append((h, t)) or "RET"}
    fake = types.ModuleType("fake_mod_chat_only")
    monkeypatch.setitem(sys.modules, "fake_mod_chat_only", fake)
    exec(m.group(0), ns)
    assert ns["_chat_only"]("hi") == "RET"
    assert calls == [(fake, "hi")]
