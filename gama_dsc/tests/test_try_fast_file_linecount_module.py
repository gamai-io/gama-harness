"""Offline characterization tests for gama_try_fast_file_linecount.try_fast_file_linecount and harness wrapper."""
import os
import re
import sys
import types

import pytest

import gama_try_fast_file_linecount as mod
import gama_harness as g


def _ns(off=None, log=None, os_mod=None):
    logs = []
    tl = types.SimpleNamespace()
    if off is not None:
        tl.off = off
    ns = types.SimpleNamespace(
        _TL_FAST=tl,
        _re=re,
        log=(log if log is not None else logs.append),
        os=(os_mod if os_mod is not None else os),
    )
    return ns, logs


def _w(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return str(p)


def _raise(exc):
    raise exc


def test_off_true_returns_none(tmp_path):
    ns, logs = _ns(off=True)
    p = _w(tmp_path, "a.txt", "x\n")
    assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is None
    assert logs == []


def test_off_false_and_missing_not_blocking(tmp_path):
    p = _w(tmp_path, "a.txt", "x\n")
    for off in (False, None):
        ns, _ = _ns(off=off)
        assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is not None


@pytest.mark.parametrize("kw", ["koliko linija", "koliko redova", "koliko bajtova", "koliko byte",
                                "broj linija", "broj redova", "broj bajt", "KOLIKO LINIJA",
                                "Broj Redova", "koliko   linija"])
def test_intent_positive(tmp_path, kw):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\nb\n")
    r = mod.try_fast_file_linecount(ns, "%s ima %s" % (kw, p))
    assert r is not None and r["engine"] == "file_stats"


@pytest.mark.parametrize("txt", ["", None, 0, "hello PATH", "koliko PATH", "broj PATH",
                                 "linija PATH", "koliko ima PATH"])
def test_intent_negative(tmp_path, txt):
    ns, logs = _ns()
    p = _w(tmp_path, "a.txt", "a\n")
    if isinstance(txt, str):
        txt = txt.replace("PATH", p)
    assert mod.try_fast_file_linecount(ns, txt) is None
    assert logs == []


def test_intent_unicode_and_surrounding(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "č.txt", "a\n")
    r = mod.try_fast_file_linecount(ns, "Šta je s tim, koliko linija ima %s ?" % p)
    assert r is not None
    assert "`č.txt`" in r["say"]


def test_no_path_returns_none():
    ns, logs = _ns()
    assert mod.try_fast_file_linecount(ns, "koliko linija ima fajl.txt") is None
    assert logs == []


def test_missing_file_returns_none(tmp_path):
    ns, logs = _ns()
    assert mod.try_fast_file_linecount(ns, "koliko linija ima %s/nope.txt" % tmp_path) is None
    assert logs == []


def test_directory_not_file(tmp_path):
    ns, _ = _ns()
    assert mod.try_fast_file_linecount(ns, "koliko linija ima %s" % tmp_path) is None


def test_basic_counts_and_shape(tmp_path):
    ns, logs = _ns()
    p = _w(tmp_path, "a.txt", "one\ntwo\nthree\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima " + p)
    assert r == dict(
        ok=True,
        say="**`a.txt`**: **3 linija**, **14 bajtova**",
        steps=1, engine="file_stats", fastpath="file_stats", verified=True,
        proof=dict(verified=True, checks=["line count", "size"], edited=[],
                   note="lines=3 bytes=14"),
    )
    assert logs == ["FILE_STATS_V1: a.txt lines=3 bytes=14"]


def test_no_trailing_newline_counts_last_line(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "one\ntwo")
    r = mod.try_fast_file_linecount(ns, "koliko linija " + p)
    assert "**2 linija**" in r["say"] and "**7 bajtova**" in r["say"]


def test_empty_file(tmp_path):
    ns, logs = _ns()
    p = _w(tmp_path, "e.txt", b"")
    r = mod.try_fast_file_linecount(ns, "koliko bajtova ima " + p)
    assert r["say"] == "**`e.txt`**: **0 linija**, **0 bajtova** (prazan fajl)"
    assert r["proof"]["note"] == "lines=0 bytes=0"
    assert logs == ["FILE_STATS_V1: e.txt lines=0 bytes=0"]


def test_empty_file_ignores_first_last(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "e.txt", b"")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s prva zadnja" % p)
    assert "Prva linija" not in r["say"] and "Zadnja linija" not in r["say"]


def test_binary_file_replace_errors(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "b.bin", b"\xff\xfe\x00\nab\n\x80\x81")
    r = mod.try_fast_file_linecount(ns, "koliko bajtova ima " + p)
    assert r is not None
    assert "**9 bajtova**" in r["say"]
    assert "**3 linija**" in r["say"]


def test_utf8_bytes_vs_lines(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "u.txt", "čć\nšđ\n")
    r = mod.try_fast_file_linecount(ns, "broj linija " + p)
    assert "**2 linija**" in r["say"] and "**10 bajtova**" in r["say"]


@pytest.mark.parametrize("fmt", ["koliko linija ima '%s'", 'koliko linija ima "%s"',
                                 "koliko linija ima (%s)", "koliko linija ima [%s]"])
def test_path_delimiters(tmp_path, fmt):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\n")
    r = mod.try_fast_file_linecount(ns, fmt % p)
    assert r is not None and "**1 linija**" in r["say"]


@pytest.mark.parametrize("suffix", ["?", ".", ",", ";", ":", "!", "?!"])
def test_trailing_punct_stripped(tmp_path, suffix):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima " + p + suffix)
    assert r is not None and "`a.txt`" in r["say"]


def test_path_with_space_truncated(tmp_path):
    ns, _ = _ns()
    d = tmp_path / "my dir"
    d.mkdir()
    p = _w(d, "a.txt", "a\n")
    assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is None


def test_first_valid_path_wins(tmp_path):
    ns, _ = _ns()
    p1 = _w(tmp_path, "one.txt", "a\n")
    p2 = _w(tmp_path, "two.txt", "a\nb\nc\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s/missing.txt %s %s" % (tmp_path, p2, p1))
    assert "`two.txt`" in r["say"] and "**3 linija**" in r["say"]


def test_first_line_extra(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "alpha\nbeta\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s i prva linija" % p)
    assert r["say"].endswith("\n- Prva linija: `alpha`")
    assert "Zadnja" not in r["say"]


def test_first_line_english_and_case(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "alpha\nbeta\n")
    r = mod.try_fast_file_linecount(ns, "broj linija %s FIRST" % p)
    assert "Prva linija: `alpha`" in r["say"]


def test_last_line_skips_blank_trailing(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "alpha\nbeta\n\n  \n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s zadnja" % p)
    assert r["say"].endswith("\n- Zadnja linija: `beta`")


@pytest.mark.parametrize("w", ["zadnji", "posljednja", "last"])
def test_last_keywords(tmp_path, w):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "alpha\nbeta\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s %s" % (p, w))
    assert "Zadnja linija: `beta`" in r["say"]


