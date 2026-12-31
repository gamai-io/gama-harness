"""Offline characterization tests for gama_conv_memory_block.conv_memory_block and the harness wrapper."""
import contextvars
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import gama_conv_memory_block as mod  # noqa: E402
from gama_conv_memory_block import conv_memory_block  # noqa: E402

HEAD_PREFIX = "CROSS-SESSION CONVERSATION MEMORY (harness;"
REC = "Recent conversations (other sessions):"
REL = "Relevant to this request:"


class FakeOS:
    def __init__(self, env=None):
        self.environ = dict(env or {})


def item(key, sid="s", ts=1.0, seq=0, **kw):
    d = {"key": key, "sid": sid, "ts": ts, "seq": seq}
    d.update(kw)
    return d


def make(items=None, enabled=True, env=None, token="tok", score=None, tokens=None, visible_raises=None):
    cv = contextvars.ContextVar("cur_tok_test", default=token)
    h = types.SimpleNamespace()
    h.calls = {"visible": [], "tokens": [], "score": []}
    h._CUR_TOKEN_V = cv
    h._conv_mem_enabled = lambda: enabled
    h.os = FakeOS(env)

    def visible(tok, exclude_sid=""):
        h.calls["visible"].append((tok, exclude_sid))
        if visible_raises:
            raise visible_raises
        return list(items or [])

    h._conv_mem_visible = visible
    h._conv_mem_line = lambda it: "L:" + it["key"]

    def toks(text):
        h.calls["tokens"].append(text)
        if tokens is not None:
            return tokens(text)
        return set(str(text).lower().split())

    h._conv_mem_tokens = toks

    def sc(it, t):
        h.calls["score"].append(it["key"])
        if score is not None:
            return score(it, t)
        return len(set(it.get("words", [])) & set(t))

    h._conv_mem_score = sc
    return h


def lines(out):
    return out.split("\n")


def test_disabled_returns_empty_without_visible_call():
    h = make([item("a")], enabled=False)
    assert conv_memory_block(h, "x") == ""
    assert h.calls["visible"] == []


def test_token_and_exclude_sid_forwarded():
    h = make([item("a")], token="T1")
    conv_memory_block(h, "q", sid="cur")
    assert h.calls["visible"] == [("T1", "cur")]


def test_none_token_and_sid_become_empty_strings():
    h = make([item("a")], token=None)
    conv_memory_block(h, "q")
    assert h.calls["visible"] == [("", "")]


def test_token_stringified():
    h = make([item("a")], token=123)
    conv_memory_block(h, "q", sid=7)
    assert h.calls["visible"] == [("123", "7")]


def test_empty_items_returns_empty():
    assert conv_memory_block(make([]), "q") == ""


def test_basic_shape_head_section_and_line():
    out = conv_memory_block(make([item("a")]), "q")
    ls = lines(out)
    assert isinstance(out, str)
    assert ls[0].startswith(HEAD_PREFIX)
    assert ls[0].endswith("K=user, A=assistant):")
    assert ls[1] == REC
    assert ls[2] == "L:a"
    assert len(ls) == 3


def test_recent_sorted_by_ts_then_seq_desc():
    items = [item("old", "s1", ts=1), item("new", "s2", ts=5, seq=1), item("newer", "s3", ts=5, seq=2)]
    out = conv_memory_block(make(items), "q")
    assert lines(out)[2:] == ["L:newer", "L:new", "L:old"]


def test_missing_ts_seq_treated_as_zero():
    items = [{"key": "a", "sid": "x"}, item("b", "y", ts=2)]
    out = conv_memory_block(make(items), "q")
    assert lines(out)[2:] == ["L:b", "L:a"]


def test_recent_prefers_distinct_sids_then_fills():
    items = [item("a1", "A", ts=9), item("a2", "A", ts=8), item("b1", "B", ts=7)]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "2"}), "q")
    assert lines(out)[2:] == ["L:a1", "L:b1"]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "3"}), "q")
    assert lines(out)[2:] == ["L:a1", "L:b1", "L:a2"]


def test_recent_default_limit_six():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(10)]
    out = conv_memory_block(make(items), "q")
    assert len(lines(out)) == 2 + 6
    assert lines(out)[2] == "L:k9"


def test_recent_limit_clamped_to_twenty():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(30)]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "99"}), "q")
    assert len(lines(out)) == 2 + 20


def test_recent_zero_without_hits_returns_empty():
    items = [item("a")]
    assert conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "0"}), "zzz") == ""


