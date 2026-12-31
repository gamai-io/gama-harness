"""Offline characterization tests for gama_conv_mem_recall_hits and its wrapper."""
import contextvars
import re
import types

import pytest

import gama_conv_mem_recall_hits as cmrh


class FakeTime:
    def __init__(self):
        self.localtime_calls = []
        self.strftime_calls = []

    def localtime(self, value):
        self.localtime_calls.append(value)
        return ("LOCAL", value)

    def strftime(self, fmt, value):
        self.strftime_calls.append((fmt, value))
        return "STAMP:%s" % value[1]


def make_h(rows=(), token="ctx-token", visible=None, time=None):
    current = contextvars.ContextVar("current_token", default=token)
    calls = []
    clock = time or FakeTime()

    def visible_fn(tok, exclude_sid=""):
        calls.append((tok, exclude_sid))
        if isinstance(visible, Exception):
            raise visible
        return list(rows if visible is None else visible)

    h = types.SimpleNamespace(
        _CUR_TOKEN_V=current,
        _conv_mem_visible=visible_fn,
        _re=re,
        time=clock,
    )
    h.visible_calls = calls
    h.clock = clock
    return h


def test_query_tokenization_and_result_shape_with_live_contextvar():
    h = make_h([
        {"sid": "s1", "ts": 10, "u": "Alpha café", "a": "nije ovo"},
        {"sid": "s2", "ts": 20, "u": "alpha", "a": "CAFÉ odgovor"},
    ])

    out = cmrh.conv_mem_recall_hits(h, "  ALPHA / café! x ", None, None)

    assert out == [
        {"sid": "s1", "ts": "STAMP:10.0", "role": "user", "score": 2,
         "snippet": "Alpha café", "source": "conversation_archive"},
        {"sid": "s2", "ts": "STAMP:20.0", "role": "user", "score": 1,
         "snippet": "alpha", "source": "conversation_archive"},
        {"sid": "s2", "ts": "STAMP:20.0", "role": "assistant", "score": 1,
         "snippet": "CAFÉ odgovor", "source": "conversation_archive"},
    ]
    assert h.visible_calls == [("ctx-token", "")]
    assert h.clock.localtime_calls == [10.0, 20.0, 20.0]


@pytest.mark.parametrize("value", [None, "", "ž", 17])
def test_tok_variants_are_stringified_and_explicit_tok_wins(value):
    h = make_h([{"sid": "x", "ts": 1, "u": "token text"}], token="context")
    explicit = value
    cmrh.conv_mem_recall_hits(h, "token", None, None, tok=explicit, cur_sid=value)
    expected = str(explicit if explicit is not None else "context")
    assert h.visible_calls == [(expected, "")]


@pytest.mark.parametrize("query", [None, "", "ž", 123])
def test_query_variants_do_not_escape_and_empty_query_matches_empty_token(query):
    h = make_h([{"sid": "s", "ts": 2, "u": "žlutý 123", "a": ""}])
    out = cmrh.conv_mem_recall_hits(h, query, None, 2, tok="t")
    if query in (None, ""):
        # The fallback token is the empty string, contained in every message.
        assert len(out) == 1
    elif query in ("ž", 123):
        assert len(out) == 1
    else:
        assert out == []


def test_sid_filter_limit_and_int_values():
    rows = [
        {"sid": "room-1", "ts": 1, "u": "common", "a": ""},
        {"sid": "room-12", "ts": 2, "u": "common", "a": ""},
        {"sid": 12, "ts": 3, "u": "common", "a": ""},
    ]
    h = make_h(rows)
    assert [x["sid"] for x in cmrh.conv_mem_recall_hits(h, "common", 12, 1)] == ["room-12"]
    assert len(cmrh.conv_mem_recall_hits(h, "common", "", 2)) == 2
    assert len(cmrh.conv_mem_recall_hits(h, "common", None, 0)) == 3  # 0 -> default 5


def test_visible_rows_are_filtered_and_errors_return_empty():
    h = make_h(visible=[{"sid": "other", "ts": 1, "u": "secret", "a": ""}])
    assert [x["sid"] for x in cmrh.conv_mem_recall_hits(h, "secret", None, 5)] == ["other"]
    assert h.visible_calls == [("ctx-token", "")]

    broken = make_h(visible=RuntimeError("offline visible failure"))
    assert cmrh.conv_mem_recall_hits(broken, "secret", None, 5) == []


def test_role_matching_score_and_sorting_are_characterized():
    h = make_h([
        {"sid": "z", "ts": 30, "u": "beta alpha", "a": "alpha"},
        {"sid": "a", "ts": 10, "u": "alpha", "a": ""},
    ])
    out = cmrh.conv_mem_recall_hits(h, "alpha beta", None, 5)
    assert [(x["sid"], x["role"], x["score"]) for x in out] == [
        ("z", "user", 2), ("a", "user", 1), ("z", "assistant", 1)
    ]


def test_time_formatting_and_bad_timestamp_fallback():
    h = make_h([
        {"sid": "ok", "ts": 123.5, "u": "needle", "a": ""},
        {"sid": "bad", "ts": "not-a-number", "u": "needle", "a": ""},
    ])
    out = cmrh.conv_mem_recall_hits(h, "needle", None, 5)
    assert [x["ts"] for x in out] == ["", "STAMP:123.5"]
    assert h.clock.strftime_calls == [("%Y-%m-%d %H:%M", ("LOCAL", 123.5))]


def test_timestamp_age_does_not_decay_match_score():
    h = make_h([
        {"sid": "old", "ts": 1, "u": "needle", "a": ""},
        {"sid": "new", "ts": 999999, "u": "needle", "a": ""},
    ])
    out = cmrh.conv_mem_recall_hits(h, "needle", None, 5)
    assert [(x["sid"], x["score"]) for x in out] == [("old", 1), ("new", 1)]


def test_long_snippet_regex_whitespace_ellipsis_and_cap():
    text = "left\n\t" + ("x" * 100) + " NEEDLE " + ("y" * 400)
    h = make_h([{"sid": "s", "ts": 1, "u": text, "a": ""}])
    out = cmrh.conv_mem_recall_hits(h, "needle", None, 5)
    snippet = out[0]["snippet"]
    assert snippet.startswith("...x")
    assert "\n" not in snippet and "\t" not in snippet
    assert snippet.endswith("...")
    assert len(snippet) <= 400


def test_limit_controls_four_hits_per_row_and_final_result():
    rows = [{"sid": "s", "ts": 1, "u": "hit", "a": "hit"}] * 4
    h = make_h(rows)
    assert len(cmrh.conv_mem_recall_hits(h, "hit", None, 1)) == 1
    assert len(cmrh.conv_mem_recall_hits(h, "hit", None, 2)) == 2


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    import gama_harness as gh

    seen = []

    def fake_core(harness, query, sid_filter, limit, tok=None, cur_sid=""):
        seen.append((harness, query, sid_filter, limit, tok, cur_sid))
        return {"ok": True}

    monkeypatch.setattr(gh, "_conv_mem_recall_hits_core", fake_core)
    assert gh._conv_mem_recall_hits("q", None, "") == {"ok": True}
    assert seen[-1][0] is gh
    assert seen[-1][1:] == ("q", None, "", None, "")

    assert gh._conv_mem_recall_hits(
        query="ž", sid_filter=7, limit=3, tok=9, cur_sid=11
    ) == {"ok": True}
    assert seen[-1][1:] == ("ž", 7, 3, 9, 11)
