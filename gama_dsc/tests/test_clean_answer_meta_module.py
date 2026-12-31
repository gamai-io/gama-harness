"""Offline characterization tests for gama_clean_answer_meta.clean_answer_meta and harness wrapper g._clean_answer_meta."""
import json
import re
import types

import gama_clean_answer_meta as cam
import gama_harness as g

_META_RE = re.compile(
    r"(?i)^(zadatak je bio\b|zadatak je kompletan\b|zadatak je čisto\b|zadatak je cisto\b|"
    r"nema šta\b|nema sta\b|nema traženih\b|nema trazenih\b|nema izlaznih\b|"
    r"plan ispunjen do kraja\b|provjera stanja zadatka\b|persist_guard\b|self-review:\s*$)")


def _ns(meta_re=_META_RE):
    return types.SimpleNamespace(_META_REPLY_PARA_RE=meta_re, _re=re, json=json)


def C(s):
    return cam.clean_answer_meta(_ns(), s)


# ---- empty / non-string / errors
def test_empty_and_whitespace_return_original():
    assert C("") == ""
    assert C(None) is None
    assert C("  \n ") == "  \n "


def test_non_string_stringified():
    assert C(123) == "123"
    assert C(["a"]) == "['a']"


def test_exception_returns_say():
    class Bad:
        def __str__(self):
            raise RuntimeError("x")
    b = Bad()
    assert cam.clean_answer_meta(_ns(), b) is b


def test_missing_dep_raises_before_try():
    try:
        cam.clean_answer_meta(types.SimpleNamespace(), "x")
        raised = False
    except AttributeError:
        raised = True
    assert raised


def test_bad_regex_object_falls_back_to_say():
    ns = _ns(meta_re=object())
    assert cam.clean_answer_meta(ns, "a\n\nb") == "a\n\nb"


# ---- JSON leading payloads
def test_json_answer_extracted():
    assert C('{"status":"ok","answer":" Hello "}') == "Hello"


def test_json_priority_answer_over_say_summary():
    assert C(json.dumps({"summary": "S", "say": "Y", "answer": "A"})) == "A"
    assert C(json.dumps({"summary": "S", "say": "Y"})) == "Y"
    assert C(json.dumps({"summary": "S", "status": "x"})) == "S"


def test_json_without_known_keys_kept():
    s = '{"foo": 1}'
    assert C(s) == s


def test_json_known_key_but_no_string_candidate_kept():
    s = '{"status": "ok"}'
    assert C(s) == s


def test_invalid_json_ignored():
    s = "{not json"
    assert C(s) == s


def test_json_empty_dict_kept():
    assert C("{}") == "{}"


# ---- meta paragraph stripping
def test_meta_leading_para_stripped():
    assert C("Zadatak je bio X.\n\nReal answer.") == "Real answer."


def test_multiple_meta_paras_stripped():
    s = "Nema šta za uraditi.\n\nPlan ispunjen do kraja.\n\nPERSIST_GUARD ok\n\nFinal."
    assert C(s) == "Final."


def test_meta_only_kept_when_no_rest():
    assert C("Zadatak je bio X.\n\n") == "Zadatak je bio X."


def test_meta_single_para_kept():
    assert C("PERSIST_GUARD blah") == "PERSIST_GUARD blah"


def test_meta_in_middle_not_stripped():
    s = "Real.\n\nZadatak je bio X.\n\nMore."
    assert C(s) == s


def test_self_review_leading_para_stripped():
    assert C("Self-review: all ok\n\nBody.") == "Body."


def test_meta_regex_variants_ascii_and_diacritics():
    for first in ("Nema sta za raditi.", "Nema trazenih izmjena.", "Zadatak je cisto gotov.",
                  "Provjera stanja zadatka: ok", "Nema izlaznih fajlova."):
        assert C(first + "\n\nBody") == "Body"


def test_custom_regex_injected():
    ns = _ns(meta_re=re.compile(r"^foo"))
    assert cam.clean_answer_meta(ns, "foo bar\n\nBody") == "Body"
    assert cam.clean_answer_meta(ns, "Zadatak je bio\n\nBody") == "Zadatak je bio\n\nBody"


# ---- line removal
def test_verifier_lines_removed():
    s = "Answer\n⚠️ Brojevi u odgovoru nisu svi provjereni: 5\nMore"
    assert C(s) == "Answer\nMore"
    assert C("A\n⚠️ _Brojevi x_") == "A"
    assert C("A\n**Brojevi u odgovoru nisu svi provjereni**") == "A"


def test_dokaz_lines_removed():
    assert C("A\n⚠️ Dokaz: x\nB") == "A\nB"
    assert C("A\n**Dokaz (runtime):** ok\nB") == "A\nB"
    assert C("A\n**Nije potvrdjeno (dokaz): code task without any edit**\nB") == "A\nB"


def test_self_review_line_removed():
    assert C("A\n**Self-review:** fine\nB") == "A\nB"


def test_provjera_line_removed():
    assert C("A\n- Provjera: ok\n* provjera : x\nB") == "A\nB"


def test_uradjeno_header_removed():
    assert C("Urađeno (provjereno):\n\nBody") == "Body"
    assert C("Uradjeno (provjereno): \nBody") == "Body"


def test_gotovo_wrapper_removed():
    assert C("**Gotovo — provjereno u nastavku (x).**\nBody") == "Body"


def test_numbered_english_cot_removed():
    assert C("1. Check files\n2. Run tests\n3. Ostalo\nBody") == "3. Ostalo\nBody"


def test_tool_paren_and_lets_lines_removed():
    s = "(fs_read foo)\nLet me look\nOK, I'll do it\nI need to x\nReal"
    assert C(s) == "Real"


def test_no_code_changes_paren_trailing_removed():
    assert C("Body (Nema izmjena koda — ništa)") == "Body"
    assert C("Body (bez izmjena koda)") == "Body"


def test_runtime_footer_localized_removed():
    assert C("A\n**Nachweis (runtime): ok**\nB") == "A\nB"
    assert C("A\n**Prueba (runtime)**\nB") == "A\nB"


def test_duplicate_long_lines_dropped_short_kept():
    long = "x" * 30
    assert C(long + "\nmid\n" + long) == long + "\nmid"
    assert C("short\nshort") == "short\nshort"


# ---- preserving
def test_markdown_and_code_blocks_preserved():
    s = "# Title\n\n```python\nprint(1)\n\n  indented\n```\n\n- item\n- item2"
    assert C(s) == s


def test_surrounding_whitespace_stripped():
    assert C("  \n\nHello\n\nWorld  \n\n") == "Hello\n\nWorld"


def test_only_noise_returns_original_string():
    assert C("Let me look") == "Let me look"
    assert C("1. Check x") == "1. Check x"


def test_return_type_str():
    assert isinstance(C("abc"), str)


# ---- wrapper
def test_wrapper_forwards_harness_module(monkeypatch):
    seen = {}

    def fake(h, say):
        seen["h"], seen["say"] = h, say
        return "R"

    monkeypatch.setattr(g, "_clean_answer_meta_core", fake)
    assert g._clean_answer_meta("in") == "R"
    assert seen["h"] is g and seen["say"] == "in"


def test_wrapper_real_harness():
    assert g._clean_answer_meta("Zadatak je bio X.\n\nOK answer") == "OK answer"
    assert g._clean_answer_meta("") == ""
    assert g._clean_answer_meta(None) is None
