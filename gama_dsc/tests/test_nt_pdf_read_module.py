"""Characterization tests for extracted gama_nt_pdf_read.nt_pdf_read + harness wrapper (offline)."""
import os
import shutil
import sys
import types

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_nt_pdf_read import nt_pdf_read  # noqa: E402


class Env:
    def __init__(self, tmp_path):
        self.root = tmp_path / "root"
        self.root.mkdir()
        self.out = tmp_path / "out"
        self.out.mkdir()
        self.pdf = self.root / "a.pdf"
        self.pdf.write_bytes(b"%PDF-fake")
        self.in_calls = []
        self.run_calls = []
        self.run_result = {"rc": 0, "out": "hello"}
        self.run_exc = None

    def in_roots(self, p):
        self.in_calls.append(p)
        if not p:
            return None
        rp = os.path.realpath(p)
        if rp.startswith(str(self.root)):
            return rp
        return None

    def out_dir(self):
        return str(self.out)

    def run(self, argv, cwd, timeout):
        self.run_calls.append((argv, cwd, timeout))
        if self.run_exc:
            raise self.run_exc
        return self.run_result


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.fixture
def h(env):
    return types.SimpleNamespace(_nt_in_roots=env.in_roots, _nt_out_dir=env.out_dir,
                                 _nt_run=env.run, os=os)


