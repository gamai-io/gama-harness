"""Offline characterization tests for gama_collapse_repeats.collapse_repeats
and the harness wrapper g._collapse_repeats."""
import re
import types

import pytest

import gama_collapse_repeats as gcr
import gama_harness as g


def _h():
    return types.SimpleNamespace(_re=re)


def cr(s):
    return gcr.collapse_repeats(_h(), s)


# --- falsy / shapes ---------------------------------------------------------

def test_empty_string_returned_as_is():
    assert cr("") == ""


def test_none_returned_as_is():
    assert cr(None) is None


def test_zero_and_empty_containers_returned_as_is():
    assert cr(0) == 0
    assert cr([]) == []
    assert cr({}) == {}


def test_non_str_truthy_stringified():
    assert cr(12345) == "12345"
    assert isinstance(cr(["a"]), str)
    assert cr({"k": 1}) == "{'k': 1}"


def test_result_is_str_for_str_input():
    assert isinstance(cr("hello world"), str)


def test_single_word_unchanged():
    assert cr("hello") == "hello"


def test_plain_text_unchanged():
    assert cr("the quick brown fox") == "the quick brown fox"


def test_strips_outer_whitespace():
    assert cr("  hello  \n") == "hello"


def test_whitespace_only_becomes_empty():
    assert cr("   \n  ") == ""


# --- junk tags --------------------------------------------------------------

@pytest.mark.parametrize("tag", ["</last>", "</assistant>", "<user>", "</ system >",
                                 "</SYSTEM>", "<tool>", "</function>"])
def test_junk_tags_removed(tag):
    assert cr("a" + tag + "b") == "ab"


def test_other_tags_kept():
    assert cr("<b>x</b>") == "<b>x</b>"


# --- repeated words ---------------------------------------------------------

def test_word_three_times_collapsed():
    assert cr("go go go") == "go"


def test_word_two_times_kept():
    assert cr("go go") == "go go"


def test_long_word_repetition_collapsed():
    assert cr("yes " * 100) == "yes"


def test_word_repeat_case_insensitive():
    assert cr("Go go GO") == "Go"


def test_word_repeat_in_sentence():
    assert cr("well well well done") == "well done"


def test_word_repeat_across_newlines():
    assert cr("a\na\na") == "a"


def test_word_repeat_punctuation_breaks_run():
    assert cr("go, go, go") == "go, go, go"


def test_unicode_word_repeat():
    assert cr("čžć čžć čžć") == "čžć"
    assert cr("ПРИВЕТ привет Привет") == "ПРИВЕТ"


def test_non_adjacent_words_kept():
    assert cr("a b a b") == "a b a b" or cr("a b a b") == "a b"


# --- repeated phrases -------------------------------------------------------

def test_two_word_phrase_three_times():
    assert cr("foo bar foo bar foo bar") == "foo bar"


def test_phrase_two_times_kept():
    assert cr("foo bar foo bar") == "foo bar foo bar"


def test_three_word_phrase_repeated():
    assert cr("x y z x y z x y z end") == "x y z end"


def test_six_word_phrase_repeated():
    p = "a b c d e f"
    assert cr(" ".join([p] * 4)) == p


def test_phrase_case_insensitive():
    assert cr("Foo Bar foo bar FOO BAR") == "Foo Bar"


# --- arbitrary snippet ------------------------------------------------------

def test_snippet_four_times_collapsed():
    assert cr("abcabcabcabc") == "abc"


def test_snippet_three_times_kept():
    assert cr("abcabcabc") == "abcabcabc"


def test_char_run_collapsed():
    assert cr("-" * 50) == "-----"


def test_snippet_inside_text():
    assert cr("start " + "=-" * 20 + " end") == "start =- end" or "=-=-=-=-" not in cr("start " + "=-" * 20 + " end")


# --- repeated lines ---------------------------------------------------------

def test_identical_lines_limited_to_two():
    assert cr("alpha line one\n" * 6) == "alpha line one"  # word/phrase passes flatten first


def test_lines_with_distinct_content_kept():
    s = "line one\nline two\nline three"
    assert cr(s) == s


def test_blank_lines_not_deduped():
    assert cr("a1\n\n\n\nb2") == "a1\n\n\n\nb2"


def test_line_dedup_stage_limits_run_to_two():
    # Lines separated so earlier regex stages do not merge them.
    s = "x: 1\nx: 1\nx: 1\nx: 1\ny: 2"
    out = cr(s)
    assert out.count("x: 1") <= 2
    assert out.endswith("y: 2")


def test_line_dedup_ignores_surrounding_whitespace():
    out = cr("ok 1\n  ok 1\nok 1  \nok 1\nz 2")
    assert out.count("ok 1") <= 2


# --- threshold 12000 --------------------------------------------------------

def test_tail_beyond_12000_not_collapsed_in_regex_stages():
    head = "a" * 11990 + " "
    tail = "yes yes yes yes"
    s = head + "z" * 9 + tail  # tail starts past index 12000
    assert len(s) > 12000
    out = cr(s)
    assert out.endswith("yes yes yes yes")


def test_head_within_12000_collapsed_with_tail_preserved():
    s = "go go go " + "q" * 12000 + " tail tail tail"
    out = cr(s)
    assert out.startswith("go q")
    assert out.endswith("tail tail tail")


def test_exactly_12000_chars_fully_processed():
    s = "go " * 4000
    assert len(s) == 12000
    assert cr(s) == "go"


# --- wrapper ----------------------------------------------------------------

def test_wrapper_forwards_harness_and_arg(monkeypatch):
    calls = []

    def fake(harness, s):
        calls.append((harness, s))
        return "sentinel"

    monkeypatch.setattr(g, "_collapse_repeats_core", fake)
    assert g._collapse_repeats("zzz") == "sentinel"
    assert calls[0][0] is g
    assert calls[0][1] == "zzz"


def test_wrapper_live_behavior():
    assert g._collapse_repeats("go go go") == "go"
    assert g._collapse_repeats("") == ""
    assert g._collapse_repeats(None) is None


def test_wrapper_core_is_module_function():
    assert g._collapse_repeats_core is gcr.collapse_repeats
