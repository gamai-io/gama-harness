"""Offline characterization tests for gama_try_fast_binary_check.try_fast_binary_check and harness wrapper."""
import os
import re
import sys
import types

import pytest

import gama_try_fast_binary_check as mod
import gama_harness as g


def _ns(off=None, log=None):
    logs = []
    tl = types.SimpleNamespace()
    if off is not None:
        tl.off = off
    ns = types.SimpleNamespace(
        _TL_FAST=tl,
        _re=re,
        log=(log if log is not None else logs.append),
        os=os,
    )
    return ns, logs


def _w(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20
JPEG = b"\xff\xd8\xff\xe0" + b"abcdefgh"
ZIP = b"PK\x03\x04" + b"abcdefgh"


def test_off_flag_returns_none(tmp_path):
    ns, logs = _ns(off=True)
    p = _w(tmp_path, "a.png", PNG)
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None
    assert logs == []


def test_off_false_not_blocking(tmp_path):
    ns, _ = _ns(off=False)
    p = _w(tmp_path, "a.png", PNG)
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is not None


@pytest.mark.parametrize("kw", ["procitaj", "citaj", "otvori", "pokazi", "sadrzaj", "sta pise", "PROCITAJ", "Sta Pise"])
def test_intent_positive(tmp_path, kw):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)
    r = mod.try_fast_binary_check(ns, "%s %s" % (kw, p))
    assert r is not None and r["engine"] == "binary_check"


@pytest.mark.parametrize("txt", ["", None, "hello {p}", "delete {p}", "run {p}"])
def test_intent_negative(tmp_path, txt):
    ns, logs = _ns()
    p = _w(tmp_path, "a.png", PNG)
    t = txt.format(p=p) if txt else txt
    assert mod.try_fast_binary_check(ns, t) is None
    assert logs == []


def test_no_path_in_text():
    ns, _ = _ns()
    assert mod.try_fast_binary_check(ns, "procitaj nesto") is None


def test_missing_file(tmp_path):
    ns, _ = _ns()
    assert mod.try_fast_binary_check(ns, "procitaj %s/nope.png" % tmp_path) is None


def test_directory_not_file(tmp_path):
    ns, _ = _ns()
    assert mod.try_fast_binary_check(ns, "procitaj %s" % tmp_path) is None


def test_empty_file(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "e.bin", b"")
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None


def test_png_result_shape_and_log(tmp_path):
    ns, logs = _ns()
    p = _w(tmp_path, "a.png", PNG)
    r = mod.try_fast_binary_check(ns, "procitaj " + p)
    n = len(PNG)
    assert r == {
        "ok": True,
        "say": "**`a.png`** je **PNG slika** (%d bajtova) — ne može se čitati kao tekst." % n,
        "steps": 1, "engine": "binary_check", "fastpath": "binary_check", "verified": True,
        "proof": {"verified": True, "checks": ["magic/byte scan"], "edited": [],
                  "note": "PNG slika %d B" % n},
    }
    assert logs == ["BINARY_CHECK_V1: a.png -> PNG slika (%d B)" % n]


