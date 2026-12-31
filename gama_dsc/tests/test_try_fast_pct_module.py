"""Offline characterization tests for gama_try_fast_pct.try_fast_pct and the harness wrapper."""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_pct import try_fast_pct  # noqa: E402


def make_h(agent_first=False, off=None, has_off=True):
    tl = types.SimpleNamespace()
    if has_off:
        tl.off = off
    af = agent_first if callable(agent_first) else (lambda: agent_first)
    return types.SimpleNamespace(_TL_FAST=tl, _agent_first=af)


def run(text, **kw):
    return try_fast_pct(make_h(**kw), text)


def say(text):
    return run(text)["say"]


# ---------- gates ----------

@pytest.mark.parametrize("off", [True, 1, "yes"])
def test_tl_fast_off_truthy_returns_none(off):
    assert run("10% od 200", off=off) is None


@pytest.mark.parametrize("off", [None, False, 0])
def test_tl_fast_off_falsy_allows(off):
    assert run("10% od 200", off=off)["ok"] is True


def test_tl_fast_without_off_attr_allows():
    assert run("10% od 200", has_off=False)["ok"] is True


def test_agent_first_true_returns_none():
    assert run("10% od 200", agent_first=True) is None


def test_agent_first_truthy_nonbool_returns_none():
    assert run("10% od 200", agent_first=lambda: "yes") is None


def test_agent_first_error_is_swallowed_and_continues():
    def boom():
        raise RuntimeError("x")
    assert run("10% od 200", agent_first=boom)["engine"] == "fast-pct"


def test_agent_first_error_skips_off_check():
    def boom():
        raise RuntimeError("x")
    assert run("10% od 200", agent_first=boom, off=True)["ok"] is True


# ---------- result shape ----------

def test_result_shape():
    assert run("10% od 200") == {
        "ok": True,
        "say": "10% od 200 = **20.00**",
        "steps": 1,
        "engine": "fast-pct",
        "trajectory": [{"tool": "pct_math", "ok": True, "args": {"pct": "10", "base": "200"}}],
    }


def test_label_strips_surrounding_text():
    assert say("koliko je 15% od 80 molim") == "15% od 80 = **12.00**"


# ---------- positive phrases ----------

@pytest.mark.parametrize("text", [
    "20 posto od 50", "20 postotak od 50", "20 procenat od 50",
    "20 procenata od 50", "20 percent od 50", "20 PERCENT OD 50", "20 % od 50",
    "20% od 50", "20 % od 50",
])
def test_percent_words(text):
    assert say(text).endswith("= **10.00**")


def test_unicode_trailing_symbol_ok():
    assert say("10% od 200 €") == "10% od 200 = **20.00**"


def test_pct_decimal_comma_and_dot():
    assert say("12,5% od 200").endswith("**25.00**")
    assert say("12.5% od 200").endswith("**25.00**")
    assert run("12,5% od 200")["trajectory"][0]["args"]["pct"] == "12.5"


def test_base_separators():
    def base(t):
        return run(t)["trajectory"][0]["args"]["base"]
    assert base("10% od 1.000") == "1000"
    assert base("10% od 1,000") == "1000"
    assert base("10% od 1.000,50") == "1000.50"
    assert base("10% od 12,5") == "12.5"
    assert base("10% od 12.5") == "12.5"
    assert base("10% od 1.000.000") == "1000000"


def test_mixed_sep_english_style_is_characterized():
    # both separators: '.' dropped, ',' becomes decimal point
    assert run("10% od 1,000.50")["trajectory"][0]["args"]["base"] == "1.00050"


def test_int_and_zero():
    assert say("0% od 100").endswith("**0.00**")
    assert say("100% od 0").endswith("**0.00**")
    assert say("250% od 40").endswith("**100.00**")


# ---------- rounding ----------

@pytest.mark.parametrize("text,val", [
    ("1% od 0.5", "0.01"),    # 0.005 -> half up
    ("12.5% od 0.04", "0.01"),
    ("1% od 1.5", "0.02"),    # 0.015
    ("1% od 2.5", "0.03"),    # 0.025
    ("10% od 0.04", "0.00"),  # 0.004
    ("33.33% od 100", "33.33"),
    ("33,333% od 100", "33333.00"),
    ("33.335% od 100", "33335.00"),
])
def test_rounding(text, val):
    assert say(text).endswith("**%s**" % val)


# ---------- negative ----------

@pytest.mark.parametrize("text", [
    "10% od 200 pdv",
    "PDV 10% od 200",
    "10% od 200 plus 5",
    "10% od 200 + 5",
    "10% od 200 minus 5",
    "10% od 200 dodaj mi",
    "10% od 200 umanji",
    "10% od 200 puta 2",
    "-10% od 200",
    "10% od 200 * 2",
    "5 kom 10% od 200",
    "10% od 200 i 5% od 100",
    "koliko je od 200",
    "10 od 200",
    "10 ％ od 200",
    "10% of 200",
    "",
    "zdravo",
])
def test_negative_returns_none(text):
    assert run(text) is None


@pytest.mark.parametrize("text", [None, 12, 0, [], {}])
def test_non_string_input(text):
    assert run(text) is None


def test_non_string_stringified():
    class T:
        def __str__(self):
            return "10% od 200"
    assert run(T())["say"] == "10% od 200 = **20.00**"


def test_bad_number_returns_none():
    assert run("1.2.3% od 200") is None


def test_missing_attr_in_harness_raises():
    with pytest.raises(AttributeError):
        try_fast_pct(types.SimpleNamespace(), "10% od 200")


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_pct import try_fast_pct as try_fast_pct_core" in src
    assert ("def try_fast_pct(text):\n"
            "    return try_fast_pct_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    w = getattr(gh, "try_fast_pct", None)
    if w is None or getattr(w, "__module__", None) != gh.__name__ or w.__name__ != "try_fast_pct" \
            or "try_fast_pct_core" not in w.__code__.co_names:
        if gh._external_profile():
            pytest.skip("external-profile fastpath overrides try_fast_pct wrapper")
        pytest.fail("try_fast_pct wrapper unexpectedly overridden in non-external profile")
    seen = []

    def fake_core(harness, text):
        seen.append((harness, text))
        return {"sentinel": text}

    monkeypatch.setattr(gh, "try_fast_pct_core", fake_core)
    assert gh.try_fast_pct("10% od 200") == {"sentinel": "10% od 200"}
    assert seen[0][0] is sys.modules[gh.__name__] and seen[0][1] == "10% od 200"
    assert gh.try_fast_pct("zdravo") == {"sentinel": "zdravo"}