def test_first_and_last_order(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "alpha\nbeta\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s prva i zadnja" % p)
    assert r["say"].index("Prva linija") < r["say"].index("Zadnja linija")


def test_long_line_truncated_to_120(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "x" * 300 + "\n" + "y" * 300 + "\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s prva zadnja" % p)
    assert "`%s`" % ("x" * 120) in r["say"] and "x" * 121 not in r["say"]
    assert "`%s`" % ("y" * 120) in r["say"] and "y" * 121 not in r["say"]


def test_keyword_substring_not_word(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\n")
    r = mod.try_fast_file_linecount(ns, "koliko linija %s primarna" % p)
    assert "Prva" not in r["say"]


def test_open_failure_gives_zero_lines(tmp_path, monkeypatch):
    ns, logs = _ns()
    p = _w(tmp_path, "a.txt", "a\nb\n")
    monkeypatch.setattr("builtins.open", lambda *a, **k: _raise(OSError("nope")))
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s prva" % p)
    assert r["say"] == "**`a.txt`**: **0 linija**, **4 bajtova**"
    assert logs == ["FILE_STATS_V1: a.txt lines=0 bytes=4"]


def test_extras_failure_swallowed(tmp_path, monkeypatch):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\nb\n")
    real = open
    n = dict(c=0)

    def flaky(*a, **k):
        n["c"] += 1
        if n["c"] >= 2:
            raise OSError("second open fails")
        return real(*a, **k)

    monkeypatch.setattr("builtins.open", flaky)
    r = mod.try_fast_file_linecount(ns, "koliko linija ima %s prva" % p)
    assert r["say"] == "**`a.txt`**: **2 linija**, **4 bajtova**"


def _fake_os(msg):
    return types.SimpleNamespace(path=types.SimpleNamespace(
        isfile=lambda q: True,
        getsize=lambda q: _raise(OSError(msg)),
        basename=os.path.basename))


def test_getsize_error_returns_none_and_logs(tmp_path):
    p = _w(tmp_path, "a.txt", "a\n")
    ns, logs = _ns(os_mod=_fake_os("size boom"))
    assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is None
    assert logs == ["FILE_STATS_V1 greska: size boom"]


def test_error_log_truncated_to_100(tmp_path):
    p = _w(tmp_path, "a.txt", "a\n")
    ns, logs = _ns(os_mod=_fake_os("E" * 300))
    assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is None
    assert logs == ["FILE_STATS_V1 greska: " + "E" * 100]


def test_log_failure_swallowed(tmp_path):
    p = _w(tmp_path, "a.txt", "a\n")
    ns, _ = _ns(log=lambda m: _raise(RuntimeError("log dead")))
    # log raises in success path -> outer except -> error log raises too -> None
    assert mod.try_fast_file_linecount(ns, "koliko linija ima " + p) is None


def test_regex_error_returns_none():
    class BadRe:
        @staticmethod
        def search(*a, **k):
            raise RuntimeError("re boom")

    ns, logs = _ns()
    ns._re = BadRe
    assert mod.try_fast_file_linecount(ns, "koliko linija /x") is None
    assert logs == ["FILE_STATS_V1 greska: re boom"]


def test_result_is_fresh_dict(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.txt", "a\n")
    r1 = mod.try_fast_file_linecount(ns, "koliko linija " + p)
    r2 = mod.try_fast_file_linecount(ns, "koliko linija " + p)
    assert r1 == r2 and r1 is not r2 and r1["proof"] is not r2["proof"]


def _wrapper_ok():
    return (getattr(g.try_fast_file_linecount, "__name__", "") == "try_fast_file_linecount"
            and getattr(g.try_fast_file_linecount, "__module__", g.__name__) == g.__name__)


def test_wrapper_delegates_to_core(monkeypatch):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external-profile fastpath")
    calls = []

    def fake(h, t):
        calls.append((h, t))
        return dict(sentinel=1)

    monkeypatch.setattr(g, "try_fast_file_linecount_core", fake)
    assert g.try_fast_file_linecount("hi") == dict(sentinel=1)
    assert calls == [(sys.modules[g.__name__], "hi")]


def test_wrapper_live_context(tmp_path, monkeypatch):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external-profile fastpath")
    p = _w(tmp_path, "a.txt", "a\nb\n")
    logs = []
    monkeypatch.setattr(g, "log", logs.append)
    monkeypatch.setattr(g._TL_FAST, "off", False, raising=False)
    r = g.try_fast_file_linecount("koliko linija ima " + p)
    assert r["fastpath"] == "file_stats"
    assert logs == ["FILE_STATS_V1: a.txt lines=2 bytes=4"]


def test_wrapper_off_gate(tmp_path, monkeypatch):
    if not _wrapper_ok():
        pytest.skip("wrapper overridden by external-profile fastpath")
    p = _w(tmp_path, "a.txt", "a\n")
    monkeypatch.setattr(g._TL_FAST, "off", True, raising=False)
    assert g.try_fast_file_linecount("koliko linija ima " + p) is None
