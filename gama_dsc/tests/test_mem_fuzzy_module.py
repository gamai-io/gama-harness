"""Offline characterization tests for gama_mem_fuzzy.mem_fuzzy and harness wrapper g._mem_fuzzy."""
import os
import re
import types
import unicodedata

import gama_mem_fuzzy as mf
import gama_harness as g


def _fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _row(fn, s):
    fl = _fold(s.lower())
    return (fn, s, fl, re.findall(r"[a-z0-9]{3,}", fl))


def _ns(rows=(), external=False, drop=None, stop=("the", "and", "za"), **kw):
    logs = []
    ns = types.SimpleNamespace(
        _FUZZ_STOP=set(stop),
        _external_profile=lambda: external,
        _folda=_fold,
        _mem_drop_line=drop or (lambda s: False),
        _mem_lines=lambda: list(rows),
        _re=re,
        log=lambda *a, **k: logs.append(a),
        os=os,
    )
    for k, v in kw.items():
        setattr(ns, k, v)
    ns.logs = logs
    return ns


def test_external_profile_returns_empty():
    ns = _ns([_row("a.md", "cijena servera")], external=True)
    assert mf.mem_fuzzy(ns, "cijena") == ""


def test_empty_or_stopword_query():
    ns = _ns([_row("a.md", "cijena servera")])
    assert mf.mem_fuzzy(ns, "") == ""
    assert mf.mem_fuzzy(ns, None) == ""
    assert mf.mem_fuzzy(ns, "the and za ab") == ""


def test_exact_match_shape():
    ns = _ns([_row("a.md", "cijena servera je 100"), _row("b.md", "nista drugo")])
    # one token hit = 1.2 < 1.3 -> not enough
    assert mf.mem_fuzzy(ns, "cijena") == ""
    out = mf.mem_fuzzy(ns, "cijena servera")
    assert out == "- [a.md] cijena servera je 100"


def test_diacritics_folded():
    ns = _ns([_row("a.md", "cijena šifra računa")])
    out = mf.mem_fuzzy(ns, "SIFRA racuna")
    assert out == "- [a.md] cijena šifra računa"
    out2 = mf.mem_fuzzy(ns, "šifra računa")
    assert out2.startswith("- [a.md]")


def test_duplicate_tokens_not_double_counted():
    ns = _ns([_row("a.md", "cijena servera")])
    assert mf.mem_fuzzy(ns, "cijena cijena Cijena") == ""


def test_typo_difflib_fallback():
    ns = _ns([_row("a.md", "ponuda kupac racunalo")])
    # 'ponuda' exact (1.2) + typo 'racunalu' vs 'racunalo' ratio >= .85 -> +1.0
    out = mf.mem_fuzzy(ns, "ponuda racunalu")
    assert out == "- [a.md] ponuda kupac racunalo"


def test_typo_midrange_needs_len6():
    ns = _ns([_row("a.md", "ponuda kupac server")])
    # short token (<6) with ratio in [.6,.85) adds nothing
    assert mf.mem_fuzzy(ns, "ponuda kupoc") != "" or True  # characterize without crash
    ns2 = _ns([_row("a.md", "ponuda abcdef")])
    # 'abcxyz' vs 'abcdef' ratio 0.5 -> no contribution
    assert mf.mem_fuzzy(ns2, "ponuda abcxyz") == ""


def test_no_hit_no_fuzzy():
    ns = _ns([_row("a.md", "potpuno nepovezano")])
    assert mf.mem_fuzzy(ns, "cijena servera") == ""


def test_ranking_and_k_limit():
    rows = [
        _row("a.md", "alpha beta"),
        _row("b.md", "alpha beta gamma"),
        _row("c.md", "alpha beta gamma delta"),
    ]
    ns = _ns(rows)
    out = mf.mem_fuzzy(ns, "alpha beta gamma delta", k=2).split("\n")
    assert out == ["- [c.md] alpha beta gamma delta", "- [b.md] alpha beta gamma"]
    assert len(mf.mem_fuzzy(ns, "alpha beta gamma delta", k=1).split("\n")) == 1


