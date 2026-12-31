"""Offline characterization tests for gama_nt6_pdf.nt6_pdf_forms and the harness wrapper."""
import os
import sys
import time
import types

import pytest

import gama_nt6_pdf


class FakeReader:
    fields = {}
    pages_n = 1
    annots = 0
    raise_init = False
    raise_fields = False

    def __init__(self, path):
        if FakeReader.raise_init:
            raise ValueError("bad pdf")
        self.path = path
        self.pages = [{"/Annots": [1] * FakeReader.annots} for _ in range(FakeReader.pages_n)]

    def get_fields(self):
        if FakeReader.raise_fields:
            raise RuntimeError("x")
        return FakeReader.fields


class FakeWriter:
    raise_write = False
    updates = []

    def __init__(self, clone_from=None):
        self.pages = list(clone_from.pages)
        self.need = False

    def set_need_appearances_writer(self, v):
        self.need = v

    def update_page_form_field_values(self, pg, vals):
        FakeWriter.updates.append(dict(vals))

    def write(self, f):
        if FakeWriter.raise_write:
            raise OSError("disk")
        f.write(b"%PDF-fake")


@pytest.fixture(autouse=True)
def fake_pypdf(monkeypatch):
    mod = types.ModuleType("pypdf")
    mod.PdfReader = FakeReader
    mod.PdfWriter = FakeWriter
    monkeypatch.setitem(sys.modules, "pypdf", mod)
    FakeReader.fields = {}
    FakeReader.pages_n = 1
    FakeReader.annots = 0
    FakeReader.raise_init = False
    FakeReader.raise_fields = False
    FakeWriter.raise_write = False
    FakeWriter.updates = []


class Shutil:
    def __init__(self, tk=None):
        self.tk = tk

    def which(self, name):
        return self.tk


def make_h(tmp_path, tk=None, run=None):
    src = tmp_path / "in.pdf"
    src.write_bytes(b"%PDF-src")
    calls = []

    def in_roots(p, create=False):
        if not p:
            return ""
        if str(p).startswith("/tmp/form_stage_"):
            return str(tmp_path / os.path.basename(p))
        return str(p) if str(p).startswith(str(tmp_path)) else ""

    def out_path(out, default, ext):
        if out == "DENY":
            return ""
        return str(out) if out else str(tmp_path / default)

    def nt_run(argv, cwd=None, timeout=None):
        calls.append((argv, cwd, timeout))
        if run:
            return run(argv)
        return {"ok": True, "rc": 0, "out": ""}

    h = types.SimpleNamespace(
        _nt5_out_path=out_path,
        _nt6_pdf_str=lambda v: "(%s)" % v,
        _nt6_shutil=Shutil(tk),
        _nt_in_roots=in_roots,
        _nt_run=nt_run,
        os=os,
        time=time,
        calls=calls,
        src=str(src),
    )
    return h


def test_bad_action(tmp_path):
    h = make_h(tmp_path)
    assert gama_nt6_pdf.nt6_pdf_forms(h, {"action": "zap"}) == {
        "ok": False, "err": "action must be list|fill|flatten"}


def test_path_not_allowed(tmp_path):
    h = make_h(tmp_path)
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": "/etc/passwd"})
    assert r["ok"] is False and r["code"] == 403
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": str(tmp_path / "missing.pdf")})
    assert r["code"] == 403


def test_pypdf_missing(tmp_path, monkeypatch):
    h = make_h(tmp_path)
    monkeypatch.setitem(sys.modules, "pypdf", None)
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src})
    assert r["ok"] is False and r["err"].startswith("pypdf is not installed")


def test_reader_error(tmp_path):
    h = make_h(tmp_path)
    FakeReader.raise_init = True
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src})
    assert r == {"ok": False, "err": "pdf_forms: bad pdf"}


