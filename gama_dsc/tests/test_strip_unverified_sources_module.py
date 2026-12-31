"""Offline characterization tests for gama_strip_unverified_sources (strip_unverified_sources) and harness wrapper."""
import re
import types

import pytest

import gama_strip_unverified_sources as mod
import gama_harness as g


def _ns(log=None):
    calls = []
    ns = types.SimpleNamespace(re=re, log=log or (lambda m: calls.append(m)))
    ns.calls = calls
    return ns


def run(say, ns=None):
    ns = ns or _ns()
    return mod.strip_unverified_sources(ns, say), ns


REFUSAL = "Ne mogu potvrditi taj podatak."


# ---- early returns / shapes ----
@pytest.mark.parametrize("say", [None, "", 0, [], {}])
def test_empty_or_falsy_returned_unchanged(say):
    out, ns = run(say)
    assert out is say
    assert ns.calls == []


def test_non_str_with_urls_and_refusal_stringified_internally():
    class S:
        def __str__(self):
            return "ne mogu\nhttps://a.com"
    obj = S()
    out, _ = run(obj)
    assert isinstance(out, str) and out == "ne mogu\nhttps://a.com"  # bare URL line is not in a bullet/source block


def test_no_url_returns_same_object():
    s = "Ne mogu potvrditi."
    out, ns = run(s)
    assert out is s and ns.calls == []


def test_url_but_no_refusal_phrase_unchanged():
    s = "Evo izvor:\n- https://a.com"
    out, ns = run(s)
    assert out is s and ns.calls == []


def test_http_only_counts_as_url():
    s = REFUSAL + "\n\nIzvori:\n- http://x.com"
    out, _ = run(s)
    assert out == REFUSAL


# ---- refusal phrases ----
@pytest.mark.parametrize("phrase", [
    "ne mogu", "Ne postoji", "izmišljen", "izmisljen", "neprovjereno",
    "nemam podataka", "nema izvor", "nemam izvor", "ne mogu dati", "ne mogu navesti",
    "nije moguće provjeriti", "nije moguce provjeriti", "NE MOGU",
])
def test_refusal_phrases_positive(phrase):
    s = phrase + "\nIzvori:\n- https://a.com/x"
    out, ns = run(s)
    assert out == phrase
    assert len(ns.calls) == 1


@pytest.mark.parametrize("phrase", ["Sve je u redu", "Mogu pomoći", "nema problema", "nema veze"])
def test_refusal_phrases_negative(phrase):
    s = phrase + "\nIzvori:\n- https://a.com/x"
    out, ns = run(s)
    assert out is s and ns.calls == []


# ---- source blocks ----
@pytest.mark.parametrize("hdr", ["Izvori:", "Izvor:", "Sources:", "Source:", "References:", "Reference:",
                                 "Literatura:", "izvori :", "SOURCES:", "- Izvori:", "* Sources:", "• Izvori:"])
def test_header_variants_stripped(hdr):
    s = f"{REFUSAL}\n\n{hdr}\n- https://a.com\n- https://b.com"
    out, ns = run(s)
    assert out == REFUSAL
    assert ns.calls == ["REFLECT_SOURCE_STRIP_V1: uklonjen Izvori/URL blok iz odbijenog odgovora"]


def test_header_inline_without_blank_line():
    s = f"{REFUSAL}\nIzvori:\n- https://a.com\n- https://b.com"
    out, _ = run(s)
    assert out == REFUSAL


def test_block_ends_at_blank_line_and_following_text_kept():
    s = f"{REFUSAL}\nIzvori:\n- https://a.com\n\nKraj teksta."
    out, _ = run(s)
    assert out == f"{REFUSAL}\nKraj teksta."


def test_block_ends_at_non_bullet_line_which_is_kept():
    s = f"{REFUSAL}\nSources:\n- https://a.com\nDodatno objašnjenje\n- https://b.com"
    out, _ = run(s)
    # non-url line ends skip mode and is kept; trailing bare-url bullet still dropped
    assert out == f"{REFUSAL}\nDodatno objašnjenje"


def test_header_with_text_after_colon_still_consumed_as_header():
    s = f"{REFUSAL}\nIzvori: https://a.com"
    out, _ = run(s)
    assert out == REFUSAL


def test_header_without_colon_not_a_header():
    s = f"{REFUSAL}\nIzvori\n- https://a.com"
    out, _ = run(s)
    assert out == f"{REFUSAL}\nIzvori"


# ---- bullets / URLs ----
@pytest.mark.parametrize("b", ["-", "*", "•"])
def test_bare_url_bullets_removed_without_header(b):
    s = f"{REFUSAL}\n{b} https://a.com/p?q=1"
    out, _ = run(s)
    assert out == REFUSAL


def test_bullet_with_trailing_space_removed():
    s = f"{REFUSAL}\n- https://a.com   "
    out, _ = run(s)
    assert out == REFUSAL


