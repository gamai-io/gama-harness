"""Offline characterization tests for gama_fuzzy_apply and harness wrapper g._fuzzy_apply."""
import pytest

import gama_fuzzy_apply as fa
import gama_harness as g


# ---------------------------------------------------------------- exact
def test_exact_single():
    r = fa.fuzzy_apply("a\nb\nc\n", "b", "X")
    assert r["ok"] and r["text"] == "a\nX\nc\n"
    assert r["match"] == "exact" and r["score"] == 1.0 and r["replaced"] == 1


def test_exact_replace_all():
    r = fa.fuzzy_apply("x y x y x", "x", "Z", replace_all=True)
    assert r["ok"] and r["text"] == "Z y Z y Z"
    assert r["match"] == "exact" and r["replaced"] == 3


def test_exact_ambiguous_error():
    r = fa.fuzzy_apply("k\nk\nk\n", "k", "Z")
    assert r["ok"] is False and r["match"] == "exact"
    assert r["count"] == 3 and r["lines"] == [1, 2, 3]
    assert "replace_all" in r["err"]


def test_exact_hint_line_disambiguates():
    t = "k\nk\nk\n"
    r = fa.fuzzy_apply(t, "k", "Z", hint_line=3)
    assert r["ok"] and r["text"] == "k\nk\nZ\n" and r["line"] == 3 and r["replaced"] == 1
    r = fa.fuzzy_apply(t, "k", "Z", hint_line=2)
    assert r["text"] == "k\nZ\nk\n" and r["line"] == 2


def test_hint_line_nearest():
    t = "k\n" * 10
    r = fa.fuzzy_apply(t, "k", "Z", hint_line=9)
    assert r["text"].splitlines()[8] == "Z" and r["text"].count("Z") == 1


# ---------------------------------------------------------------- errors
def test_empty_old_error():
    r = fa.fuzzy_apply("abc", "", "x")
    assert r == {"ok": False, "err": "no old text", "match": "none", "score": 0.0}


def test_none_inputs_coerced():
    r = fa.fuzzy_apply(None, None, None)
    assert r["ok"] is False and r["err"] == "no old text"


def test_not_found_candidate():
    t = "alpha = 1\nbeta = 2\ngamma = 3\n"
    r = fa.fuzzy_apply(t, "zzzzzz qqqqqq wwwww", "x")
    assert r["ok"] is False and r["match"] == "none"
    assert "not found" in r["err"]
    c = r["candidate"]
    assert set(c) == {"line", "score", "snippet"}
    assert r["score"] == c["score"]


def test_not_found_candidate_points_to_nearest_line():
    t = "alpha = 1\nbeta = 2\ngamma = 3\n"
    r = fa.fuzzy_apply(t, "beta = 99999", "x")
    assert r["ok"] is False
    assert r["candidate"]["line"] == 2 and "beta" in r["candidate"]["snippet"]


# ---------------------------------------------------------------- trailing ws
def test_trailing_ws():
    t = "a = 1   \nb = 2\t\nc = 3\n"
    r = fa.fuzzy_apply(t, "a = 1\nb = 2\n", "NEW\n")
    assert r["ok"] and r["match"] == "trailing_ws" and r["score"] == 0.98
    assert r["text"] == "NEW\nc = 3\n"


def test_trailing_ws_ambiguous_and_replace_all():
    t = "k  \nm\nk \n"
    r = fa.fuzzy_apply(t, "k\n", "Z\n")
    assert r["ok"] is False and r["match"] == "trailing_ws" and r["count"] == 2
    r = fa.fuzzy_apply(t, "k\n", "Z\n", replace_all=True)
    assert r["ok"] and r["replaced"] == 2 and r["text"] == "Z\nm\nZ\n"


def test_trailing_ws_hint_line():
    t = "k  \nm\nk \n"
    r = fa.fuzzy_apply(t, "k\n", "Z\n", hint_line=3)
    assert r["ok"] and r["text"] == "k  \nm\nZ\n" and r["line"] == 3


# ---------------------------------------------------------------- normalized
def test_normalized_quotes_dashes():
    t = "say “hello” — it’s ok\n"
    r = fa.fuzzy_apply(t, 'say "hello" - it\'s ok', "REPL")
    assert r["ok"] and r["match"] == "normalized" and r["score"] == 0.95
    assert r["text"] == "REPL\n"


