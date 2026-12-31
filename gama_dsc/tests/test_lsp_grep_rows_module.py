"""Offline characterization tests for gama_lsp_grep_rows and its harness wrapper."""
import builtins
import os
import re
import types

import gama_harness as g
import gama_lsp_grep_rows as m


EXTS = (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java",
        ".c", ".cpp", ".h", ".php", ".rb", ".sh")


def make_harness(project, maxfiles=100, skip=("node_modules", ".git"), **over):
    calls = {"ret_path": []}

    def ret_path(path):
        calls["ret_path"].append(path)
        return "R:" + os.path.relpath(path, project)

    ns = dict(
        _LSP_FB_MAXFILES=maxfiles,
        _LSP_FB_SKIP=set(skip),
        _LSP_PROJ=str(project),
        _lsp_ret_path=ret_path,
        _re=re,
        os=os,
    )
    ns.update(over)
    h = types.SimpleNamespace(**ns)
    h.calls = calls
    return h


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_symbol_is_last_slash_component_and_regex_is_escaped(tmp_path):
    write(tmp_path / "a.py", "def a.b():\ndef axb():\nclass a.b:\n")
    out = m.lsp_grep_rows(make_harness(tmp_path), "pkg/a.b", path=str(tmp_path))
    assert [(row["name_path"], row["kind"], row["line"]) for row in out] == [
        ("a.b", "Function", 1), ("a.b", "Class", 3)
    ]


def test_unicode_symbol_and_empty_symbol(tmp_path):
    write(tmp_path / "unicode.py", "def žaba():\nclass žaba:\n")
    h = make_harness(tmp_path)
    out = m.lsp_grep_rows(h, "žaba", path=str(tmp_path))
    assert [row["line"] for row in out] == [1, 2]
    assert m.lsp_grep_rows(h, None, path=str(tmp_path)) == []
    assert m.lsp_grep_rows(h, "/", path=str(tmp_path)) == []


def test_file_directory_and_missing_path_selection(tmp_path):
    target = write(tmp_path / "pkg" / "target.py", "def needle():\n")
    write(tmp_path / "other.py", "def needle():\n")
    h = make_harness(tmp_path)
    assert [r["file"] for r in m.lsp_grep_rows(h, "needle", path=target)] == [
        "R:pkg/target.py"
    ]
    assert [r["file"] for r in m.lsp_grep_rows(h, "needle", path=str(tmp_path))] == [
        "R:other.py", "R:pkg/target.py"
    ]
    assert [r["file"] for r in m.lsp_grep_rows(
        h, "needle", path=str(tmp_path / "missing")
    )] == ["R:other.py", "R:pkg/target.py"]


def test_no_path_uses_project_and_does_not_require_real_repo(tmp_path):
    write(tmp_path / "project.py", "def only_here():\n")
    h = make_harness(tmp_path)
    assert m.lsp_grep_rows(h, "only_here") == [{
        "name_path": "only_here", "kind": "Function", "file": "R:project.py",
        "line": 1, "end_line": None,
    }]


def test_walk_skips_dirs_and_non_source_files(tmp_path):
    write(tmp_path / "node_modules" / "bad.py", "def needle():\n")
    write(tmp_path / ".git" / "bad.js", "function needle() {}\n")
    write(tmp_path / "ignored.txt", "def needle():\n")
    write(tmp_path / "src" / "good.py", "def needle():\n")
    out = m.lsp_grep_rows(make_harness(tmp_path), "needle", path=str(tmp_path))
    assert [(r["file"], r["line"]) for r in out] == [("R:src/good.py", 1)]


def test_maxfiles_limits_files_before_rows(tmp_path):
    for i in range(4):
        write(tmp_path / ("f%d.py" % i), "def needle():\n")
    out = m.lsp_grep_rows(make_harness(tmp_path, maxfiles=2), "needle", path=str(tmp_path))
    assert [r["file"] for r in out] == ["R:f0.py", "R:f1.py"]


def test_maxn_stops_after_matching_rows(tmp_path):
    write(tmp_path / "many.py", "def needle():\n" * 5)
    out = m.lsp_grep_rows(make_harness(tmp_path), "needle", path=str(tmp_path), maxn=3)
    assert [r["line"] for r in out] == [1, 2, 3]


def test_body_false_and_true_shapes_and_body_window(tmp_path):
    lines = ["# %d\n" % i for i in range(1, 50)]
    lines[4] = "async def needle():\n"
    path = write(tmp_path / "body.py", "".join(lines))
    h = make_harness(tmp_path)
    without = m.lsp_grep_rows(h, "needle", path=path, body=False)
    assert without == [{
        "name_path": "needle", "kind": "Function", "file": "R:body.py",
        "line": 5, "end_line": None,
    }]
    with_body = m.lsp_grep_rows(h, "needle", path=path, body=True)
    assert set(with_body[0]) == {"name_path", "kind", "file", "line", "end_line", "body"}
    assert with_body[0]["body"] == "".join(lines[4:45])


def test_all_supported_extensions_and_line_column_path_format(tmp_path):
    for ext in EXTS:
        write(tmp_path / ("ok" + ext), "\n  public needle()\n")
    out = m.lsp_grep_rows(make_harness(tmp_path), "needle", path=str(tmp_path))
    assert len(out) == len(EXTS)
    assert {row["line"] for row in out} == {2}
    assert all(row["file"].startswith("R:ok.") for row in out)
    assert all("column" not in row for row in out)


def test_compile_and_file_read_errors_are_skipped(tmp_path, monkeypatch):
    bad = write(tmp_path / "bad.py", "def needle():\n")
    good = write(tmp_path / "good.py", "def needle():\n")
    bad_re = types.SimpleNamespace(compile=lambda pattern: (_ for _ in ()).throw(ValueError("bad")),
                                   escape=re.escape)
    assert m.lsp_grep_rows(make_harness(tmp_path, _re=bad_re), "needle",
                           path=str(tmp_path)) == []
    real_open = builtins.open

    def failing_open(path, *args, **kwargs):
        if str(path) == bad:
            raise OSError("unreadable")
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", failing_open)
    assert [row["file"] for row in m.lsp_grep_rows(
        make_harness(tmp_path), "needle", path=str(tmp_path)
    )] == ["R:good.py"]


def test_harness_wrapper_defaults_and_keyword_forwarding(monkeypatch):
    calls = []

    def fake(core_harness, symbol, **kwargs):
        calls.append((core_harness, symbol, kwargs))
        return ["ok"]

    monkeypatch.setattr(g, "_lsp_grep_rows_core", fake)
    assert g._lsp_grep_rows("needle") == ["ok"]
    assert calls == [(g, "needle", {"path": None, "body": False, "maxn": 30})]
    assert g._lsp_grep_rows("žaba", path="x.py", body=True, maxn=7) == ["ok"]
    assert calls[-1] == (g, "žaba", {"path": "x.py", "body": True, "maxn": 7})
