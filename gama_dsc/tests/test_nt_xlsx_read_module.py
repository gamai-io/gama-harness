"""Offline characterization tests for gama_nt_xlsx_read and its harness wrapper."""

import os
import pytest

import gama_harness as g
import gama_nt_xlsx_read as mod


class FakeHarness:
    """The extracted module's complete preamble dependency surface."""

    def __init__(self, root, allowed=True):
        self.root = root
        self.allowed = allowed
        self.calls = []
        self.os = os

    def _nt_in_roots(self, path):
        self.calls.append(path)
        if not self.allowed:
            return None
        resolved = os.path.realpath(path)
        return resolved if resolved.startswith(str(self.root) + os.sep) else None


@pytest.fixture
def harness(tmp_path):
    root = tmp_path / "allowed"
    root.mkdir()
    return FakeHarness(root)


def make_book(path, rows=3, columns=2):
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Data"
    for column in range(1, columns + 1):
        sheet.cell(1, column, "c%d" % column)
    for row in range(2, rows + 1):
        for column in range(1, columns + 1):
            sheet.cell(row, column, row * 10 + column)
    book.save(path)


def test_args_dict_empty_and_path_variants(harness):
    for args in ({}, {"path": None}, {"path": ""}, {"path": "   "}):
        result = mod.nt_xlsx_read(harness, args)
        assert result == {
            "ok": False,
            "code": 403,
            "err": "XLSX not allowed or does not exist: ",
        }
    assert harness.calls == ["", "", "", ""]


@pytest.mark.parametrize("args", [None, "book.xlsx", []])
def test_non_mapping_args_raise_attribute_error(harness, args):
    with pytest.raises(AttributeError):
        mod.nt_xlsx_read(harness, args)


def test_path_is_stripped_and_root_allow_deny_missing(harness, tmp_path):
    book = harness.root / "book.xlsx"
    book.write_bytes(b"not parsed because the fake call below denies it")
    result = mod.nt_xlsx_read(harness, {"path": "  %s  " % book})
    assert result["ok"] is False and result["err"].startswith("openpyxl:")
    assert harness.calls[-1] == str(book)

    denied = FakeHarness(harness.root, allowed=False)
    result = mod.nt_xlsx_read(denied, {"path": str(book)})
    assert result == {
        "ok": False,
        "code": 403,
        "err": "XLSX not allowed or does not exist: %s" % book,
    }

    missing = harness.root / "missing.xlsx"
    result = mod.nt_xlsx_read(harness, {"path": str(missing)})
    assert result == {
        "ok": False,
        "code": 404,
        "err": "XLSX not allowed or does not exist: %s" % missing,
    }


def test_directory_is_missing_file_404(harness):
    directory = harness.root / "directory"
    directory.mkdir()
    result = mod.nt_xlsx_read(harness, {"path": str(directory)})
    assert result["ok"] is False and result["code"] == 404


def test_xlsx_success_shape_values_and_json_safe_cells(harness):
    path = harness.root / "data.xlsx"
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Data"
    sheet.append(["name", "number", "flag", "blank"])
    sheet.append(["alpha", 7, True, None])
    sheet.append(["beta", 2.5, False, None])
    book.save(path)

    result = mod.nt_xlsx_read(harness, {"path": str(path)})
    assert result == {
        "ok": True,
        "path": str(path),
        "sheet": "Data",
        "sheets": ["Data"],
        "header": ["name", "number", "flag", "blank"],
        "rows": [["alpha", 7, True, ""], ["beta", 2.5, False, ""]],
        "count": 2,
        "truncated": False,
    }


@pytest.mark.parametrize("value,expected", [(None, ""), (1, 1), (2.5, 2.5), (True, True), ("x", "x")])
def test_supported_cell_values_are_preserved(harness, tmp_path, value, expected):
    path = harness.root / "values.xlsx"
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["value"])
    sheet.append([value])
    book.save(path)
    assert mod.nt_xlsx_read(harness, {"path": str(path)})["rows"] == [[expected]]


def test_sheet_selection_and_missing_sheet_shape(harness):
    path = harness.root / "sheets.xlsx"
    make_book(path)
    openpyxl = pytest.importorskip("openpyxl")
    book = openpyxl.load_workbook(path)
    book.create_sheet("Other")
    book.save(path)

    result = mod.nt_xlsx_read(harness, {"path": str(path), "sheet": "Other"})
    assert result["ok"] is True and result["sheet"] == "Other"
    assert result["header"] == [] and result["rows"] == []

    result = mod.nt_xlsx_read(harness, {"path": str(path), "sheet": "Nope"})
    assert result == {
        "ok": False,
        "err": "no sheet 'Nope' (available: Data, Other)",
    }


@pytest.mark.parametrize(
    "max_rows,expected_count,expected_truncated",
    [(None, 3, False), (0, 3, False), (-5, 1, True), ("bad", 3, False), (1, 1, True), (2, 2, True), (999999, 3, False)],
)
def test_row_limit_clamp_and_inclusive_boundary(harness, max_rows, expected_count, expected_truncated):
    path = harness.root / "rows.xlsx"
    make_book(path, rows=4, columns=2)
    result = mod.nt_xlsx_read(harness, {"path": str(path), "max_rows": max_rows})
    assert result["count"] == expected_count
    assert result["truncated"] is expected_truncated


def test_columns_are_not_truncated(harness):
    path = harness.root / "wide.xlsx"
    make_book(path, rows=2, columns=205)
    result = mod.nt_xlsx_read(harness, {"path": str(path)})
    assert len(result["header"]) == 205 and len(result["rows"][0]) == 205
    assert result["header"][-1] == "c205"


@pytest.mark.parametrize("suffix,contents", [(".csv", b"a,b\n1,2\n"), (".zip", b"PK\x03\x04not-a-zip")])
def test_csv_and_corrupt_zip_are_parse_errors(harness, suffix, contents):
    path = harness.root / ("bad" + suffix)
    path.write_bytes(contents)
    result = mod.nt_xlsx_read(harness, {"path": str(path)})
    assert result["ok"] is False
    assert result["err"].startswith("openpyxl:")
    assert len(result["err"]) <= len("openpyxl: ") + 200


def test_openpyxl_import_error_is_returned(harness, monkeypatch):
    path = harness.root / "book.xlsx"
    path.write_bytes(b"placeholder")
    real_import = __import__

    def fail_openpyxl(name, *args, **kwargs):
        if name == "openpyxl":
            raise ImportError("missing openpyxl")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", fail_openpyxl)
    result = mod.nt_xlsx_read(harness, {"path": str(path)})
    assert result == {"ok": False, "err": "openpyxl: missing openpyxl"}


def test_wrapper_forwards_live_harness_and_args(monkeypatch):
    seen = []

    def fake(core_harness, args):
        seen.append((core_harness, args))
        return {"sentinel": True}

    monkeypatch.setattr(g, "_nt_xlsx_read_core", fake)
    args = {"path": "unused.xlsx", "max_rows": 4}
    assert g._nt_xlsx_read(args) == {"sentinel": True}
    assert seen == [(g, args)]