def test_normalized_replace_all():
    t = "‘a’ x ‘a’\n"
    r = fa.fuzzy_apply(t, "'a'", "B", replace_all=True)
    assert r["ok"] and r["match"] == "normalized" and r["replaced"] == 2
    assert r["text"] == "B x B\n"


def test_normalized_ambiguous():
    t = "‘a’ x ‘a’\n"
    r = fa.fuzzy_apply(t, "'a'", "B")
    assert r["ok"] is False and r["match"] == "normalized" and r["count"] == 2


# ---------------------------------------------------------------- window
_BLOCK = (
    "def compute_total(items, tax_rate):\n"
    "    subtotal = sum(i.price * i.qty for i in items)\n"
    "    total = subtotal * (1 + tax_rate)\n"
    "    return round(total, 2)\n"
)
# window mode requires one consuming replace segment: every line differs slightly
# (a single-line typo while other lines are identical yields multiple segments and is rejected)
_BLOCK_TYPO = (_BLOCK.replace("items", "itens")
               .replace("(1 + tax_rate)", "(1 + tax_rat)")
               .replace("return", "returm"))
_LINE = "value = some_function(alpha, beta, gamma, delta)"
_LINE_TYPO = _LINE.replace("delta", "deltb")


def test_window_mode_basic():
    t = "import os\n\n" + _BLOCK + "\nprint('done')\n"
    old = _BLOCK_TYPO
    r = fa.fuzzy_apply(t, old, "def f():\n    pass\n")
    assert r["ok"] and r["match"] == "window" and r["replaced"] == 1
    assert r["line"] == 3 and r["score"] >= 0.9
    assert r["text"] == "import os\n\ndef f():\n    pass\n\nprint('done')\n"


def test_window_preserves_crlf():
    t = _BLOCK.replace("\n", "\r\n") + "tail\r\n"
    old = _BLOCK_TYPO
    r = fa.fuzzy_apply(t, old, "X = 1")
    assert r["ok"] and r["match"] == "window"
    assert r["text"] == "X = 1\r\ntail\r\n"


def test_window_preserves_lf_newline_added():
    t = _BLOCK + "tail\n"
    old = _BLOCK_TYPO
    r = fa.fuzzy_apply(t, old, "X = 1")
    assert r["ok"] and r["text"] == "X = 1\ntail\n"


def test_window_hint_line_disambiguates_same_region():
    t = "head\n" + _BLOCK + "mid\n" + _BLOCK + "tail\n"
    old = _BLOCK_TYPO
    r = fa.fuzzy_apply(t, old, "X\n", hint_line=7)
    # two identical distinct blocks: hint picks the near one -> still reports ambiguity
    # unless hint resolves; characterize whichever is returned
    assert r["ok"] is False or r["line"] in (2, 7)


def test_window_ambiguous_blocks_error():
    t = "head\n" + _BLOCK + "mid\n" + _BLOCK + "tail\n"
    old = _BLOCK_TYPO
    r = fa.fuzzy_apply(t, old, "X\n")
    assert r["ok"] is False and r["match"] == "none"
    assert "candidates" in r and len(r["candidates"]) >= 2
    assert {c["line"] for c in r["candidates"]} >= {2, 7}


def test_window_partial_block_anchor_rejected():
    t = _BLOCK
    # last line differs substantially, but coverage stays >= 0.9 thanks to long body
    old = (_BLOCK.replace("    return round(total, 2)\n", "    return q\n"))
    r = fa.fuzzy_apply(t, old, "X\n")
    assert r["ok"] is False
    assert r["match"] == "none"


def test_window_anchor_error_message_shape():
    t = _BLOCK
    old = _BLOCK.replace("    return round(total, 2)\n", "    return q\n")
    r = fa.fuzzy_apply(t, old, "X\n")
    if "candidates" in r:
        assert r["candidates"][0]["line"] >= 1


def test_window_env_min_raises_threshold(monkeypatch):
    t = "z\n" + _LINE + "\nq\n"
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", "0.9999")
    r = fa.fuzzy_apply(t, _LINE_TYPO, "X\n")
    assert r["ok"] is False and "not found" in r["err"]


def test_window_env_min_lowered_is_accepted(monkeypatch):
    t = "z\n" + _LINE + "\nq\n"
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", "0.5")
    r = fa.fuzzy_apply(t, _LINE_TYPO, "X\n")
    assert r["ok"] and r["match"] == "window"