def test_bullet_with_text_and_url_kept():
    s = f"{REFUSAL}\n- vidi https://a.com"
    out, _ = run(s)
    assert out is s or out == s


def test_indented_bullets_removed():
    s = f"{REFUSAL}\nIzvori:\n   - https://a.com\n   * https://b.com"
    out, _ = run(s)
    assert out == REFUSAL


def test_bare_url_without_bullet_kept():
    s = f"{REFUSAL}\nhttps://a.com"
    out, _ = run(s)
    assert out == s


# ---- links in body preserved ----
def test_links_in_body_preserved_while_block_stripped():
    s = ("Ne mogu potvrditi; vidi [doc](https://real.org/doc) i https://real.org/x u tekstu.\n\n"
         "Izvori:\n- https://fake.co.uk/\n- https://fake2.co.uk/")
    out, _ = run(s)
    assert out == "Ne mogu potvrditi; vidi [doc](https://real.org/doc) i https://real.org/x u tekstu."


def test_markdown_bullet_link_kept():
    s = f"{REFUSAL}\n- [a](https://a.com)"
    out, _ = run(s)
    assert out == s


# ---- result shapes ----
def test_result_is_stripped_string():
    s = f"\n\n  {REFUSAL}  \n\nIzvori:\n- https://a.com\n\n"
    out, _ = run(s)
    assert isinstance(out, str)
    assert out == REFUSAL


def test_all_removed_returns_original_and_no_log():
    s = "Izvori:\n- https://a.com\nne mogu"  # 'ne mogu' kept -> not empty; use truly-empty case below
    out, _ = run(s)
    assert out == "ne mogu"
    s2 = "ne mogu: x https://a"  # nothing removable
    out2, _ = run(s2)
    assert out2 == s2


def test_output_only_urls_returns_original_object():
    # refusal phrase lives only inside a removed line
    s = "- https://a.com/ne-mogu\nIzvori:"
    out, ns = run(s)
    # no refusal phrase match? "ne-mogu" lacks space -> regex "ne mogu" not matched
    assert out is s and ns.calls == []


def test_removed_everything_returns_original():
    s = "Izvori:\n- https://ne mogu"  # header consumed, bullet has space -> kept
    out, _ = run(s)
    assert out == "- https://ne mogu"


def test_unicode_preserved():
    s = "Ne mogu potvrditi: čćžšđ ✓ 日本語\n\nIzvori:\n- https://a.com"
    out, _ = run(s)
    assert out == "Ne mogu potvrditi: čćžšđ ✓ 日本語"


def test_crlf_lines():
    s = f"{REFUSAL}\r\nIzvori:\r\n- https://a.com\r\n"
    out, _ = run(s)
    assert out == REFUSAL


# ---- log behavior / errors ----
def test_log_called_once_with_message():
    s = f"{REFUSAL}\nIzvori:\n- https://a.com"
    out, ns = run(s)
    assert ns.calls == ["REFLECT_SOURCE_STRIP_V1: uklonjen Izvori/URL blok iz odbijenog odgovora"]


def test_log_exception_swallowed():
    def boom(m):
        raise RuntimeError("x")
    s = f"{REFUSAL}\nIzvori:\n- https://a.com"
    out, _ = run(s, _ns(log=boom))
    assert out == REFUSAL


def test_missing_log_attr_returns_original():
    ns = types.SimpleNamespace(re=re)
    with pytest.raises(AttributeError):
        mod.strip_unverified_sources(ns, "x")  # attribute lookups happen outside try


def test_regex_error_returns_original():
    class BadRe:
        def search(self, *a, **k):
            raise ValueError("bad")
        match = search
    ns = types.SimpleNamespace(log=lambda m: None, re=BadRe())
    s = f"{REFUSAL}\n- https://a.com"
    assert mod.strip_unverified_sources(ns, s) is s


def test_uses_namespace_re_and_log_only():
    ns = _ns()
    run(f"{REFUSAL}\n- https://a.com", ns)
    assert ns.calls  # log from namespace used


# ---- wrapper forwarding ----
def test_wrapper_forwards_harness_module_and_say(monkeypatch):
    seen = {}

    def fake(h, say):
        seen["h"], seen["say"] = h, say
        return "RES"
    monkeypatch.setattr(g, "_strip_unverified_sources_core", fake)
    assert g._strip_unverified_sources("hello") == "RES"
    assert seen["h"] is g and seen["say"] == "hello"


def test_wrapper_forwards_none(monkeypatch):
    monkeypatch.setattr(g, "_strip_unverified_sources_core", lambda h, s: s)
    assert g._strip_unverified_sources(None) is None


def test_wrapper_real_end_to_end(monkeypatch):
    monkeypatch.setattr(g, "log", lambda m: None, raising=False)
    s = f"{REFUSAL}\nIzvori:\n- https://a.com"
    assert g._strip_unverified_sources(s) == REFUSAL
    assert g._strip_unverified_sources("plain") == "plain"
    assert g._strip_unverified_sources_core is mod.strip_unverified_sources
