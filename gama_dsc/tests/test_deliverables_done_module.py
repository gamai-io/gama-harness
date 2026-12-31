"""Offline characterization tests for gama_deliverables_done.deliverables_done and harness wrapper g._deliverables_done."""
import os
import re
import types

import pytest

import gama_deliverables_done as dd
import gama_harness as g

_RE = re.compile(r"(?i)\.(py|pyw|json|js|md|txt|csv)")
_NODIR = "/nonexistent-dir-zz"


def _ns(**kw):
    d = {"_DELIV_EXT_RE": _RE, "os": os}
    d.update(kw)
    return types.SimpleNamespace(**d)


def _w(tool, path, ok=True):
    return {"tool": tool, "ok": ok, "args": {"path": str(path)}}


def _run(text, cwd=None, traj=None):
    return dd.deliverables_done(_ns(), text, cwd, traj)


@pytest.mark.parametrize("text", [None, "", "no extension words here", 0, [], {}])
def test_no_exts_false(text, tmp_path):
    (tmp_path / "a.py").write_text("x")
    assert _run(text, str(tmp_path), []) is False


def test_cwd_file_present(tmp_path):
    (tmp_path / "calc.py").write_text("x = 1")
    assert _run("write calc.py", str(tmp_path)) is True


def test_cwd_missing_ext(tmp_path):
    (tmp_path / "calc.py").write_text("x = 1")
    assert _run("write calc.py and notes.txt", str(tmp_path)) is False


def test_empty_file_not_ok(tmp_path):
    (tmp_path / "calc.py").write_text("")
    assert _run("calc.py", str(tmp_path)) is False


def test_md_needs_200_bytes(tmp_path):
    p = tmp_path / "REPORT.md"
    p.write_text("a" * 199)
    assert _run("REPORT.md", str(tmp_path)) is False
    p.write_text("a" * 200)
    assert _run("REPORT.md", str(tmp_path)) is True


def test_extension_case_insensitive(tmp_path):
    (tmp_path / "CALC.PY").write_text("x")
    assert _run("make CALC.Py", str(tmp_path)) is True


def test_hidden_files_skipped(tmp_path):
    (tmp_path / ".hidden.py").write_text("x")
    assert _run("a.py", str(tmp_path)) is False


def test_dir_named_like_file_ignored(tmp_path):
    (tmp_path / "d.py").mkdir()
    assert _run("a.py", str(tmp_path)) is False


def test_cwd_not_dir_or_missing(tmp_path):
    f = tmp_path / "f.py"
    f.write_text("x")
    assert _run("a.py", str(f)) is False
    assert _run("a.py", str(tmp_path / "nope")) is False


def test_traj_write_counts_without_cwd(tmp_path):
    p = tmp_path / "out.csv"
    p.write_text("a,b")
    assert _run("out.csv", None, [_w("fs_write", p)]) is True


@pytest.mark.parametrize("tool", ["fs_write", "fs_edit", "file_put", "write_file", "multi_file_edit", "apply_patch"])
def test_traj_tools(tool, tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}")
    assert _run("x.json", _NODIR, [_w(tool, p)]) is True


def test_traj_not_ok_or_other_tool(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}")
    assert _run("x.json", _NODIR, [_w("fs_write", p, ok=False)]) is False
    assert _run("x.json", _NODIR, [_w("fs_read", p)]) is False


def test_traj_junk_entries(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}")
    traj = [None, "str", 3, [], {"ok": True},
            {"tool": "fs_write", "ok": True, "args": None},
            {"tool": "fs_write", "ok": True, "args": {"path": ""}},
            _w("fs_write", p)]
    assert _run("x.json", _NODIR, traj) is True


def test_traj_missing_file_not_counted(tmp_path):
    assert _run("x.json", _NODIR, [_w("fs_write", tmp_path / "gone.json")]) is False


def test_cwd_inferred_from_single_traj_dir(tmp_path):
    (tmp_path / "other.txt").write_text("hi")
    p = tmp_path / "a.py"
    p.write_text("x")
    assert _run("a.py and other.txt", "", [_w("fs_write", p)]) is True


def test_cwd_not_inferred_with_multiple_dirs(tmp_path):
    d1, d2 = tmp_path / "1", tmp_path / "2"
    d1.mkdir()
    d2.mkdir()
    (d1 / "a.py").write_text("x")
    (d2 / "b.py").write_text("x")
    (d1 / "c.txt").write_text("x")
    traj = [_w("fs_write", d1 / "a.py"), _w("fs_write", d2 / "b.py")]
    assert _run("a.py c.txt", None, traj) is False


def test_infer_ignores_file_put(tmp_path):
    (tmp_path / "other.txt").write_text("hi")
    p = tmp_path / "a.py"
    p.write_text("x")
    assert _run("a.py other.txt", None, [_w("file_put", p)]) is False


def test_traj_none_and_empty(tmp_path):
    (tmp_path / "a.py").write_text("x")
    assert _run("a.py", str(tmp_path), None) is True
    assert _run("a.py", None, None) is False
    assert _run("a.py", None, []) is False


def test_isfile_error_swallowed(tmp_path):
    def boom(p):
        raise OSError("boom")

    class BadOS:
        path = types.SimpleNamespace(
            isfile=boom, isdir=lambda p: True, splitext=os.path.splitext,
            dirname=os.path.dirname, join=os.path.join, getsize=os.path.getsize)
        listdir = staticmethod(lambda p: ["a.py"])

    assert dd.deliverables_done(_ns(os=BadOS), "a.py", str(tmp_path), None) is False


def test_listdir_error_swallowed(tmp_path):
    p = tmp_path / "a.py"
    p.write_text("x")

    class BadOS:
        path = os.path

        @staticmethod
        def listdir(q):
            raise OSError("no")

    ns = _ns(os=BadOS)
    assert dd.deliverables_done(ns, "a.py", str(tmp_path), [_w("fs_write", p)]) is True
    assert dd.deliverables_done(ns, "a.py", str(tmp_path), None) is False


def test_outer_exception_returns_false():
    class Boom:
        def finditer(self, s):
            raise RuntimeError("x")

    assert dd.deliverables_done(_ns(_DELIV_EXT_RE=Boom()), "a.py", None, None) is False


def test_missing_harness_attr_raises():
    with pytest.raises(AttributeError):
        dd.deliverables_done(types.SimpleNamespace(), "a.py", None, None)


def test_returns_bool(tmp_path):
    assert isinstance(_run("a.py", str(tmp_path)), bool)


def test_wrapper_forwards(monkeypatch):
    seen = {}

    def fake(h, text, cwd, traj):
        seen["a"] = (h, text, cwd, traj)
        return "sentinel"

    monkeypatch.setattr(g, "_deliverables_done_core", fake)
    assert g._deliverables_done("t", "c", ["j"]) == "sentinel"
    assert seen["a"][0] is g and seen["a"][1:] == ("t", "c", ["j"])


def test_wrapper_live(tmp_path):
    (tmp_path / "calc.py").write_text("x")
    assert g._deliverables_done("make calc.py", str(tmp_path), []) is True
    assert g._deliverables_done("make calc.py and r.md", str(tmp_path), []) is False
    assert g._deliverables_done("", str(tmp_path), None) is False