def test_jpeg(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.jpg", JPEG)
    assert "JPEG slika" in mod.try_fast_binary_check(ns, "citaj " + p)["say"]


def test_zip(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.docx", ZIP)
    assert "ZIP/DOCX/XLSX arhiv" in mod.try_fast_binary_check(ns, "citaj " + p)["say"]


def test_pdf_returns_none(tmp_path):
    ns, logs = _ns()
    p = _w(tmp_path, "a.pdf", b"%PDF-1.4\n\x00\x00\x00")
    assert mod.try_fast_binary_check(ns, "citaj " + p) is None
    assert logs == []


def test_nul_byte_generic_binary(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "x.dat", b"abc\x00def")
    r = mod.try_fast_binary_check(ns, "otvori " + p)
    assert "binary file" in r["say"] and r["proof"]["note"] == "binary file 7 B"


def test_control_ratio_above_threshold(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "x.dat", b"\x01" * 4 + b"a" * 6)  # 40% ctrl, no NUL
    assert mod.try_fast_binary_check(ns, "otvori " + p)["engine"] == "binary_check"


def test_control_ratio_at_threshold_is_not_binary(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "x.dat", b"\x01" * 3 + b"a" * 7)  # exactly 0.30, not > 0.30
    assert mod.try_fast_binary_check(ns, "otvori " + p) is None


def test_whitespace_controls_not_counted(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "x.txt", b"\t\n\r\x0b\x0c" * 10)
    assert mod.try_fast_binary_check(ns, "otvori " + p) is None


def test_plain_text_none(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "t.txt", b"hello world\n")
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None


def test_extension_ignored_content_decides(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "fake.png", b"just text")
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None


def test_large_file_size_reported_full_but_only_head_scanned(tmp_path):
    ns, _ = _ns()
    data = b"a" * 8192 + b"\x00" * 5000  # NUL beyond first 8 KB
    p = _w(tmp_path, "big.dat", data)
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None
    data2 = b"\x00" + b"a" * 20000
    p2 = _w(tmp_path, "big2.dat", data2)
    r = mod.try_fast_binary_check(ns, "procitaj " + p2)
    assert r["proof"]["note"] == "binary file 20001 B"


def test_trailing_punctuation_stripped(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)
    r = mod.try_fast_binary_check(ns, "sta pise u %s?" % p)
    assert r is not None


def test_first_existing_path_used(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)
    r = mod.try_fast_binary_check(ns, "procitaj %s/missing.png %s" % (tmp_path, p))
    assert "a.png" in r["say"]


def test_getsize_error_returns_none(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)

    class _OS:
        path = types.SimpleNamespace(
            isfile=os.path.isfile,
            getsize=staticmethod(lambda f: (_ for _ in ()).throw(OSError("x"))),
            basename=os.path.basename)

    ns.os = _OS
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None


def test_exception_logged_and_none(tmp_path):
    ns, logs = _ns()
    p = _w(tmp_path, "a.png", PNG)
    calls = []

    def bad_log(m):
        calls.append(m)
        if len(calls) == 1:
            raise RuntimeError("boom")

    ns.log = bad_log
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None
    assert calls[1] == "BINARY_CHECK_V1 greska: boom"


def test_exception_and_log_failure_swallowed(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)

    def bad_log(m):
        raise RuntimeError("boom")

    ns.log = bad_log
    assert mod.try_fast_binary_check(ns, "procitaj " + p) is None


def test_exception_message_truncated(tmp_path):
    ns, _ = _ns()
    p = _w(tmp_path, "a.png", PNG)
    calls = []

    def bad_log(m):
        calls.append(m)
        if len(calls) == 1:
            raise RuntimeError("x" * 300)

    ns.log = bad_log
    mod.try_fast_binary_check(ns, "procitaj " + p)
    assert calls[1] == "BINARY_CHECK_V1 greska: " + "x" * 100


def test_wrapper_delegates_to_core(monkeypatch):
    if getattr(g.try_fast_binary_check, "__name__", "") != "try_fast_binary_check" or \
            getattr(g.try_fast_binary_check, "__module__", g.__name__) != g.__name__:
        pytest.skip("wrapper overridden by external-profile fastpath")
    calls = []

    def fake(h, t):
        calls.append((h, t))
        return {"sentinel": 1}

    monkeypatch.setattr(g, "try_fast_binary_check_core", fake)
    assert g.try_fast_binary_check("hi") == {"sentinel": 1}
    assert calls == [(sys.modules[g.__name__], "hi")]


def test_wrapper_live_context(tmp_path, monkeypatch):
    if getattr(g.try_fast_binary_check, "__name__", "") != "try_fast_binary_check" or \
            getattr(g.try_fast_binary_check, "__module__", g.__name__) != g.__name__:
        pytest.skip("wrapper overridden by external-profile fastpath")
    p = _w(tmp_path, "a.png", PNG)
    logs = []
    monkeypatch.setattr(g, "log", logs.append)
    monkeypatch.setattr(g._TL_FAST, "off", False, raising=False)
    r = g.try_fast_binary_check("procitaj " + p)
    assert r["fastpath"] == "binary_check"
    assert logs and logs[0].startswith("BINARY_CHECK_V1: a.png")