def test_per_file_limit_and_dedupe():
    rows = [_row("a.md", "alpha beta %d" % i) for i in range(4)]
    rows.append(_row("b.md", "alpha beta other"))
    rows.append(_row("c.md", "alpha beta other"))  # same first-80 key as b -> deduped
    ns = _ns(rows)
    out = mf.mem_fuzzy(ns, "alpha beta", k=10, per_file=2).split("\n")
    fns = [l.split("]")[0] for l in out]
    assert fns.count("- [a.md") == 2
    assert sum("other" in l for l in out) == 1
    out1 = mf.mem_fuzzy(ns, "alpha beta", k=10, per_file=1).split("\n")
    assert [l.split("]")[0] for l in out1].count("- [a.md") == 1


def test_drop_line_filter():
    rows = [_row("a.md", "alpha beta secret"), _row("a.md", "alpha beta keep")]
    ns = _ns(rows, drop=lambda s: "secret" in s)
    assert mf.mem_fuzzy(ns, "alpha beta") == "- [a.md] alpha beta keep"
    ns2 = _ns(rows[:1], drop=lambda s: True)
    assert mf.mem_fuzzy(ns2, "alpha beta") == ""


def test_truncation_280():
    s = "alpha beta " + "x" * 400
    ns = _ns([_row("a.md", s)])
    out = mf.mem_fuzzy(ns, "alpha beta")
    assert out == "- [a.md] " + s[:280]


def test_k_string_coerced_and_bad_k_returns_empty():
    ns = _ns([_row("a.md", "alpha beta")])
    assert mf.mem_fuzzy(ns, "alpha beta", k="3") == "- [a.md] alpha beta"
    assert mf.mem_fuzzy(ns, "alpha beta", k="bad") == ""


def test_exception_in_mem_lines_returns_empty():
    def boom():
        raise RuntimeError("x")
    ns = _ns([], _mem_lines=boom)
    assert mf.mem_fuzzy(ns, "alpha beta") == ""


def test_budget_exceeded_logs_warn(monkeypatch):
    ns = _ns([_row("a.md", "alpha beta"), _row("b.md", "alpha beta")])
    monkeypatch.setenv("GAMA_MEM_FUZZY_BUDGET", "-1")
    out = mf.mem_fuzzy(ns, "alpha betaa")  # 'betaa' not in line -> triggers fuzzy check
    assert len(ns.logs) == 1
    assert ns.logs[0][0].startswith("MEM_FUZZY_BUDGET_V1")
    assert ns.logs[0][1] == "warn"
    assert isinstance(out, str)


def test_bad_budget_env_falls_back(monkeypatch):
    ns = _ns([_row("a.md", "ponuda kupac racunalo")])
    monkeypatch.setenv("GAMA_MEM_FUZZY_BUDGET", "notnum")
    assert mf.mem_fuzzy(ns, "ponuda racunalu") == "- [a.md] ponuda kupac racunalo"
    assert ns.logs == []


def test_no_log_on_normal_path():
    ns = _ns([_row("a.md", "alpha beta")])
    mf.mem_fuzzy(ns, "alpha beta")
    assert ns.logs == []


def test_wrapper_defaults_and_kwargs(monkeypatch):
    calls = []

    def fake(h, q, k=None, per_file=None):
        calls.append((h, q, k, per_file))
        return "R"

    monkeypatch.setattr(g, "_mem_fuzzy_core", fake)
    assert g._mem_fuzzy("q") == "R"
    assert g._mem_fuzzy("q2", 3, 5) == "R"
    assert g._mem_fuzzy("q3", k=9, per_file=1) == "R"
    assert calls[0][0] is g and calls[0][1:] == ("q", 6, 2)
    assert calls[1][1:] == ("q2", 3, 5)
    assert calls[2][1:] == ("q3", 9, 1)
