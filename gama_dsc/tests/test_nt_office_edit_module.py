"""Offline characterization tests for gama_nt_office_edit.nt_office_edit and harness wrapper g._nt_office_edit."""
import os
import re
import sys
import time
import types

import pytest

import gama_nt_office_edit as m
import gama_harness as g


class _Bridge:
    def __init__(self, fail=False):
        self.clears = 0
        self.fail = fail

    def cache_clear(self):
        self.clears += 1
        if self.fail:
            raise RuntimeError("boom")


def _ns(root, bridge=None):
    root = str(root)

    def in_roots(p):
        if not p:
            return ""
        rp = os.path.realpath(p)
        return rp if rp.startswith(os.path.realpath(root)) else ""

    return types.SimpleNamespace(
        _mcp_bridge=bridge or _Bridge(),
        _nt_cell_val=lambda v: "CV(%s)" % v if isinstance(v, str) else v,
        _nt_in_roots=in_roots,
        _re=re,
        os=os,
        time=time,
    )


# ---- fake docx / openpyxl ----
class _Par:
    def __init__(self, text):
        self.text = text


class _Cell:
    def __init__(self, text):
        self.text = text


class _Row:
    def __init__(self, cells):
        self.cells = cells


class _Tbl:
    def __init__(self, rows):
        self.rows = rows


class _FakeDoc:
    last = None
    save_exc = None

    def __init__(self, path):
        self.path = path
        self.paragraphs = [_Par("hello world"), _Par("other")]
        self.tables = [_Tbl([_Row([_Cell("hello cell")])])]
        _FakeDoc.last = self

    def add_paragraph(self, t):
        self.paragraphs.append(_Par(t))

    def save(self, p):
        if _FakeDoc.save_exc:
            with open(p, "wb") as f:
                f.write(b"CORRUPT")
            raise _FakeDoc.save_exc
        with open(p, "wb") as f:
            f.write(b"DOCX-SAVED")


class _WS:
    def __init__(self, title):
        self.title = title
        self.cells = {}
        self.rows = []

    def __setitem__(self, k, v):
        self.cells[k] = types.SimpleNamespace(value=v)

    def __getitem__(self, k):
        return self.cells[k]

    def append(self, vals):
        self.rows.append(vals)

    @property
    def max_row(self):
        return len(self.rows)


class _WB:
    last = None

    def __init__(self, path):
        self.sheetnames = ["S1", "S2"]
        self.sheets = {n: _WS(n) for n in self.sheetnames}
        self.active = self.sheets["S1"]
        _WB.last = self

    def __getitem__(self, n):
        return self.sheets[n]

    def save(self, p):
        with open(p, "wb") as f:
            f.write(b"XLSX-SAVED")


@pytest.fixture
def fakes(monkeypatch):
    _FakeDoc.save_exc = None
    monkeypatch.setitem(sys.modules, "docx", types.SimpleNamespace(Document=_FakeDoc))
    monkeypatch.setitem(sys.modules, "openpyxl", types.SimpleNamespace(load_workbook=_WB))


def _file(tmp_path, name, data=b"ORIG"):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


# ---- validation ----
def test_bad_action(tmp_path):
    r = m.nt_office_edit(_ns(tmp_path), {"action": "nope", "path": "x"})
    assert r == {"ok": False, "err": "action must be docx_append|docx_replace|xlsx_set|xlsx_append"}


def test_missing_action_and_args(tmp_path):
    assert m.nt_office_edit(_ns(tmp_path), {})["ok"] is False


def test_non_dict_args_raises(tmp_path):
    with pytest.raises(AttributeError):
        m.nt_office_edit(_ns(tmp_path), None)
    with pytest.raises(AttributeError):
        m.nt_office_edit(_ns(tmp_path), "str")


def test_path_outside_roots(tmp_path):
    r = m.nt_office_edit(_ns(tmp_path / "root"), {"action": "docx_append", "path": "/etc/x.docx"})
    assert r["ok"] is False and r["code"] == 403
    assert r["err"] == "path is not in allowed roots: /etc/x.docx"


def test_empty_path_403(tmp_path):
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set"})
    assert r["code"] == 403


def test_file_missing(tmp_path):
    p = str(tmp_path / "no.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p})
    assert r["ok"] is False and r["err"].startswith("file does not exist: ")


def test_action_case_insensitive(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": " DOCX_APPEND ", "path": p, "text": "x"})
    assert r["ok"] is True and r["action"] == "docx_append"


def test_ext_mismatch_docx(tmp_path):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p})
    assert r == {"ok": False, "err": "docx akcija trazi .docx (imam .xlsx)"}


def test_ext_mismatch_xlsx(tmp_path):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p})
    assert r == {"ok": False, "err": "xlsx akcija trazi .xlsx/.xlsm (imam .docx)"}


def test_xlsm_allowed(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsm")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "A1", "text": "v"})
    assert r["ok"] is True


def test_backup_failure(tmp_path, monkeypatch):
    import shutil
    p = _file(tmp_path, "a.docx")

    def bad(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(shutil, "copy2", bad)
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p})
    assert r == {"ok": False, "err": "backup: disk full"}


# ---- docx_append ----
def test_docx_append_empty_text(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p, "text": "  "})
    assert r == {"ok": False, "err": "text je obavezan za docx_append"}


