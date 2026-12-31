"""Offline characterization tests for gama_global_fact_match.global_fact_match
and the harness wrapper g._global_fact_match."""
import re
import sys
import types

import pytest

import gama_global_fact_match as mod
import gama_harness as g


def _harness(facts=(), raises=False):
    ns = types.SimpleNamespace()
    ns._re = re
    if raises:
        def _get():
            raise RuntimeError("boom")
    else:
        def _get():
            return list(facts)
    ns._global_fact_get = _get
    return ns


@pytest.fixture
def ms(monkeypatch):
    """Fake gama_memory_service with controllable recall."""
    m = types.ModuleType("gama_memory_service")
    m.calls = []
    m.hits = []
    m.exc = None

    def recall(text, sid="", k=3, allow_pii=False):
        m.calls.append((text, sid, k, allow_pii))
        if m.exc:
            raise m.exc
        return m.hits

    m.recall = recall
    monkeypatch.setitem(sys.modules, "gama_memory_service", m)
    return m


@pytest.fixture
def nomem(monkeypatch):
    """Importing gama_memory_service raises ImportError -> fallback path."""
    monkeypatch.setitem(sys.modules, "gama_memory_service", None)


# ---------------- memory service path ----------------

def test_recall_fact_returned(ms):
    ms.hits = [{"type": "fact", "value": "KAMEN-91"}]
    assert mod.global_fact_match(_harness(), "sta je kod") == "KAMEN-91"
    assert ms.calls == [("sta je kod", "", 3, False)]


@pytest.mark.parametrize("t", ["fact", "preference", "entity"])
def test_recall_accepted_types(ms, t):
    ms.hits = [{"type": t, "value": 42}]
    assert mod.global_fact_match(_harness(), "x") == "42"


def test_recall_skips_other_types_and_empty_values(ms):
    ms.hits = [
        {"type": "episode", "value": "no"},
        {"type": "fact", "value": "   "},
        {"type": "fact", "value": None},
        {"type": "fact"},
        {"value": "notype"},
        {"type": "preference", "value": "yes"},
        {"type": "fact", "value": "later"},
    ]
    assert mod.global_fact_match(_harness(), "x") == "yes"


def test_recall_value_not_stripped(ms):
    ms.hits = [{"type": "fact", "value": "  padded "}]
    assert mod.global_fact_match(_harness(), "x") == "  padded "


def test_recall_no_match_returns_empty_without_fallback(ms):
    ms.hits = [{"type": "episode", "value": "z"}]
    h = _harness(["kamen-91 kod"])
    assert mod.global_fact_match(h, "kamen-91") == ""


def test_recall_empty_hits(ms):
    ms.hits = []
    assert mod.global_fact_match(_harness(["a b c"]), "kod") == ""


@pytest.mark.parametrize("text", [
    "koji je email", "daj mejl", "mail klijenta", "telefon", "tel broj",
    "adresa firme", "kontakt", "kupac", "klijent X", "ko je on",
    "kako se zove", "EMAIL", "Kontakt Osoba",
])
def test_pii_regex_allows_pii(ms, text):
    mod.global_fact_match(_harness(), text)
    assert ms.calls[0][3] is True


@pytest.mark.parametrize("text", [
    "kod projekta", "telegram", "telefonija".replace("telefon", "tele"),
    "tele", "", "hello world",
])
def test_pii_regex_denies_pii(ms, text):
    mod.global_fact_match(_harness(), text)
    assert ms.calls[0][3] is False


def test_pii_tel_word_boundary(ms):
    mod.global_fact_match(_harness(), "tel")
    assert ms.calls[-1][3] is True
    mod.global_fact_match(_harness(), "telx")
    assert ms.calls[-1][3] is False


@pytest.mark.parametrize("text,expected", [
    (None, ""), (123, "123"), (["a"], "['a']"), (b"x", "b'x'"), ("", ""),
])
def test_non_str_text_coerced(ms, text, expected):
    mod.global_fact_match(_harness(), text)
    assert ms.calls[0][0] == expected


def test_unicode_text_passed_through(ms):
    mod.global_fact_match(_harness(), "šđčćž ключ")
    assert ms.calls[0][0] == "šđčćž ključ".replace("ključ", "ключ")


def test_recall_exception_falls_back(ms):
    ms.exc = RuntimeError("down")
    h = _harness(["Projekat Orion kod KAMEN-91"])
    assert mod.global_fact_match(h, "kamen-91") == "Projekat Orion kod KAMEN-91"


def test_recall_hits_none_falls_back(ms):
    ms.hits = None  # iterating None -> TypeError -> fallback
    h = _harness(["alpha beta gamma"])
    assert mod.global_fact_match(h, "gamma") == "alpha beta gamma"


def test_recall_bad_hit_type_falls_back(ms):
    ms.hits = ["notadict"]  # .get raises AttributeError -> fallback
    h = _harness(["alpha beta gamma"])
    assert mod.global_fact_match(h, "gamma") == "alpha beta gamma"


# ---------------- fallback path ----------------

def test_import_error_uses_fallback(nomem):
    h = _harness(["Boja neba je plava"])
    assert mod.global_fact_match(h, "boja neba") == "Boja neba je plava"


def test_fallback_no_facts(nomem):
    assert mod.global_fact_match(_harness([]), "kamen") == ""


def test_fallback_empty_and_none_text(nomem):
    h = _harness(["abc def"])
    assert mod.global_fact_match(h, "") == ""
    assert mod.global_fact_match(h, None) == ""


def test_fallback_short_tokens_ignored(nomem):
    # tokens need >=3 chars
    assert mod.global_fact_match(_harness(["ab cd ef"]), "ab cd") == ""