def test_list_default_values(tmp_path):
    h = make_h(tmp_path)
    FakeReader.pages_n = 2
    FakeReader.fields = {
        "a": {"/V": b"bytes", "/FT": "/Tx"},
        "b": {"/V": 5, "/FT": "/Btn"},
        "c": {"/V": "s"},
        "d": {},
    }
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src})
    assert r["ok"] and r["path"] == h.src and r["pages"] == 2 and r["count"] == 4
    vals = {f["name"]: f for f in r["fields"]}
    assert vals["a"] == {"name": "a", "type": "/Tx", "value": "bytes"}
    assert vals["b"]["value"] == "5"
    assert vals["c"]["type"] == "" and vals["c"]["value"] == "s"
    assert vals["d"]["value"] is None


def test_get_fields_exception_is_empty(tmp_path):
    h = make_h(tmp_path)
    FakeReader.raise_fields = True
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "list"})
    assert r["ok"] and r["count"] == 0 and r["fields"] == []


def test_values_validation(tmp_path):
    h = make_h(tmp_path)
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": [1]})
    assert r["err"].startswith("values must be an object")
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill"})
    assert r["err"] == "values je obavezan za fill"


def test_out_denied_and_same_as_input(tmp_path):
    h = make_h(tmp_path)
    a = {"path": h.src, "action": "fill", "values": {"x": "1"}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, dict(a, out="DENY"))
    assert r == {"ok": False, "code": 403, "err": "out is not in allowed roots"}
    r = gama_nt6_pdf.nt6_pdf_forms(h, dict(a, out=h.src))
    assert r["err"] == "out ne smije biti isti kao original"


def test_pypdf_fill_no_pdftk(tmp_path):
    h = make_h(tmp_path)
    FakeReader.fields = {"name": {}, "city": {}}
    out = str(tmp_path / "o.pdf")
    r = gama_nt6_pdf.nt6_pdf_forms(h, {
        "path": h.src, "action": "fill", "out": out,
        "values": {"name": "Ana", "zzz": None, "n": 3}})
    assert r == {"ok": True, "path": h.src, "out": out, "fields": ["city", "name"], "count": 2,
                 "filled": 1, "unknown": ["n", "zzz"], "flattened": False, "via": "pypdf"}
    assert os.path.isfile(out)
    assert FakeWriter.updates == [{"name": "Ana"}]
    assert h.calls == []


def test_pypdf_default_out_name(tmp_path):
    h = make_h(tmp_path)
    FakeReader.fields = {"a": {}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": {"a": "1"}})
    assert os.path.basename(r["out"]).startswith("form_") and r["out"].endswith(".pdf")


def test_pypdf_write_failure(tmp_path):
    h = make_h(tmp_path)
    FakeReader.fields = {"a": {}}
    FakeWriter.raise_write = True
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": {"a": "1"},
                                       "out": str(tmp_path / "o.pdf")})
    assert r == {"ok": False, "err": "pdf_forms fill: disk"}


def test_pypdf_flatten_qpdf_success_and_rc3(tmp_path):
    out = str(tmp_path / "o.pdf")
    for res in ({"ok": True, "rc": 0}, {"ok": False, "rc": 3}):
        def run(argv, res=res):
            open(argv[-1], "wb").write(b"x")
            return res
        h = make_h(tmp_path, run=run)
        FakeReader.fields = {"a": {}}
        r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "flatten", "out": out})
        assert r["ok"] and r["flattened"] is True and r["via"] == "pypdf"
        argv, cwd, to = h.calls[0]
        assert argv[0] == "qpdf" and cwd == "/tmp" and to == 90 and argv[-1] == out
        os.unlink(out)


def test_pypdf_flatten_qpdf_failure(tmp_path):
    h = make_h(tmp_path, run=lambda argv: {"ok": False, "rc": 2, "out": "err"})
    FakeReader.fields = {"a": {}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "flatten",
                                       "out": str(tmp_path / "o.pdf")})
    assert r["ok"] is True and r["flattened"] is False


