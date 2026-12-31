"""Offline characterization tests for gama_inspect_tools.inspect_file and harness wrapper g._inspect_file."""
import json
import subprocess
import types

import pytest

import gama_inspect_tools as git_
import gama_harness as g


def _ns(ok=True, deny=False, sub=None, json_mod=json):
    return types.SimpleNamespace(
        _fs_ok=(lambda p: ok),
        _fs_deny_name=(lambda p: deny),
        json=json_mod,
        subprocess=sub or subprocess,
    )


def _write(tmp_path, name, content, mode="w"):
    p = tmp_path / name
    p.write_text(content) if mode == "w" else p.write_bytes(content)
    return str(p)


# ---- args variants ----

@pytest.mark.parametrize("args", [None, [], "x", 5, {}, {"path": ""}, {"file": None}, {"path": "   "}])
def test_missing_or_nondict_args(args):
    r = git_.inspect_file(_ns(), args)
    assert r["ok"] is False
    assert "does not exist" in r["err"]


def test_nonexistent_file():
    r = git_.inspect_file(_ns(), {"path": "/nonexistent/zzz.txt"})
    assert r == {"ok": False, "err": "inspect_file: file does not exist: /nonexistent/zzz.txt"}


def test_directory_is_not_file(tmp_path):
    r = git_.inspect_file(_ns(), {"path": str(tmp_path)})
    assert r["ok"] is False and "does not exist" in r["err"]


def test_long_path_error_truncated():
    r = git_.inspect_file(_ns(), {"path": "/nope/" + "a" * 500})
    assert len(r["err"]) < 260


