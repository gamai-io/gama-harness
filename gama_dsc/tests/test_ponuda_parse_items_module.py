"""Offline characterization tests for gama_ponuda_parse_items and its wrapper."""
import re
import sys
import types

import gama_harness as g
import gama_ponuda_parse_items as mod


def _ns(words=lambda value: value, regex=re):
    """The extracted module's complete live dependency surface."""
    return types.SimpleNamespace(_ponuda_words=words, _re=regex)


def test_empty_and_non_string_inputs_are_stringified_or_empty():
    h = _ns()
    assert mod.ponuda_parse_items(h, None) == []
    assert mod.ponuda_parse_items(h, "") == []
    assert mod.ponuda_parse_items(h, "   ") == []
    assert mod.ponuda_parse_items(h, []) == []
    assert mod.ponuda_parse_items(h, {}) == []
    assert mod.ponuda_parse_items(h, {"code": "AB123", "qty": 2}) == [
        {"code": "AB123", "qty": 1, "hint": "", "rabat": 0.0}
    ]
    assert mod.ponuda_parse_items(h, ["AB123:2", "XY999:3"]) == [
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 0.0},
        {"code": "XY999", "qty": 3, "hint": "", "rabat": 0.0},
    ]


def test_colon_format_has_exact_item_shape_and_clamped_rabat():
    h = _ns()
    assert mod.ponuda_parse_items(h, "ab123:2:15%|xy999:4:120%|zz111:3:-5%") == [
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 15.0},
        {"code": "XY999", "qty": 4, "hint": "", "rabat": 100.0},
    ]


def test_quantity_code_units_and_separators():
    h = _ns()
    assert mod.ponuda_parse_items(
        h, "2 x AB123; 3 kom XY999 | 4 pcs ZZ111 | AA222, 5 kom"
    ) == [
        {"code": "XY999", "qty": 3, "hint": "", "rabat": 0.0},
        {"code": "ZZ111", "qty": 4, "hint": "", "rabat": 0.0},
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 0.0},
        {"code": "AA222", "qty": 5, "hint": "", "rabat": 0.0},
    ]


def test_duplicate_and_malformed_entries_keep_first_valid_item():
    h = _ns()
    assert mod.ponuda_parse_items(
        h, "AB123:2|bad entry|AB123:9|XY999 x nope|XY999 x 3"
    ) == [
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 0.0},
        {"code": "XY999", "qty": 3, "hint": "", "rabat": 0.0},
    ]


def test_plain_codes_model_numbers_and_brand_hints():
    h = _ns()
    assert mod.ponuda_parse_items(h, "795 model 795 AB123 Š123 ultra max 500") == [
        {"code": "795", "qty": 795, "hint": "", "rabat": 0.0},
        {"code": "500", "qty": 123, "hint": "", "rabat": 0.0},
        {"code": "AB123", "qty": 1, "hint": "", "rabat": 0.0},
        {"code": "", "qty": 1, "hint": "ULTRA MAX 500", "rabat": 0.0},
    ]
    assert mod.ponuda_parse_items(h, "ultramax-500") == [
        {"code": "", "qty": 1, "hint": "ULTRAMAX 500", "rabat": 0.0}
    ]


def test_unicode_multiplication_sign_and_unicode_text():
    h = _ns()
    assert mod.ponuda_parse_items(h, "2 × AB123; čekić × 3") == [
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 0.0}
    ]


def test_price_like_third_field_is_rabat_not_a_price_key():
    h = _ns()
    result = mod.ponuda_parse_items(h, "AB123:2:19.99")
    assert result == [{"code": "AB123", "qty": 2, "hint": "", "rabat": 19.99}]
    assert set(result[0]) == {"code", "qty", "hint", "rabat"}


def test_ponuda_words_success_transforms_raw_before_parsing():
    seen = []

    def words(value):
        seen.append(value)
        return "AB123:2|XY999:1"

    assert mod.ponuda_parse_items(_ns(words), {"raw": "ignored"}) == [
        {"code": "AB123", "qty": 2, "hint": "", "rabat": 0.0},
        {"code": "XY999", "qty": 1, "hint": "", "rabat": 0.0},
    ]
    assert seen == ["{'raw': 'ignored'}"]


def test_ponuda_words_failure_shape_is_not_recovered():
    for words, exc in (
        (lambda value: None, TypeError),
        (lambda value: {"not": "text"}, TypeError),
    ):
        try:
            mod.ponuda_parse_items(_ns(words), "AB123:2")
        except exc:
            pass
        else:
            assert False, "expected _ponuda_words output failure"

    def boom(value):
        raise RuntimeError("words failed")

    try:
        mod.ponuda_parse_items(_ns(boom), "AB123:2")
    except RuntimeError as err:
        assert str(err) == "words failed"
    else:
        assert False, "expected _ponuda_words exception to propagate"


def test_wrapper_forwards_raw_and_uses_harness_module_namespace(monkeypatch):
    seen = []

    def fake(harness, raw):
        seen.append((harness, raw))
        return [{"code": "FORWARDED", "qty": 1, "hint": "", "rabat": 0.0}]

    monkeypatch.setattr(g, "_ponuda_parse_items_core", fake)
    result = g._ponuda_parse_items(["AB123:2"])
    assert result == [{"code": "FORWARDED", "qty": 1, "hint": "", "rabat": 0.0}]
    assert seen == [(sys.modules[g.__name__], ["AB123:2"])]