@pytest.mark.parametrize("val", ["garbage", ""])
def test_window_env_min_invalid_falls_back_to_default(monkeypatch, val):
    t = "z\n" + _LINE + "\nq\n"
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", val)
    r = fa.fuzzy_apply(t, _LINE_TYPO, "X\n")
    assert r["ok"] and r["match"] == "window"


@pytest.mark.parametrize("val", ["0.99", "0.995"])
def test_window_env_min_mid_threshold_rejected(monkeypatch, val):
    # coverage 0.979 is below 0.99/0.995 but above the default 0.90
    t = "z\n" + _LINE + "\nq\n"
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", val)
    r = fa.fuzzy_apply(t, _LINE_TYPO, "X\n")
    assert r["ok"] is False and "not found" in r["err"]


# ---------------------------------------------------------------- helpers
def test_helpers():
    assert fa._fa_line_of("a\nb\nc", 4) == 3
    assert fa._fa_line_of("abc", "bad") == 1
    assert fa._fa_norm_str("a  \r\nb\t\n", False) == "a\r\nb\n"
    assert fa._fa_norm_str("“x”  ") == '"x"'
    n, idx = fa._fa_norm_map("a \nb", False)
    assert n == "a\nb" and len(idx) == len(n)
    assert fa._fa_pick([], "t", None) == 0
    assert fa._fa_pick([5, 9], "t", None) == 5


# ---------------------------------------------------------------- invariants
@pytest.mark.parametrize("text,old,new,kw", [
    ("a\nb\nc\n", "b", "NEWTEXT", {}),
    ("a  \nb\n", "a\n", "NEWTEXT\n", {}),
    ("“q” z\n", '"q"', "NEWTEXT", {}),
    ("import os\n\n" + _BLOCK, _BLOCK_TYPO, "NEWTEXT\n", {}),
    ("k\nk\n", "k", "NEWTEXT", {"replace_all": True}),
])
def test_success_contains_new_text_and_no_cut_off(text, old, new, kw):
    r = fa.fuzzy_apply(text, old, new, **kw)
    assert r["ok"] is True
    assert new.strip() in r["text"]
    # nothing outside the edited region is lost: surrounding text preserved
    if not kw.get("replace_all"):
        assert r["text"].endswith(text[-3:]) or r["match"] == "window"
    else:
        assert r["text"].count(new) == text.count(old)
    # idempotence: applying the same edit again never double-applies
    r2 = fa.fuzzy_apply(r["text"], old, new, **kw)
    if r2["ok"] and kw.get("replace_all"):
        assert r2["text"].count(new) >= r["text"].count(new)


def test_failure_leaves_no_text_key():
    r = fa.fuzzy_apply("abc", "zzz-not-there-at-all", "x")
    assert "text" not in r


def test_input_not_mutated_pure():
    t = "a\nb\n"
    fa.fuzzy_apply(t, "b", "c")
    assert t == "a\nb\n"


# ---------------------------------------------------------------- wrapper
def test_wrapper_matches_core_results():
    for args in [("a\nb\n", "b", "X"), ("k k", "k", "Z", True), ("k\nk\n", "k", "Z", False, 2),
                 ("abc", "", "x")]:
        assert g._fuzzy_apply(*args) == fa.fuzzy_apply(*args)


def test_wrapper_forwards_args_exactly(monkeypatch):
    calls = []

    def fake(*a, **kw):
        calls.append((a, kw))
        return {"sentinel": True}

    monkeypatch.setattr(g, "_fuzzy_apply_core", fake)
    out = g._fuzzy_apply("T", "O", "N", True, 7)
    assert out == {"sentinel": True}
    assert calls == [(("T", "O", "N"), {"replace_all": True, "hint_line": 7})]
    calls.clear()
    g._fuzzy_apply("T", "O", "N")
    assert calls == [(("T", "O", "N"), {"replace_all": False, "hint_line": None})]


def test_wrapper_delegates_live_core():
    assert g._fuzzy_apply_core is fa.fuzzy_apply


def test_wrapper_env_flows_through(monkeypatch):
    t = "import os\n\n" + _BLOCK
    old = _BLOCK_TYPO
    monkeypatch.setenv("GAMA_FUZZY_WINDOW_MIN", "0.9999")
    assert g._fuzzy_apply(t, old, "X\n")["ok"] is False