def test_pypdf_flatten_flag_on_fill(tmp_path):
    h = make_h(tmp_path, run=lambda argv: {"ok": True})
    FakeReader.fields = {"a": {}}
    gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "flatten": True,
                                   "values": {"a": "1"}, "out": str(tmp_path / "o.pdf")})
    assert len(h.calls) == 1


def _pdftk_run(argv):
    open(argv[argv.index("output") + 1], "wb").write(b"x")
    return {"ok": True, "rc": 0, "out": ""}


def test_pdftk_fill_success(tmp_path):
    h = make_h(tmp_path, tk="/usr/bin/pdftk", run=_pdftk_run)
    FakeReader.fields = {"a": {}, "b": {}}
    out = str(tmp_path / "o.pdf")
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "out": out,
                                       "values": {"a": "1", "q": "2"}})
    assert r == {"ok": True, "path": h.src, "out": out, "fields": ["a", "b"], "count": 2,
                 "filled": 1, "unknown": ["q"], "flattened": False, "via": "pdftk",
                 "fields_left": 2}
    argv, cwd, to = h.calls[0]
    assert argv[:3] == ["/usr/bin/pdftk", h.src, "fill_form"] and argv[-2:] == ["output", out]
    assert cwd == "/tmp" and to == 120
    assert not os.path.exists(argv[3])  # fdf cleaned up


def test_pdftk_flatten_detected(tmp_path):
    h = make_h(tmp_path, tk="/usr/bin/pdftk", run=_pdftk_run)
    FakeReader.fields = {}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "flatten",
                                       "out": str(tmp_path / "o.pdf")})
    assert r["flattened"] is True and r["fields_left"] == 0
    assert h.calls[0][0][-1] == "flatten"


def test_pdftk_not_flattened_with_annots(tmp_path):
    h = make_h(tmp_path, tk="/usr/bin/pdftk", run=_pdftk_run)
    FakeReader.fields = {}
    FakeReader.annots = 2
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "flatten",
                                       "out": str(tmp_path / "o.pdf")})
    assert r["flattened"] is False


def test_pdftk_no_output(tmp_path):
    h = make_h(tmp_path, tk="/usr/bin/pdftk",
               run=lambda argv: {"ok": False, "rc": 1, "out": "boom"})
    FakeReader.fields = {"a": {}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": {"a": "1"},
                                       "out": str(tmp_path / "o.pdf")})
    assert r == {"ok": False, "err": "pdftk did not produce output", "detail": "boom"}


def test_pdftk_run_raises_timeout(tmp_path):
    def run(argv):
        raise TimeoutError("timed out")
    h = make_h(tmp_path, tk="/usr/bin/pdftk", run=run)
    FakeReader.fields = {"a": {}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": {"a": "1"},
                                       "out": str(tmp_path / "o.pdf")})
    assert r == {"ok": False, "err": "pdf_forms pdftk: timed out"}


def test_pdftk_skipped_when_nothing_to_apply(tmp_path):
    h = make_h(tmp_path, tk="/usr/bin/pdftk")
    FakeReader.fields = {"a": {}}
    r = gama_nt6_pdf.nt6_pdf_forms(h, {"path": h.src, "action": "fill", "values": {"zz": "1"},
                                       "out": str(tmp_path / "o.pdf")})
    assert r["via"] == "pypdf" and r["filled"] == 0 and r["unknown"] == ["zz"]
    assert h.calls == []


def test_harness_wrapper_forwards(monkeypatch):
    gh = pytest.importorskip("gama_harness")
    seen = {}

    def fake(harness, args):
        seen["h"] = harness
        seen["a"] = args
        return {"ok": "sentinel"}

    monkeypatch.setattr(gh, "_nt6_pdf_forms_core", fake)
    assert gh._nt6_pdf_forms({"x": 1}) == {"ok": "sentinel"}
    assert seen["h"] is sys.modules[gh.__name__] and seen["a"] == {"x": 1}