@pytest.fixture
def with_pdftotext(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/pdftotext" if n == "pdftotext" else None)


@pytest.fixture
def no_pdftotext(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda n: None)


def _fake_pypdf(monkeypatch, pages=None, exc=None):
    class Page:
        def __init__(self, t):
            self.t = t

        def extract_text(self):
            return self.t

    class Reader:
        def __init__(self, p):
            if exc:
                raise exc
            self.pages = [Page(t) for t in (pages or [])]

    mod = types.ModuleType("pypdf")
    mod.PdfReader = Reader
    monkeypatch.setitem(sys.modules, "pypdf", mod)


# ---- args / root ----
@pytest.mark.parametrize("args", [{}, {"path": None}, {"path": ""}, {"path": "   "}])
def test_empty_path_403(h, env, args):
    r = nt_pdf_read(h, args)
    assert r["ok"] is False and r["code"] == 403
    assert "not allowed" in r["err"]


@pytest.mark.parametrize("bad", [None, "a.pdf"])
def test_non_dict_args_raise(h, bad):
    with pytest.raises(AttributeError):
        nt_pdf_read(h, bad)


def test_outside_root_403(h, env, tmp_path):
    f = tmp_path / "x.pdf"
    f.write_bytes(b"x")
    r = nt_pdf_read(h, {"path": str(f)})
    assert r["code"] == 403 and str(f) in r["err"]


def test_missing_file_404(h, env):
    r = nt_pdf_read(h, {"path": str(env.root / "nope.pdf")})
    assert r["ok"] is False and r["code"] == 404


def test_directory_404(h, env):
    d = env.root / "d"
    d.mkdir()
    assert nt_pdf_read(h, {"path": str(d)})["code"] == 404


def test_path_is_stripped(h, env, with_pdftotext):
    nt_pdf_read(h, {"path": "  %s  " % env.pdf})
    assert env.in_calls == [str(env.pdf)]


# ---- pdftotext ----
def test_pdftotext_ok(h, env, with_pdftotext):
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r == {"ok": True, "path": str(env.pdf), "pages": "all", "via": "pdftotext",
                 "chars": 5, "text": "hello"}
    argv, cwd, to = env.run_calls[0]
    assert argv == ["pdftotext", "-layout", str(env.pdf), "-"]
    assert cwd == str(env.out) and to == 60


def test_pdftotext_none_out(h, env, with_pdftotext):
    env.run_result = {"rc": 0, "out": None}
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["ok"] and r["chars"] == 0 and r["text"] == ""


@pytest.mark.parametrize("pages,f,l", [("2", 2, 2), ("1-3", 1, 3), (" 4 - 6 ", 4, 6)])
def test_pages_variants(h, env, with_pdftotext, pages, f, l):
    r = nt_pdf_read(h, {"path": str(env.pdf), "pages": pages})
    assert r["pages"] == pages.strip()
    assert env.run_calls[0][0] == ["pdftotext", "-layout", "-f", str(f), "-l", str(l), str(env.pdf), "-"]


@pytest.mark.parametrize("pages", ["0", "3-1", "abc", "1-", "-2", "0-2", "1-x"])
def test_pages_invalid(h, env, with_pdftotext, pages):
    r = nt_pdf_read(h, {"path": str(env.pdf), "pages": pages})
    assert r["ok"] is False and "pages format" in r["err"]
    assert env.run_calls == []


@pytest.mark.parametrize("mc,expect", [
    (None, 20000), (0, 20000), ("bad", 20000), (10, 500), (-5, 500),
    (1000, 1000), (999999, 100000), ("750", 750)])
def test_max_chars_clamp(h, env, with_pdftotext, mc, expect):
    env.run_result = {"rc": 0, "out": "x" * 150000}
    r = nt_pdf_read(h, {"path": str(env.pdf), "max_chars": mc})
    assert r["chars"] == 150000
    assert len(r["text"]) == expect


def test_truncation_keeps_total_chars(h, env, with_pdftotext):
    env.run_result = {"rc": 0, "out": "y" * 1000}
    r = nt_pdf_read(h, {"path": str(env.pdf), "max_chars": 500})
    assert r["chars"] == 1000 and r["text"] == "y" * 500


# ---- fallback to pypdf ----
def test_no_pdftotext_pypdf_ok(h, env, no_pdftotext, monkeypatch):
    _fake_pypdf(monkeypatch, ["p1", "p2", None])
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["via"] == "pypdf" and r["total_pages"] == 3
    assert r["text"] == "p1\np2\n" and r["chars"] == 6
    assert env.run_calls == []


def test_pypdf_page_range(h, env, no_pdftotext, monkeypatch):
    _fake_pypdf(monkeypatch, ["a", "b", "c", "d"])
    r = nt_pdf_read(h, {"path": str(env.pdf), "pages": "2-3"})
    assert r["text"] == "b\nc" and r["pages"] == "2-3"
    r = nt_pdf_read(h, {"path": str(env.pdf), "pages": "3-99"})
    assert r["text"] == "c\nd"
    r = nt_pdf_read(h, {"path": str(env.pdf), "pages": "9"})
    assert r["text"] == "" and r["ok"]


def test_pypdf_truncation(h, env, no_pdftotext, monkeypatch):
    _fake_pypdf(monkeypatch, ["z" * 2000])
    r = nt_pdf_read(h, {"path": str(env.pdf), "max_chars": 500})
    assert r["chars"] == 2000 and len(r["text"]) == 500


def test_pdftotext_nonzero_falls_back(h, env, with_pdftotext, monkeypatch):
    env.run_result = {"rc": 1, "out": "", "err": "boom"}
    _fake_pypdf(monkeypatch, ["ok"])
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["via"] == "pypdf" and r["text"] == "ok"
    assert len(env.run_calls) == 1


def test_pdftotext_timeout_rc_falls_back_and_reports(h, env, with_pdftotext, monkeypatch):
    env.run_result = {"rc": None, "err": "timeout" * 100}
    _fake_pypdf(monkeypatch, exc=RuntimeError("corrupt"))
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["ok"] is False
    assert r["err"] == "pdf read: corrupt"
    assert r["pdftotext"] == ("timeout" * 100)[:200]


def test_pdftotext_error_prefers_out_over_err(h, env, with_pdftotext, monkeypatch):
    env.run_result = {"rc": 2, "out": "O" * 300, "err": "E"}
    _fake_pypdf(monkeypatch, exc=ValueError("x"))
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["pdftotext"] == "O" * 200


def test_no_pdftotext_message(h, env, no_pdftotext, monkeypatch):
    _fake_pypdf(monkeypatch, exc=ValueError("bad" * 100))
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["pdftotext"] == "pdftotext nije instaliran"
    assert r["err"] == "pdf read: " + ("bad" * 100)[:200]


def test_no_pdf_libs(h, env, no_pdftotext, monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdf", None)
    monkeypatch.setitem(sys.modules, "PyPDF2", None)
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["ok"] is False and r["err"].startswith("pdf read:")


def test_pypdf2_fallback(h, env, no_pdftotext, monkeypatch):
    monkeypatch.setitem(sys.modules, "pypdf", None)
    mod = types.ModuleType("PyPDF2")

    class R:
        def __init__(self, p):
            self.pages = [types.SimpleNamespace(extract_text=lambda: "legacy")]

    mod.PdfReader = R
    monkeypatch.setitem(sys.modules, "PyPDF2", mod)
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["via"] == "pypdf" and r["text"] == "legacy"


def test_run_exception_propagates(h, env, with_pdftotext):
    env.run_exc = RuntimeError("spawn fail")
    with pytest.raises(RuntimeError):
        nt_pdf_read(h, {"path": str(env.pdf)})


def test_run_returns_empty_dict_falls_back(h, env, with_pdftotext, monkeypatch):
    env.run_result = {}
    _fake_pypdf(monkeypatch, exc=ValueError("e"))
    r = nt_pdf_read(h, {"path": str(env.pdf)})
    assert r["ok"] is False and r["pdftotext"] == ""


# ---- harness wrapper ----
def test_wrapper_forwards(monkeypatch):
    try:
        import gama_harness
    except Exception as e:  # pragma: no cover
        pytest.skip("gama_harness import failed: %r" % (e,))
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "sentinel"}

    monkeypatch.setattr(gama_harness, "_nt_pdf_read_core", fake)
    a = {"path": "/x"}
    assert gama_harness._nt_pdf_read(a) == {"ok": "sentinel"}
    assert seen["h"] is sys.modules["gama_harness"] and seen["a"] is a
