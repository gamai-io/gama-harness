"""Characterization tests for extracted gama_content_ok.content_ok + harness wrapper."""
import json
import os
import sys
import types
import zipfile

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from gama_content_ok import content_ok  # noqa: E402


@pytest.fixture
def h():
    return types.SimpleNamespace(json=json, os=os)


def _w(p, data, mode="w"):
    with open(p, mode) as f:
        f.write(data)
    return str(p)


# ---- missing / empty ----
@pytest.mark.parametrize("p", [None, "", "/nonexistent/zzz.txt"])
def test_missing(h, p):
    assert content_ok(h, p) == (False, "file does not exist or is empty")


def test_directory(h, tmp_path):
    assert content_ok(h, str(tmp_path)) == (False, "file does not exist or is empty")


def test_empty_file(h, tmp_path):
    p = _w(tmp_path / "a.json", "")
    assert content_ok(h, p) == (False, "file does not exist or is empty")


# ---- zip ----
def test_zip_valid(h, tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.txt", "hi")
        z.writestr("y.txt", "yo")
        z.writestr("dir/", "")
    assert content_ok(h, str(p)) == (True, "zip ok (2 fajlova)")


def test_zip_uppercase_ext(h, tmp_path):
    p = tmp_path / "A.ZIP"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.txt", "hi")
    assert content_ok(h, str(p)) == (True, "zip ok (1 fajlova)")


def test_zip_no_files(h, tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("dir/", "")
    assert content_ok(h, str(p)) == (False, "zip: nema nijednog fajla")


def test_zip_empty_archive(h, tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w"):
        pass
    ok, why = content_ok(h, str(p))
    assert ok is False and why == "zip: nema nijednog fajla"


def test_zip_invalid(h, tmp_path):
    p = _w(tmp_path / "a.zip", "not a zip")
    ok, why = content_ok(h, p)
    assert ok is False and why.startswith("zip: ")


def test_zip_corrupt_member(h, tmp_path, monkeypatch):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.txt", "hi")
    monkeypatch.setattr(zipfile.ZipFile, "testzip", lambda self: "x.txt")
    assert content_ok(h, str(p)) == (False, "zip: ostecen clan x.txt")


# ---- xlsx ----
class _WS:
    def __init__(self, rows):
        self.rows = rows

    def iter_rows(self, values_only=True):
        return iter(self.rows)


class _WB:
    def __init__(self, sheets):
        self.worksheets = [_WS(r) for r in sheets]
        self.sheetnames = ["s%d" % i for i in range(len(sheets))]
        self.closed = False

    def close(self):
        self.closed = True


def _fake_ox(monkeypatch, wb=None, exc=None):
    m = types.ModuleType("openpyxl")

    def load(path, data_only=False, read_only=False):
        assert data_only is True and read_only is True
        if exc:
            raise exc
        return wb

    m.load_workbook = load
    monkeypatch.setitem(sys.modules, "openpyxl", m)


def test_xlsx_no_openpyxl(h, tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "openpyxl", None)  # import raises ImportError
    p = _w(tmp_path / "a.xlsx", "x")
    assert content_ok(h, p) == (True, "xlsx (openpyxl nema; samo velicina)")


def test_xlsx_values(h, tmp_path, monkeypatch):
    wb = _WB([[(None, ""), (None, 5)], [(None, None)], [("a",)]])
    _fake_ox(monkeypatch, wb)
    p = _w(tmp_path / "a.xlsx", "x")
    assert content_ok(h, p) == (True, "xlsx ok (2/3 sheetova sa podacima)")
    assert wb.closed


def test_xlsx_zero_value_counts(h, tmp_path, monkeypatch):
    _fake_ox(monkeypatch, _WB([[(0,)]]))
    p = _w(tmp_path / "a.xlsx", "x")
    assert content_ok(h, p) == (True, "xlsx ok (1/1 sheetova sa podacima)")


def test_xlsx_all_empty(h, tmp_path, monkeypatch):
    _fake_ox(monkeypatch, _WB([[(None, "")], []]))
    p = _w(tmp_path / "a.xlsx", "x")
    assert content_ok(h, p) == (False, "xlsx: svi sheetovi prazni (nema vrijednosti)")


def test_xlsx_load_error(h, tmp_path, monkeypatch):
    _fake_ox(monkeypatch, exc=ValueError("bad " + "z" * 200))
    p = _w(tmp_path / "a.xlsx", "x")
    ok, why = content_ok(h, p)
    assert ok is False and why.startswith("xlsx: bad ") and len(why) == len("xlsx: ") + 80


# ---- docx ----
def _fake_docx(monkeypatch, paras=(), tables=(), exc=None):
    m = types.ModuleType("docx")

    def Document(path):
        if exc:
            raise exc
        return types.SimpleNamespace(
            paragraphs=[types.SimpleNamespace(text=t) for t in paras], tables=list(tables)
        )

    m.Document = Document
    monkeypatch.setitem(sys.modules, "docx", m)


def test_docx_no_lib(h, tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "docx", None)
    p = _w(tmp_path / "a.docx", "x")
    assert content_ok(h, p) == (True, "docx (python-docx nema; samo velicina)")


def test_docx_text(h, tmp_path, monkeypatch):
    _fake_docx(monkeypatch, paras=["hello", "  ", None, "x"])
    p = _w(tmp_path / "a.docx", "x")
    assert content_ok(h, p) == (True, "docx ok (2 paragrafa, 0 tabela)")


def test_docx_table_only(h, tmp_path, monkeypatch):
    _fake_docx(monkeypatch, paras=[" "], tables=[object()])
    p = _w(tmp_path / "a.docx", "x")
    assert content_ok(h, p) == (True, "docx ok (0 paragrafa, 1 tabela)")


def test_docx_empty(h, tmp_path, monkeypatch):
    _fake_docx(monkeypatch, paras=["", " "])
    p = _w(tmp_path / "a.docx", "x")
    assert content_ok(h, p) == (False, "docx: prazan dokument (nema teksta ni tabela)")


def test_docx_error(h, tmp_path, monkeypatch):
    _fake_docx(monkeypatch, exc=RuntimeError("boom"))
    p = _w(tmp_path / "a.docx", "x")
    assert content_ok(h, p) == (False, "docx: boom")


# ---- py / json ----
def test_py_good(h, tmp_path):
    p = _w(tmp_path / "a.py", "x = 1\n")
    assert content_ok(h, p) == (True, "py ok (sintaksa)")


def test_py_bad(h, tmp_path):
    p = _w(tmp_path / "a.py", "def (:\n")
    ok, why = content_ok(h, p)
    assert ok is False and why.startswith("py: ")


def test_json_good(h, tmp_path):
    p = _w(tmp_path / "a.json", '{"a": 1}')
    assert content_ok(h, p) == (True, "json ok")


def test_json_bad(h, tmp_path):
    p = _w(tmp_path / "a.json", "{nope")
    ok, why = content_ok(h, p)
    assert ok is False and why.startswith("json: ")


def test_json_uses_harness_json(tmp_path):
    calls = []
    fake = types.SimpleNamespace(load=lambda f: calls.append(1))
    hh = types.SimpleNamespace(json=fake, os=os)
    p = _w(tmp_path / "a.json", "garbage")
    assert content_ok(hh, p) == (True, "json ok")
    assert calls == [1]


# ---- other / exceptions ----
def test_other_ext(h, tmp_path):
    p = _w(tmp_path / "a.txt", "x")
    assert content_ok(h, p) == (True, "ok")


def test_outer_exception(tmp_path):
    class BadOS:
        class path:
            @staticmethod
            def isfile(p):
                raise OSError("disk " + "q" * 200)

    hh = types.SimpleNamespace(json=json, os=BadOS)
    ok, why = content_ok(hh, "a.txt")
    assert ok is False and why.startswith("disk ") and len(why) == 100


def test_result_shape(h, tmp_path):
    r = content_ok(h, _w(tmp_path / "a.txt", "x"))
    assert isinstance(r, tuple) and len(r) == 2
    assert isinstance(r[0], bool) and isinstance(r[1], str)


# ---- wrapper ----
def test_wrapper_forwarding(monkeypatch):
    import gama_content_ok
    import gama_harness as gh

    seen = {}

    def fake(harness, path):
        seen["a"] = (harness, path)
        return True, "fwd"

    monkeypatch.setattr(gh, "_content_ok_core", fake)
    assert gh._content_ok("/p") == (True, "fwd")
    assert seen["a"][0] is sys.modules[gh.__name__] and seen["a"][1] == "/p"
    assert gh._content_ok_core is not gama_content_ok.content_ok