def test_unknown_keys_ignored(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    r = git_.inspect_file(_ns(), {"path": p, "bogus": 1})
    assert r["ok"] is True and "hello" in r["say"]


def test_file_key_used_and_path_preferred(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    q = _write(tmp_path, "b.txt", "other")
    assert git_.inspect_file(_ns(), {"file": p})["path"] == p
    assert git_.inspect_file(_ns(), {"path": p, "file": q})["path"] == p


def test_path_stripped(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    r = git_.inspect_file(_ns(), {"path": "  " + p + "\n"})
    assert r["ok"] and r["path"] == p


# ---- deny / fs checks ----

def test_fs_ok_false(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    r = git_.inspect_file(_ns(ok=False), {"path": p})
    assert r["ok"] is False and "path not allowed" in r["err"]


def test_denied_name(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    r = git_.inspect_file(_ns(deny=True), {"path": p})
    assert r == {"ok": False, "err": "inspect_file: secret path is blocked"}


def test_fs_check_exception_is_swallowed(tmp_path):
    p = _write(tmp_path, "a.txt", "hello")
    ns = _ns()

    def boom(_p):
        raise RuntimeError("x")
    ns._fs_ok = boom
    r = git_.inspect_file(ns, {"path": p})
    assert r["ok"] is True


# ---- text / csv / json ----

def test_text_shape_and_truncation(tmp_path):
    p = _write(tmp_path, "a.txt", "x" * 100)
    r = git_.inspect_file(_ns(), {"path": p, "max_chars": 10})
    assert r["ok"]
    assert r["meta"]["chars"] == 10 and r["meta"]["kind"] == "txt" and r["meta"]["bytes"] == 100
    assert r["say"] == "## text\n" + "x" * 10


def test_max_chars_total_truncation(tmp_path):
    p = _write(tmp_path, "a.txt", "y" * 500)
    r = git_.inspect_file(_ns(), {"path": p, "max_chars_total": 50})
    assert len(r["say"]) == 50


def test_unknown_ext_large_file_default_cap(tmp_path):
    p = _write(tmp_path, "big.bin", "z" * 30000)
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["meta"]["chars"] == 8000 and r["meta"]["bytes"] == 30000


def test_csv(tmp_path):
    p = _write(tmp_path, "a.csv", "a,b,c\n1,2,3\n4,5,6\n7,8,9\n")
    r = git_.inspect_file(_ns(), {"path": p, "max_rows": 2})
    assert r["meta"]["rows"] == 4 and r["meta"]["cols"] == 3
    assert r["say"].splitlines() == ["## csv (4 rows x 3 cols)", "a | b | c", "1 | 2 | 3"]


def test_tsv(tmp_path):
    p = _write(tmp_path, "a.tsv", "a\tb\n1\t2\n")
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["meta"]["cols"] == 2 and "a | b" in r["say"]


def test_empty_csv(tmp_path):
    p = _write(tmp_path, "e.csv", "")
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] and r["meta"]["rows"] == 0 and r["meta"]["cols"] == 0


def test_json_dict(tmp_path):
    p = _write(tmp_path, "a.json", json.dumps({"k1": 1, "k2": "é"}))
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["meta"]["keys"] == ["k1", "k2"]
    assert r["say"].startswith("## json\n") and "é" in r["say"]


def test_json_list_and_truncation(tmp_path):
    p = _write(tmp_path, "a.json", json.dumps(list(range(1000))))
    r = git_.inspect_file(_ns(), {"path": p, "max_chars": 20})
    assert r["meta"]["len"] == 1000
    assert r["say"] == "## json\n" + json.dumps(list(range(1000)))[:20]


def test_json_scalar_no_extra_meta(tmp_path):
    p = _write(tmp_path, "a.json", "5")
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] and "keys" not in r["meta"] and "len" not in r["meta"]


def test_invalid_json_error(tmp_path):
    p = _write(tmp_path, "bad.json", "{not json")
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] is False and r["err"].startswith("inspect_file: ")
    assert len(r["err"]) <= len("inspect_file: ") + 200


def test_json_module_failure_propagates_as_err(tmp_path):
    p = _write(tmp_path, "a.json", "{}")

    class BadJson:
        def load(self, f):
            raise ValueError("boom-load")
    r = git_.inspect_file(_ns(json_mod=BadJson()), {"path": p})
    assert r == {"ok": False, "err": "inspect_file: boom-load"}


def test_bad_max_rows_gives_error(tmp_path):
    p = _write(tmp_path, "a.txt", "hi")
    r = git_.inspect_file(_ns(), {"path": p, "max_rows": "abc"})
    assert r["ok"] is False and "inspect_file:" in r["err"]


# ---- pdf / subprocess ----

class _Sub:
    def __init__(self, stdout=None, exc=None):
        self.stdout, self.exc, self.calls = stdout, exc, []

    def run(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if self.exc:
            raise self.exc
        return types.SimpleNamespace(stdout=self.stdout)


def test_pdf_pdftotext_success(tmp_path):
    p = _write(tmp_path, "a.pdf", b"%PDF-fake", mode="wb")
    sub = _Sub(stdout="hello pdf text")
    r = git_.inspect_file(_ns(sub=sub), {"path": p})
    assert r["ok"] and r["meta"]["chars"] == 14 and r["meta"]["kind"] == "pdf"
    assert r["say"] == "## pdf text (14 chars)\nhello pdf text"
    cmd, kw = sub.calls[0]
    assert cmd == ["pdftotext", "-layout", p, "-"]
    assert kw["timeout"] == 60 and kw["capture_output"] and kw["text"]


def test_pdf_truncation(tmp_path):
    p = _write(tmp_path, "a.pdf", b"%PDF-fake", mode="wb")
    r = git_.inspect_file(_ns(sub=_Sub(stdout="a" * 500)), {"path": p, "max_chars": 7})
    assert r["meta"]["chars"] == 500
    assert r["say"].endswith("\n" + "a" * 7)


@pytest.mark.parametrize("exc", [subprocess.TimeoutExpired("pdftotext", 60), FileNotFoundError("nope"), OSError("x")])
def test_pdf_subprocess_errors_fall_back_to_pypdf_error(tmp_path, exc):
    p = _write(tmp_path, "a.pdf", b"not a real pdf", mode="wb")
    r = git_.inspect_file(_ns(sub=_Sub(exc=exc)), {"path": p})
    # fallback (pypdf missing or failing on invalid pdf) -> structured error with meta
    assert r["ok"] is False
    assert r["err"].startswith("pdf: ")
    assert r["meta"]["kind"] == "pdf"


def test_pdf_empty_stdout_falls_back(tmp_path):
    p = _write(tmp_path, "a.pdf", b"garbage", mode="wb")
    r = git_.inspect_file(_ns(sub=_Sub(stdout="   ")), {"path": p})
    assert r["ok"] is False and r["err"].startswith("pdf: ")


# ---- office formats with invalid content ----

@pytest.mark.parametrize("name", ["a.xlsx", "a.docx"])
def test_invalid_office_files_return_error(tmp_path, name):
    p = _write(tmp_path, name, b"not a zip", mode="wb")
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] is False and r["err"].startswith("inspect_file: ")


def test_xlsx_roundtrip_if_openpyxl(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "S1"
    ws.append(["h1", "h2"])
    for i in range(1, 5):
        ws.append([i, i * 2])
    p = str(tmp_path / "a.xlsx")
    wb.save(p)
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] and r["meta"]["sheets"] == ["S1"]
    assert "### sheet: S1" in r["say"]
    assert "[stats] col 1: n=4 sum=10.0000 min=1.0000 max=4.0000" in r["say"]
    assert "[stats] col 2: n=4 sum=20.0000" in r["say"]


def test_docx_roundtrip_if_python_docx(tmp_path):
    docx = pytest.importorskip("docx")
    d = docx.Document()
    d.add_paragraph("first para")
    t = d.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "c1"
    t.rows[0].cells[1].text = "c2"
    p = str(tmp_path / "a.docx")
    d.save(p)
    r = git_.inspect_file(_ns(), {"path": p})
    assert r["ok"] and r["meta"]["paragraphs"] == 1 and r["meta"]["tables"] == 1
    assert "first para" in r["say"] and "c1 | c2" in r["say"]


# ---- harness wrapper ----

def test_wrapper_delegates_with_harness_module(monkeypatch):
    seen = {}

    def fake(h, a):
        seen["h"], seen["a"] = h, a
        return {"ok": "sentinel"}
    monkeypatch.setattr(g, "_inspect_file_core", fake)
    args = {"path": "x"}
    assert g._inspect_file(args) == {"ok": "sentinel"}
    assert seen["h"] is g and seen["a"] is args


def test_wrapper_real_path(tmp_path, monkeypatch):
    p = _write(tmp_path, "w.txt", "wrapped")
    monkeypatch.setattr(g, "_fs_ok", lambda path: True)
    monkeypatch.setattr(g, "_fs_deny_name", lambda path: False)
    r = g._inspect_file({"path": p})
    assert r["ok"] and "wrapped" in r["say"]


def test_wrapper_honors_harness_deny(tmp_path, monkeypatch):
    p = _write(tmp_path, "w.txt", "wrapped")
    monkeypatch.setattr(g, "_fs_deny_name", lambda path: True)
    monkeypatch.setattr(g, "_fs_ok", lambda path: True)
    assert g._inspect_file({"path": p})["err"] == "inspect_file: secret path is blocked"


def test_wrapper_missing_file():
    assert g._inspect_file(None)["ok"] is False