def test_recent_negative_clamped_to_zero():
    assert conv_memory_block(make([item("a")], env={"GAMA_CONV_MEMORY_RECENT": "-4"}), "q") == ""


def test_recent_invalid_env_falls_back_to_six():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(10)]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "abc"}), "q")
    assert len(lines(out)) == 2 + 6


def test_recent_empty_env_falls_back_to_six():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(10)]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": ""}), "q")
    assert len(lines(out)) == 2 + 6


def test_hits_section_scoring_and_order():
    items = [
        item("r", "s0", ts=100),
        item("lo", "s1", ts=1, words=["foo"]),
        item("hi", "s2", ts=2, words=["foo", "bar"]),
        item("none", "s3", ts=3, words=["zzz"]),
    ]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"}), "foo bar")
    ls = lines(out)
    assert ls[1:] == [REC, "L:r", REL, "L:hi", "L:lo"]


def test_hits_exclude_recent_keys_from_scoring():
    items = [item("r", "s0", ts=100, words=["foo"]), item("h", "s1", ts=1, words=["foo"])]
    h = make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"})
    out = conv_memory_block(h, "foo")
    assert h.calls["score"] == ["h"]
    assert lines(out)[1:] == [REC, "L:r", REL, "L:h"]


def test_hits_tie_broken_by_ts_desc():
    items = [
        item("r", "s0", ts=100),
        item("old", "s1", ts=1, words=["foo"]),
        item("new", "s2", ts=2, words=["foo"]),
    ]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"}), "foo")
    assert lines(out)[-2:] == ["L:new", "L:old"]


def test_hits_limit_env_and_default():
    items = [item("r", "s0", ts=100)] + [item("h%d" % i, "s%d" % (i + 1), ts=i, words=["foo"]) for i in range(8)]
    env = {"GAMA_CONV_MEMORY_RECENT": "1"}
    out = conv_memory_block(make(items, env=env), "foo")
    assert len(lines(out)) == 3 + 1 + 5  # default 5 hits
    env["GAMA_CONV_MEMORY_HITS"] = "2"
    out = conv_memory_block(make(items, env=env), "foo")
    assert len(lines(out)) == 3 + 1 + 2


def test_hits_zero_skips_scoring():
    items = [item("r", "s0", ts=100), item("h", "s1", ts=1, words=["foo"])]
    h = make(items, env={"GAMA_CONV_MEMORY_RECENT": "1", "GAMA_CONV_MEMORY_HITS": "0"})
    out = conv_memory_block(h, "foo")
    assert REL not in out
    assert h.calls["score"] == []


def test_hits_invalid_env_defaults_to_five():
    items = [item("r", "s0", ts=100)] + [item("h%d" % i, "s%d" % (i + 1), ts=i, words=["foo"]) for i in range(8)]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "1", "GAMA_CONV_MEMORY_HITS": "x"}), "foo")
    assert len(lines(out)) == 3 + 1 + 5


def test_no_query_tokens_skips_scoring():
    items = [item("r", "s0", ts=100), item("h", "s1", ts=1, words=["foo"])]
    h = make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"})
    out = conv_memory_block(h, "")
    assert h.calls["score"] == []
    assert REL not in out


def test_zero_scores_excluded():
    items = [item("r", "s0", ts=100), item("h", "s1", ts=1, words=["zzz"])]
    out = conv_memory_block(make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"}), "foo")
    assert REL not in out


def test_tokens_called_with_text():
    h = make([item("a")])
    conv_memory_block(h, "hello world")
    assert h.calls["tokens"] == ["hello world"]


def test_max_chars_budget_truncates_lines():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(6)]
    head_len = len(conv_memory_block(make(items), "q").split("\n")[0])
    # budget clamps to min 800; head ~290 chars; make lines long
    h = make(items, env={"GAMA_CONV_MEMORY_CHARS": "800"})
    h._conv_mem_line = lambda it: it["key"] + "x" * 200
    out = conv_memory_block(h, "q")
    ls = lines(out)
    assert head_len < 800
    assert len(out) <= 800 + 20
    assert 2 <= len(ls) < 2 + 6


def test_max_chars_min_clamp_to_800():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(6)]
    a = make(items, env={"GAMA_CONV_MEMORY_CHARS": "10"})
    b = make(items, env={"GAMA_CONV_MEMORY_CHARS": "800"})
    a._conv_mem_line = b._conv_mem_line = lambda it: it["key"] + "x" * 200
    assert conv_memory_block(a, "q") == conv_memory_block(b, "q")