def test_fallback_three_char_tokens_count(nomem):
    assert mod.global_fact_match(_harness(["moj kod je 5"]), "kod") == "moj kod je 5"


def test_fallback_stopwords_removed(nomem):
    h = _harness(["koji kako zasto hvala molim"])
    assert mod.global_fact_match(h, "koji kako zasto hvala molim") == ""


def test_fallback_stopword_only_short_not_matched(nomem):
    # 'ona', 'ono', 'taj' are stopwords (3 chars)
    assert mod.global_fact_match(_harness(["ona ono taj"]), "ona ono taj") == ""


def test_fallback_stopword_with_real_token(nomem):
    h = _harness(["koji zid", "zid je visok"])
    assert mod.global_fact_match(h, "koji zid") == "zid je visok"


def test_fallback_case_insensitive(nomem):
    assert mod.global_fact_match(_harness(["Zeleni KAMEN"]), "KAMEN") == "Zeleni KAMEN"


def test_fallback_digit_weight_beats_plain(nomem):
    facts = ["kod plava boja", "kod kamen-91"]
    # query: plava(1)+kod(1)=2 vs kamen-91(3)+kod(1)=4
    assert mod.global_fact_match(_harness(facts), "kod plava kamen-91") == "kod kamen-91"


def test_fallback_digit_token_single_hit_outweighs_two_plain(nomem):
    facts = ["alfa beta", "xyz9"]
    assert mod.global_fact_match(_harness(facts), "alfa beta xyz9") == "xyz9"


def test_fallback_tie_prefers_later_fact(nomem):
    facts = ["kamen jedan", "kamen dva"]
    assert mod.global_fact_match(_harness(facts), "kamen") == "kamen dva"


def test_fallback_higher_score_beats_later(nomem):
    facts = ["kamen plava", "kamen"]
    assert mod.global_fact_match(_harness(facts), "kamen plava") == "kamen plava"


def test_fallback_prefix5_match(nomem):
    # "projektu" not in fact, but its 5-char prefix "proje" is
    assert mod.global_fact_match(_harness(["projekat orion"]), "projektu") == "projekat orion"


def test_fallback_no_prefix_for_short_tokens(nomem):
    # "kodo" (4 chars) has no prefix rule and is not substring of "kod"
    assert mod.global_fact_match(_harness(["kod"]), "kodo") == ""


def test_fallback_no_hit_returns_empty(nomem):
    assert mod.global_fact_match(_harness(["nista slicno"]), "zzzzz") == ""


def test_fallback_hyphen_and_digits_tokenized(nomem):
    assert mod.global_fact_match(_harness(["PLAVA-7 i KAMEN-91"]), "plava-7") == "PLAVA-7 i KAMEN-91"


def test_fallback_unicode_latin_extended(nomem):
    assert mod.global_fact_match(_harness(["Čačak je grad"]), "čačak") == "Čačak je grad"


def test_fallback_non_latin_no_tokens(nomem):
    assert mod.global_fact_match(_harness(["ключ значение"]), "ключ") == ""


def test_fallback_punctuation_only(nomem):
    assert mod.global_fact_match(_harness(["abc"]), "!!! ??? ...") == ""


def test_fallback_non_str_text(nomem):
    assert mod.global_fact_match(_harness(["broj 123 ovdje"]), 123) == "broj 123 ovdje"


def test_fallback_facts_get_raises(nomem):
    assert mod.global_fact_match(_harness(raises=True), "kamen") == ""


def test_fallback_non_str_fact_raises_returns_empty(nomem):
    assert mod.global_fact_match(_harness([None]), "kamen") == ""


def test_fallback_returns_original_fact_string(nomem):
    f = "  Original CASE  kamen "
    assert mod.global_fact_match(_harness([f]), "kamen") is f


def test_fallback_after_ms_empty_value_not_used(ms):
    ms.hits = [{"type": "fact", "value": ""}]
    assert mod.global_fact_match(_harness(["kamen"]), "kamen") == ""


# ---------------- harness attribute handling ----------------

def test_missing_harness_attrs_raises():
    with pytest.raises(AttributeError):
        mod.global_fact_match(types.SimpleNamespace(), "x")


def test_result_always_str(ms, nomem):
    assert isinstance(mod.global_fact_match(_harness(["a b c"]), "zzz"), str)


# ---------------- wrapper ----------------

def _wrapper_available():
    w = getattr(g, "_global_fact_match", None)
    if w is None or getattr(w, "__module__", None) != g.__name__ or w.__name__ != "_global_fact_match" \
            or "_global_fact_match_core" not in getattr(getattr(w, "__code__", None), "co_names", ()):
        if g._external_profile():
            pytest.skip("external/public profile overrides _global_fact_match wrapper")
        pytest.fail("_global_fact_match wrapper unexpectedly overridden in non-external profile")
    return w


def test_wrapper_forwards_harness_module(monkeypatch):
    _wrapper_available()
    seen = []

    def fake(harness, text):
        seen.append((harness, text))
        return "R"

    monkeypatch.setattr(g, "_global_fact_match_core", fake)
    assert g._global_fact_match("hello") == "R"
    assert seen == [(sys.modules[g.__name__], "hello")]


def test_wrapper_core_is_module_function():
    assert g._global_fact_match_core is mod.global_fact_match


def test_wrapper_live_with_fake_memory(ms, monkeypatch):
    _wrapper_available()
    ms.hits = [{"type": "entity", "value": "VAL"}]
    assert g._global_fact_match("sta je") == "VAL"
    assert ms.calls[0][0] == "sta je"


def test_wrapper_live_fallback(nomem, monkeypatch):
    _wrapper_available()
    monkeypatch.setattr(g, "_global_fact_get", lambda: ["tajna KAMEN-91"])
    assert g._global_fact_match("kamen-91") == "tajna KAMEN-91"