def test_docx_append_ok(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    b = _Bridge()
    r = m.nt_office_edit(_ns(tmp_path, b), {"action": "docx_append", "path": p, "text": "l1\nl2\nl3"})
    assert r["ok"] is True
    assert r["detail"] == {"paragraphs_added": 3}
    assert r["path"] == os.path.realpath(p)
    assert r["bytes"] == len(b"DOCX-SAVED")
    import hashlib
    assert r["sha256"] == hashlib.sha256(b"DOCX-SAVED").hexdigest()
    assert r["url"] == "/download?path=%s" % r["path"]
    assert re.search(r"\.bak_office_\d{6}$", r["backup"])
    with open(r["backup"], "rb") as f:
        assert f.read() == b"ORIG"
    assert b.clears == 1


def test_cache_clear_failure_ignored(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path, _Bridge(fail=True)), {"action": "docx_append", "path": p, "text": "x"})
    assert r["ok"] is True


def test_save_failure_restores(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    _FakeDoc.save_exc = RuntimeError("cannot save")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p, "text": "x"})
    assert r["ok"] is False and r["restored"] is True
    assert r["err"] == "office_edit: cannot save"
    assert open(p, "rb").read() == b"ORIG"
    assert os.path.exists(r["backup"])


def test_library_missing_restores(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "docx", None)
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_append", "path": p, "text": "x"})
    assert r["ok"] is False and r["restored"] is True
    assert r["err"].startswith("office_edit: ")


# ---- docx_replace ----
def test_docx_replace_requires_old(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_replace", "path": p})
    assert r == {"ok": False, "err": "old je obavezan za docx_replace"}


def test_docx_replace_not_found(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_replace", "path": p, "old": "zzz"})
    assert r["ok"] is False and r["err"] == "old text not found (nothing changed)"
    assert r["path"] == os.path.realpath(p) and "backup" in r
    assert open(p, "rb").read() == b"ORIG"


def test_docx_replace_ok_paragraphs_and_tables(tmp_path, fakes):
    p = _file(tmp_path, "a.docx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "docx_replace", "path": p, "old": "hello", "new": "bye"})
    assert r["ok"] is True and r["detail"] == {"replacements": 2}
    assert _FakeDoc.last.paragraphs[0].text == "bye world"
    assert _FakeDoc.last.tables[0].rows[0].cells[0].text == "bye cell"


# ---- xlsx_set ----
@pytest.mark.parametrize("cell", ["", "1A", "A0", "AAAA1", "A12345678", "A-1"])
def test_xlsx_set_bad_cell(tmp_path, fakes, cell):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": cell})
    assert r["ok"] is False and r["err"].startswith("cell must be e.g. B2")


def test_xlsx_set_ok_default_sheet(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "b2", "text": "val"})
    assert r["ok"] is True
    assert r["detail"] == {"sheet": "S1", "cell": "B2", "value": "CV(val)"}


def test_xlsx_set_new_fallback_and_sheet(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "C3", "new": 5, "sheet": "S2"})
    assert r["detail"] == {"sheet": "S2", "cell": "C3", "value": 5}


def test_xlsx_set_text_none_vs_empty(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "A1", "text": "", "new": "n"})
    assert r["detail"]["value"] == "CV()"


def test_xlsx_set_unknown_sheet(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "A1", "sheet": "Nope"})
    assert r["ok"] is False
    assert r["err"] == "sheet does not exist: Nope (have ['S1', 'S2'])"


# ---- xlsx_append ----
def test_xlsx_append_requires_row(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    for a in ({}, {"row": []}, {"row": 5}, {"text": ""}):
        r = m.nt_office_edit(_ns(tmp_path), dict(a, action="xlsx_append", path=p))
        assert r["ok"] is False and r["err"].startswith("row (list)")


def test_xlsx_append_list(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_append", "path": p, "row": ["a", 2]})
    assert r["detail"] == {"sheet": "S1", "row": ["CV(a)", 2], "row_n": 1}


def test_xlsx_append_pipe_semicolon_comma(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_append", "path": p, "text": "a | b;c"})
    assert r["detail"]["row"] == ["CV(a)", "CV(b)", "CV(c)"]
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_append", "path": p, "text": "x, y"})
    assert r["detail"]["row"] == ["CV(x)", "CV(y)"]


def test_xlsx_append_unknown_sheet(tmp_path, fakes):
    p = _file(tmp_path, "a.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_append", "path": p, "row": ["a"], "sheet": "Q"})
    assert r["err"].startswith("sheet does not exist: Q")


# ---- real-library smoke ----
def test_real_xlsx_roundtrip(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.save(str(tmp_path / "r.xlsx"))
    p = str(tmp_path / "r.xlsx")
    r = m.nt_office_edit(_ns(tmp_path), {"action": "xlsx_set", "path": p, "cell": "A1", "text": "hi"})
    assert r["ok"] is True and r["detail"]["value"] == "CV(hi)"
    assert r["bytes"] > 0 and len(r["sha256"]) == 64


# ---- wrapper ----
def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, args):
        seen["h"], seen["args"] = h, args
        return {"ok": "fwd"}

    monkeypatch.setattr(g, "_nt_office_edit_core", fake)
    a = {"action": "x"}
    assert g._nt_office_edit(a) == {"ok": "fwd"}
    assert seen["h"] is sys.modules[g.__name__] and seen["args"] is a


def test_wrapper_core_is_module_fn():
    assert g._nt_office_edit_core is m.nt_office_edit