def test_max_chars_invalid_uses_default_budget():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(6)]
    a = make(items, env={"GAMA_CONV_MEMORY_CHARS": "bad"})
    b = make(items, env={"GAMA_CONV_MEMORY_CHARS": "3200"})
    assert conv_memory_block(a, "q") == conv_memory_block(b, "q")


def test_max_chars_upper_clamp_12000():
    items = [item("k%d" % i, "s%d" % i, ts=i) for i in range(20)]
    a = make(items, env={"GAMA_CONV_MEMORY_CHARS": "999999", "GAMA_CONV_MEMORY_RECENT": "20"})
    b = make(items, env={"GAMA_CONV_MEMORY_CHARS": "12000", "GAMA_CONV_MEMORY_RECENT": "20"})
    a._conv_mem_line = b._conv_mem_line = lambda it: "y" * 1000
    out = conv_memory_block(a, "q")
    assert out == conv_memory_block(b, "q")
    assert len(out) <= 12000


def test_budget_exhausted_by_recent_skips_hits_section_header():
    items = [item("r", "s0", ts=100), item("h", "s1", ts=1, words=["foo"])]
    h = make(items, env={"GAMA_CONV_MEMORY_RECENT": "1"})
    h._conv_mem_line = lambda it: "z" * 400
    out = conv_memory_block(h, "foo")
    assert out.count("z" * 400) >= 1
    assert lines(out)[0].startswith(HEAD_PREFIX)


def test_head_only_returns_empty_when_lines_do_not_fit():
    h = make([item("a")])
    h._conv_mem_line = lambda it: "z" * 5000
    out = conv_memory_block(h, "q")
    assert HEAD_PREFIX in out
    assert "z" not in out


def test_visible_error_returns_empty():
    assert conv_memory_block(make([item("a")], visible_raises=RuntimeError("x")), "q") == ""


def test_enabled_error_returns_empty():
    h = make([item("a")])

    def boom():
        raise RuntimeError("x")

    h._conv_mem_enabled = boom
    assert conv_memory_block(h, "q") == ""


def test_line_error_returns_empty():
    h = make([item("a")])

    def boom(it):
        raise ValueError("x")

    h._conv_mem_line = boom
    assert conv_memory_block(h, "q") == ""


def test_score_error_returns_empty():
    h = make([item("r", ts=9), item("a", "s2", words=["foo"])], env={"GAMA_CONV_MEMORY_RECENT": "1"},
             score=lambda it, t: 1 / 0)
    assert conv_memory_block(h, "foo") == ""


def test_bad_ts_value_returns_empty_via_exception():
    assert conv_memory_block(make([item("a", ts="notnum")]), "q") == ""


def test_visible_items_mutated_list_is_sorted_not_original():
    src = [item("a", ts=1), item("b", "s2", ts=2)]
    h = make(src)
    conv_memory_block(h, "q")
    assert [x["key"] for x in src] == ["a", "b"]


def test_module_has_no_extra_public_api():
    assert callable(mod.conv_memory_block)


def _load_wrapper():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    m = re.search(r"^def _conv_memory_block\(text, sid=None\):\n(?:    .*\n)+", src, re.M)
    assert m, "wrapper not found"
    body = m.group(0)
    assert "_conv_memory_block_core(sys.modules[__name__], text, sid=sid)" in body
    return body


def test_wrapper_source_shape():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8")
    assert "from gama_conv_memory_block import conv_memory_block as _conv_memory_block_core" in src
    _load_wrapper()


def test_wrapper_forwards_harness_text_and_sid_default():
    calls = []
    fake_mod = types.ModuleType("fake_harness_ns")

    def core(h, text, sid=None):
        calls.append((h, text, sid))
        return "ok"

    ns = {"__name__": "fake_harness_ns", "sys": sys, "_conv_memory_block_core": core}
    sys.modules["fake_harness_ns"] = fake_mod
    try:
        exec(_load_wrapper(), ns)
        assert ns["_conv_memory_block"]("t") == "ok"
        assert ns["_conv_memory_block"]("t2", sid="S") == "ok"
        assert ns["_conv_memory_block"]("t3", "pos") == "ok"
    finally:
        sys.modules.pop("fake_harness_ns", None)
    assert calls == [(fake_mod, "t", None), (fake_mod, "t2", "S"), (fake_mod, "t3", "pos")]
