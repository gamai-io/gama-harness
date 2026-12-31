"""Offline characterization tests for gama_try_fast_cijena.try_fast_cijena and the harness wrapper."""
import json as real_json
import re
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_try_fast_cijena import try_fast_cijena  # noqa: E402


class Env:
    """Records calls made through the fake harness namespace."""

    def __init__(self):
        self.logs = []
        self.mcp = []
        self.full = []
        self.say = []
        self.mcp_reply = {"rows": []}
        self.full_reply = {}  # term -> rows


def make_h(env=None, **over):
    env = env or Env()

    def mcp_call(name, args):
        env.mcp.append((name, args))
        r = env.mcp_reply
        if isinstance(r, Exception):
            raise r
        return r

    def artikal_full(term):
        env.full.append(term)
        return env.full_reply.get(term)

    def artikal_say(rows, terms):
        env.say.append((rows, terms))
        return "SAY:%d:%s" % (len(rows), ",".join(terms))

    ns = dict(
        _GENERIC_B2B_RE=re.compile(r"b2b"),
        _INT_DB_SIGNAL_RE=re.compile(r"interna"),
        _artikal_full=artikal_full,
        _artikal_say=artikal_say,
        _biz_fp_allowed=lambda: True,
        _business_signal=lambda t: True,
        _fastcheck=lambda s: s,
        _fastpath_off=lambda: False,
        _re=re,
        _strip_json_req=lambda s: s,
        _typo_fix=lambda s: s,
        _wants_json=lambda s: False,
        json=real_json,
        log=lambda m: env.logs.append(m),
        mcp_call=mcp_call,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.env = env
    return h


def run(text, **over):
    h = make_h(**over)
    return try_fast_cijena(h, text), h.env


# ---------- gates ----------

def test_business_gate_blocks_first():
    called = []
    r, env = run("cijena xhd211", _business_signal=lambda t: False,
                 _fastpath_off=lambda: called.append(1) or False)
    assert r is None and called == [] and env.mcp == []


def test_business_gate_receives_text():
    seen = []
    run("cijena xhd211", _business_signal=lambda t: seen.append(t) or False)
    assert seen == ["cijena xhd211"]


def test_fastpath_off():
    r, env = run("cijena xhd211", _fastpath_off=lambda: True)
    assert r is None and env.full == [] and env.mcp == []


def test_profile_not_allowed():
    r, env = run("cijena xhd211", _biz_fp_allowed=lambda: False)
    assert r is None and env.full == []


def test_generic_b2b_with_supplier_returns_none():
    r, _ = run("b2b cijena dobavljac")
    assert r is None
    r, _ = run("b2b cijena kupci")
    assert r is None


def test_generic_b2b_with_internal_db_signal_continues():
    r, env = run("dobavljac b2b interna cijena xhd211",
                 _artikal_full=lambda t: [("X", "n", 1, 2, "kom", "-")])
    assert r is not None and r["fastpath"] == "cijena"


def test_generic_b2b_without_supplier_continues():
    r, env = run("b2b cijena xhd211")
    assert env.full == ["xhd211"]


@pytest.mark.parametrize("word", ["ponuda", "predracun", "predra", "faktura", "dostavnica", "otpremnica", "kalkulacija"])
def test_document_keywords_return_none(word):
    r, env = run("cijena xhd211 %s" % word)
    assert r is None and env.full == []


@pytest.mark.parametrize("word", ["napravi", "word", "excel", "pdf", "dokument", "tabelu", "izvjestaj",
                                  "nacrtaj", "generisi", "fajl", "file", "xlsx", "docx", "csv"])
def test_creation_keywords_return_none(word):
    r, env = run("cijena xhd211 %s" % word)
    assert r is None and env.full == []


@pytest.mark.parametrize("text", ["cijena sa rabat 10%", "popust 5 % na cijena xhd211", "marza 20% cijena xhd211",
                                  "skonto 2,5% cijena xhd211", "discount 10% cijena xhd211"])
def test_math_guard(text):
    r, env = run(text)
    assert r is None and env.full == [] and env.mcp == []


def test_rabat_without_percent_not_guarded():
    r, env = run("rabat cijena xhd211")
    assert env.full == ["xhd211"]


def test_percent_without_rabat_not_guarded():
    r, env = run("cijena xhd211 20%")
    assert env.mcp  # reached SQL lookup (no rabat keyword guard)


def test_no_price_pattern_returns_none():
    r, env = run("zdravo svijete")
    assert r is None and env.logs == []


def test_text_uppercase_is_lowered_for_gating():
    r, env = run("CIJENA XHD211")
    assert env.full == ["xhd211"]


# ---------- typo / json / strip ----------

def test_typo_fix_applied_and_none_safe():
    r, env = run("cijna xhd211", _typo_fix=lambda s: s.replace("cijna", "cijena"))
    assert env.full == ["xhd211"]
    r, env = run("cijena xhd211", _typo_fix=lambda s: None)
    assert r is None and env.full == []


def test_fastcheck_applied_to_typo_output():
    r, env = run("zzz", _typo_fix=lambda s: "cijena", _fastcheck=lambda s: s + " abc12")
    assert env.full == ["abc12"]


def test_strip_json_req_removes_from_term():
    r, env = run("cijena xhd211 as json", _strip_json_req=lambda s: s.replace(" as json", ""),
                 _wants_json=lambda s: True,
                 _artikal_full=lambda t: [("X", "n", 1, 2, "kom", "-")])
    assert r["engine"] == "db" and r["fastpath"] == "cijena"
    assert env.mcp == []


def test_wants_json_receives_original_text():
    seen = []
    run("Cijena XHD211", _wants_json=lambda s: seen.append(s) or False)
    assert seen == ["Cijena XHD211"]


# ---------- term parsing ----------

def test_prefix_words_and_sifra_stripped():
    for q in ("cijena artikla xhd211", "cijena za xhd211", "cijena od xhd211", "cijena sifra xhd211",
              "cijena sifru xhd211", "cijena kod xhd211", "cijena xhd211?"):
        r, env = run(q)
        assert env.full == ["xhd211"], q


def test_alternative_triggers():
    for q in ("koliko kosta xhd211", "kosta xhd211", "mpc xhd211", "vpc xhd211", "cijenu xhd211"):
        r, env = run(q)
        assert env.full == ["xhd211"], q


@pytest.mark.parametrize("q", ["cijena xhd211 i xhd113", "cijena xhd211, xhd113", "cijena xhd211/xhd113",
                               "cijena xhd211 + xhd113", "cijena xhd211 & xhd113", "cijena xhd211 te xhd113",
                               "cijena xhd211 and xhd113", "cijena xhd211 xhd113"])
def test_multi_terms(q):
    r, env = run(q)
    assert env.full == ["xhd211", "xhd113"]


def test_multi_terms_capped_at_eight():
    codes = ["ab%d" % i for i in range(1, 12)]
    r, env = run("cijena " + ", ".join(codes))
    assert env.full == codes[:8]


def test_single_char_terms_dropped():
    r, env = run("cijena a, xhd211")
    assert env.full == ["xhd211"]


def test_only_short_terms_returns_none():
    r, env = run("cijena a")
    assert r is None and env.mcp == []


def test_stopwords_only_term_kept_as_original():
    r, env = run("cijena vpc mpc")
    q = env.mcp[0][1]["query"]
    assert "nazivmat LIKE '%vpc%' AND nazivmat LIKE '%mpc%'" in q


def test_stopword_stripped_from_multiword_term():
    r, env = run("cijena vijak m8 jm")
    q = env.mcp[0][1]["query"]
    assert "'%vijak%'" in q and "'%m8%'" in q and "'%jm%'" not in q


def test_letters_space_digits_joined():
    r, env = run("cijena xhd 211")
    assert env.full == ["xhd211"]


def test_fallback_code_pattern_from_original_text():
    r, env = run("XHD 211 vpc")
    # original-case code joined to "XHD211" fails lowercase fullmatch -> name search
    assert env.full == []
    q = env.mcp[0][1]["query"]
    assert "nazivmat LIKE '%XHD211%'" in q


def test_fallback_needs_price_word():
    r, env = run("XHD 211 prodaja")
    assert r is None


# ---------- lookups ----------

def test_code_term_uses_artikal_full_and_skips_sql():
    env = Env()
    env.full_reply["xhd211"] = [("XHD211", "Naziv", "10", "11.7", "kom", "5")]
    h = make_h(env)
    r = try_fast_cijena(h, "cijena xhd211")
    assert env.mcp == []
    assert r == {"ok": True, "say": "SAY:1:xhd211", "steps": 1, "fastpath": "cijena", "engine": "db"}
    assert env.say[0][0] == [("XHD211", "Naziv", "10", "11.7", "kom", "5")]
    assert env.say[0][1] == ["xhd211"]


def test_code_term_sql_fallback_when_full_empty():
    env = Env()
    env.mcp_reply = {"rows": [["XHD211", " Naziv ", 10, 11.7, "kom"]]}
    try_fast_cijena(make_h(env), "cijena xhd211")
    name, args = env.mcp[0]
    assert name == "sql" and args["db"] == "appdb"
    assert args["query"] == ("SELECT TOP 3 sifmat,nazivmat,vpc,mpc,jm FROM mat "
                             "WHERE UPPER(LTRIM(RTRIM(sifmat)))='XHD211'")
    assert env.say[0][0] == [("XHD211", "Naziv", "10.0", "11.7", "kom", "-")]


def test_name_query_five_word_cap():
    env = Env()
    env.mcp_reply = {"rows": [["S", "N", 1, 1.17, "kom"]]}
    try_fast_cijena(make_h(env), "cijena alfa beta gama delta epsilon zeta")
    q = env.mcp[0][1]["query"]
    assert q.count("LIKE") == 5
    assert "zeta" not in q


def test_quote_removed_from_name_term():
    env = Env()
    try_fast_cijena(make_h(env), "cijena ab'12")
    assert "'%ab%'" in env.mcp[0][1]["query"] or "'%12%'" in env.mcp[0][1]["query"]
    assert "ab'" not in env.mcp[0][1]["query"]


def test_name_term_without_alnum_words_skipped():
    r, env = run("cijena !!")
    assert r is None and env.mcp == []


def test_result_dict_nested_rows_and_top_level_rows():
    for reply in ({"result": {"rows": [["S", "N", 10, 11.7, "kom"]]}}, {"rows": [["S", "N", 10, 11.7, "kom"]]}):
        env = Env()
        env.mcp_reply = reply
        r = try_fast_cijena(make_h(env), "cijena vijak")
        assert r["fastpath"] == "cijena"
        assert env.say[0][0] == [("S", "N", "10.0", "11.7", "kom", "-")]


def test_non_dict_result_falls_back_to_top_level_rows():
    env = Env()
    env.mcp_reply = {"result": "ok", "rows": [["S", "N", 10, 11.7, "kom"]]}
    r = try_fast_cijena(make_h(env), "cijena vijak")
    assert r is not None


def test_no_rows_returns_none_without_log():
    r, env = run("cijena vijak")
    assert r is None and env.logs == []


def test_error_reply_without_rows_returns_none():
    env = Env()
    env.mcp_reply = {"error": "boom"}
    assert try_fast_cijena(make_h(env), "cijena vijak") is None


@pytest.mark.parametrize("vpc,mpc,expect", [
    (10, 11.7, "11.7"),
    (10, 11.0, "11.0"),
    (10, 12.5, "12.5"),
    (10, 20, "11.7"),
    (10, 10, "11.7"),
    (10, None, "11.7"),
    (10, "", "11.7"),
    (0, 5, "0.0"),
    (None, None, "0.0"),
])
def test_mpc_rule(vpc, mpc, expect):
    env = Env()
    env.mcp_reply = {"rows": [["S", "N", vpc, mpc, "kom"]]}
    try_fast_cijena(make_h(env), "cijena vijak")
    assert env.say[0][0][0][3] == expect


def test_row_rounding_and_none_jm():
    env = Env()
    env.mcp_reply = {"rows": [[1, " n ", 10.456, 11.999, None]]}
    try_fast_cijena(make_h(env), "cijena vijak")
    assert env.say[0][0] == [("1", "n", "10.46", "12.0", "", "-")]


def test_duplicates_removed_preserving_order():
    env = Env()
    env.mcp_reply = {"rows": [["A", "N", 10, 11.7, "kom"], ["B", "N", 10, 11.7, "kom"],
                              ["A", "N", 10, 11.7, "kom"]]}
    try_fast_cijena(make_h(env), "cijena vijak")
    assert [r[0] for r in env.say[0][0]] == ["A", "B"]


def test_rows_from_full_and_sql_combined():
    env = Env()
    env.full_reply["xhd211"] = [("X", "Nx", 1, 2, "kom", "3")]
    env.mcp_reply = {"rows": [["Y", "Ny", 10, 11.7, "kom"]]}
    try_fast_cijena(make_h(env), "cijena xhd211 i vijak")
    assert [x[0] for x in env.say[0][0]] == ["X", "Y"]
    assert env.say[0][1] == ["xhd211", "vijak"]


# ---------- result shapes / json / logging ----------

def test_say_shape_and_keys():
    env = Env()
    env.full_reply["xhd211"] = [("X", "N", 1, 2, "kom", "3")]
    r = try_fast_cijena(make_h(env), "cijena xhd211")
    assert set(r) == {"ok", "say", "steps", "fastpath", "engine"}
    assert r["ok"] is True and r["steps"] == 1 and r["engine"] == "db"


def test_json_mode_output():
    env = Env()
    env.full_reply["xhd211"] = [("X", "Naziv č", "1.0", "2.0", "kom", "3")]
    r = try_fast_cijena(make_h(env, _wants_json=lambda s: True), "cijena xhd211")
    assert set(r) == {"ok", "fastpath", "engine", "say", "steps"}
    assert r["fastpath"] == "cijena" and r["engine"] == "db" and r["steps"] == 1
    assert "č" in r["say"] and "\n  " in r["say"]
    assert real_json.loads(r["say"]) == [dict(sifmat="X", nazivmat="Naziv č", vpc="1.0",
                                              mpc="2.0", jm="kom", zaliha="3")]
    assert env.say == []


def test_json_mode_empty_rows_still_none():
    r, env = run("cijena vijak", _wants_json=lambda s: True)
    assert r is None


def test_log_message_terms_and_truncation():
    env = Env()
    env.full_reply["xhd211"] = [("X", "N", 1, 2, "kom", "3")]
    env.full_reply["xhd113"] = [("Y", "N", 1, 2, "kom", "3")]
    try_fast_cijena(make_h(env), "cijena xhd211 i xhd113")
    assert env.logs == ["FASTPATH cijena terms=xhd211,xhd113"]
    env = Env()
    codes = ["abcdefgh%d" % i for i in range(1, 9)]
    for c in codes:
        env.full_reply[c] = [(c, "N", 1, 2, "kom", "3")]
    try_fast_cijena(make_h(env), "cijena " + ", ".join(codes))
    assert env.logs[0] == "FASTPATH cijena terms=" + ",".join(codes)[:60]


# ---------- errors ----------

def test_mcp_exception_logged_and_none():
    env = Env()
    env.mcp_reply = RuntimeError("x" * 300)
    r = try_fast_cijena(make_h(env), "cijena vijak")
    assert r is None
    assert env.logs == ["try_fast_cijena greska: " + "x" * 120]


def test_bad_row_value_logged_and_none():
    env = Env()
    env.mcp_reply = {"rows": [["S", "N", "abc", 1, "kom"]]}
    assert try_fast_cijena(make_h(env), "cijena vijak") is None
    assert env.logs[0].startswith("try_fast_cijena greska:")


def test_artikal_say_exception_returns_none():
    def boom(rows, terms):
        raise ValueError("bad")
    env = Env()
    env.full_reply["xhd211"] = [("X", "N", 1, 2, "kom", "3")]
    assert try_fast_cijena(make_h(env, _artikal_say=boom), "cijena xhd211") is None
    assert env.logs[-1] == "try_fast_cijena greska: bad"


def test_gate_exceptions_are_not_caught():
    def boom():
        raise RuntimeError("gate")
    with pytest.raises(RuntimeError):
        try_fast_cijena(make_h(_fastpath_off=boom), "cijena xhd211")


def test_none_text_returns_none():
    r, env = run(None)
    assert r is None


# ---------- wrapper ----------

def test_wrapper_source_delegates():
    src = (ROOT / "gama_harness.py").read_text(encoding="utf-8", errors="replace")
    assert "from gama_try_fast_cijena import try_fast_cijena as try_fast_cijena_core" in src
    assert ("def try_fast_cijena(text):\n"
            "    return try_fast_cijena_core(sys.modules[__name__], text)") in src


def test_wrapper_forwarding_behaviour():
    env = Env()
    env.full_reply["xhd211"] = [("X", "N", 1, 2, "kom", "3")]
    h = make_h(env)
    mod = types.ModuleType("fake_harness_cijena")
    mod.__dict__.update(vars(h))
    mod.sys = sys
    mod.try_fast_cijena_core = try_fast_cijena
    exec("def try_fast_cijena(text):\n    return try_fast_cijena_core(sys.modules[__name__], text)\n",
         mod.__dict__)
    sys.modules[mod.__name__] = mod
    try:
        r = mod.try_fast_cijena("cijena xhd211")
        assert r["fastpath"] == "cijena" and r["ok"] is True
        assert mod.try_fast_cijena("zdravo") is None
        mod._fastpath_off = lambda: True
        assert mod.try_fast_cijena("cijena xhd211") is None
    finally:
        sys.modules.pop(mod.__name__, None)
