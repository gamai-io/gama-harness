"""Offline characterization tests for gama_lsp_grep_refs.lsp_grep_refs and harness wrapper g._lsp_grep_refs."""
import os
import re
import shutil
import subprocess
import time
import types

import pytest

import gama_lsp_grep_refs as m
import gama_harness as g


def make_harness(root=None, skip=("node_modules", ".git"), maxfiles=100, **over):
    ns = types.SimpleNamespace(
        _LSP_FB_MAXFILES=maxfiles,
        _LSP_FB_SKIP=set(skip),
        _lsp_repo_root=lambda p: root,
        _lsp_ret_path=lambda p: "R:" + os.path.basename(p),
        _re=re,
        os=os,
        time=time,
    )
    for k, v in over.items():
        setattr(ns, k, v)
    return ns


@pytest.fixture
def no_rg(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return str(p)


# ---------- symbol validation ----------

@pytest.mark.parametrize("sym", [None, "", "a/b/", "/"])
def test_empty_symbol_returns_empty(sym, tmp_path, no_rg):
    assert m.lsp_grep_refs(make_harness(), sym, path=str(tmp_path)) == []


def test_symbol_uses_last_slash_component(tmp_path, no_rg):
    write(tmp_path / "a.py", "x = foo\nbar = 1\n")
    out = m.lsp_grep_refs(make_harness(), "Cls/foo", path=str(tmp_path))
    assert [r["line"] for r in out] == [1]
    assert out[0]["name_path"] == "foo"


def test_regex_compile_failure_returns_empty(tmp_path, no_rg):
    h = make_harness(_re=types.SimpleNamespace(compile=lambda s: 1 / 0, escape=re.escape))
    assert m.lsp_grep_refs(h, "foo", path=str(tmp_path)) == []


def test_symbol_regex_escaped(tmp_path, no_rg):
    write(tmp_path / "a.py", "a.b\naxb\n")
    out = m.lsp_grep_refs(make_harness(), "a.b", path=str(tmp_path))
    assert [r["line"] for r in out] == [1]


def test_word_boundary(tmp_path, no_rg):
    write(tmp_path / "a.py", "foo\nfoobar\nmy_foo\n(foo)\n")
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    assert [r["line"] for r in out] == [1, 4]


# ---------- path handling ----------

def test_no_path_or_missing_path(tmp_path, no_rg):
    h = make_harness()
    assert m.lsp_grep_refs(h, "foo") == []
    assert m.lsp_grep_refs(h, "foo", path=str(tmp_path / "nope")) == []


def test_file_path_walks_repo_root(tmp_path, no_rg):
    f = write(tmp_path / "pkg" / "a.py", "foo()\n")
    write(tmp_path / "other" / "b.py", "  foo = 2  \n")
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "foo", path=f)
    assert sorted((r["file"], r["line"]) for r in out) == [("R:a.py", 1), ("R:b.py", 1)]


def test_file_path_without_root_uses_dirname(tmp_path, no_rg):
    f = write(tmp_path / "pkg" / "a.py", "foo()\n")
    write(tmp_path / "other" / "b.py", "foo\n")
    out = m.lsp_grep_refs(make_harness(root=None), "foo", path=f)
    assert [r["file"] for r in out] == ["R:a.py"]


# ---------- python fallback: shapes, exts, skip, maxfiles ----------

def test_result_shape_and_snippet_truncation(tmp_path, no_rg):
    write(tmp_path / "a.py", "   foo " + "x" * 400 + "\n")
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    assert len(out) == 1
    r = out[0]
    assert set(r) == {"file", "line", "kind", "name_path", "snippet"}
    assert r["kind"] == "reference" and r["file"] == "R:a.py" and r["line"] == 1
    assert len(r["snippet"]) == 300 and r["snippet"].startswith("foo ")


def test_extensions_filter(tmp_path, no_rg):
    for ext in (".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".rs", ".java", ".c", ".cpp", ".h", ".php", ".rb", ".sh"):
        write(tmp_path / ("ok" + ext), "foo\n")
    for ext in (".txt", ".md", ".json", ".pyc"):
        write(tmp_path / ("no" + ext), "foo\n")
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    names = {r["file"] for r in out}
    assert len(out) == 14
    assert all(n.startswith("R:ok.") for n in names)


def test_skip_dirs(tmp_path, no_rg):
    write(tmp_path / "node_modules" / "x.py", "foo\n")
    write(tmp_path / ".git" / "y.py", "foo\n")
    write(tmp_path / "src" / "z.py", "foo\n")
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    assert [r["file"] for r in out] == ["R:z.py"]


def test_maxfiles_limits_scanned(tmp_path, no_rg):
    for i in range(5):
        write(tmp_path / ("f%d.py" % i), "foo\n")
    out = m.lsp_grep_refs(make_harness(maxfiles=2), "foo", path=str(tmp_path))
    assert len(out) == 2


def test_unreadable_file_skipped(tmp_path, no_rg, monkeypatch):
    a = write(tmp_path / "a.py", "foo\n")
    write(tmp_path / "b.py", "foo\n")
    import builtins
    real_open = builtins.open

    def bad_open(p, *a_, **k):
        if str(p) == a:
            raise OSError("boom")
        return real_open(p, *a_, **k)
    monkeypatch.setattr(builtins, "open", bad_open)
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    assert [r["file"] for r in out] == ["R:b.py"]


def test_expired_deadline_returns_empty(tmp_path, no_rg):
    write(tmp_path / "a.py", "foo\n")
    t0 = time.time()
    calls = {"n": 0}

    def fake_time():
        calls["n"] += 1
        return t0 if calls["n"] == 1 else t0 + 100

    h = make_harness(time=types.SimpleNamespace(time=fake_time))
    assert m.lsp_grep_refs(h, "foo", path=str(tmp_path)) == []


# ---------- exclude def line / file ----------

def test_exclude_def_line_for_file_path(tmp_path, no_rg):
    f = write(tmp_path / "a.py", "def foo():\n    foo()\n")
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "foo", path=f, def_line=1)
    assert [r["line"] for r in out] == [2]


def test_def_line_only_excluded_in_def_file(tmp_path, no_rg):
    f = write(tmp_path / "a.py", "def foo():\n    pass\n")
    write(tmp_path / "b.py", "foo\n")
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "foo", path=f, def_line=1, def_file=str(tmp_path / "b.py"))
    assert sorted((r["file"], r["line"]) for r in out) == [("R:a.py", 1)]


def test_dir_path_needs_def_file_to_exclude(tmp_path, no_rg):
    f = write(tmp_path / "a.py", "foo\n")
    h = make_harness()
    assert len(m.lsp_grep_refs(h, "foo", path=str(tmp_path), def_line=1)) == 1
    assert m.lsp_grep_refs(h, "foo", path=str(tmp_path), def_line=1, def_file=f) == []


def test_def_line_string_coerced(tmp_path, no_rg):
    f = write(tmp_path / "a.py", "foo\nfoo\n")
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path), def_line="2", def_file=f)
    assert [r["line"] for r in out] == [1]


# ---------- maxn ----------

def test_maxn_cap_fallback(tmp_path, no_rg):
    write(tmp_path / "a.py", "foo\n" * 10)
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path), maxn=3)
    assert [r["line"] for r in out] == [1, 2, 3]


# ---------- rg path ----------

def stub_rg(monkeypatch, stdout="", exc=None, record=None):
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/rg")

    def run(args, **kw):
        if record is not None:
            record.append((args, kw))
        if exc:
            raise exc
        return types.SimpleNamespace(stdout=stdout)
    monkeypatch.setattr(subprocess, "run", run)


def test_rg_results_and_args(tmp_path, monkeypatch):
    f = write(tmp_path / "a.py", "foo\n")
    rec = []
    out_txt = "%s:3:  foo bar  \nbad line\n%s:x:foo\nrel.py:5:foo\n" % (f, f)
    stub_rg(monkeypatch, out_txt, record=rec)
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "pkg/foo", path=f)
    assert out == [
        {"file": "R:a.py", "line": 3, "kind": "reference", "name_path": "foo", "snippet": "foo bar"},
        {"file": "R:rel.py", "line": 5, "kind": "reference", "name_path": "foo", "snippet": "foo"},
    ]
    args, kw = rec[0]
    assert args[0] == "rg" and args[-2:] == ["foo", str(tmp_path)]
    assert "--word-regexp" in args and "*.py" in args and "*.sh" in args
    assert kw["timeout"] == 4 and kw["capture_output"] and kw["text"]


def test_rg_excludes_def_line(tmp_path, monkeypatch):
    f = write(tmp_path / "a.py", "foo\n")
    stub_rg(monkeypatch, "%s:1:def foo\n%s:2:foo()\n" % (f, f))
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "foo", path=f, def_line=1)
    assert [r["line"] for r in out] == [2]


def test_rg_dir_target_and_def_file(tmp_path, monkeypatch):
    f = write(tmp_path / "a.py", "foo\n")
    rec = []
    stub_rg(monkeypatch, "%s:1:def foo\n%s:2:foo()\n" % (f, f), record=rec)
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path), def_line=1, def_file=f)
    assert [r["line"] for r in out] == [2]
    assert rec[0][0][-1] == str(tmp_path)


def test_rg_maxn_cap(tmp_path, monkeypatch):
    f = write(tmp_path / "a.py", "foo\n")
    stub_rg(monkeypatch, "".join("%s:%d:foo\n" % (f, i) for i in range(1, 9)))
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path), maxn=2)
    assert [r["line"] for r in out] == [1, 2]


def test_rg_no_path_returns_empty_without_fallback(monkeypatch):
    stub_rg(monkeypatch, "x")
    assert m.lsp_grep_refs(make_harness(), "foo") == []


@pytest.mark.parametrize("kw", [dict(stdout=""), dict(exc=RuntimeError("x")),
                                dict(exc=subprocess.TimeoutExpired("rg", 4)), dict(stdout="garbage\n")])
def test_rg_failure_falls_back_to_python(tmp_path, monkeypatch, kw):
    write(tmp_path / "a.py", "foo\n")
    stub_rg(monkeypatch, **kw)
    out = m.lsp_grep_refs(make_harness(), "foo", path=str(tmp_path))
    assert [(r["file"], r["line"]) for r in out] == [("R:a.py", 1)]


def test_rg_only_def_line_falls_back_and_python_excludes(tmp_path, monkeypatch):
    f = write(tmp_path / "a.py", "def foo():\n    pass\n")
    stub_rg(monkeypatch, "%s:1:def foo\n" % f)
    out = m.lsp_grep_refs(make_harness(root=str(tmp_path)), "foo", path=f, def_line=1)
    assert out == []


# ---------- errors ----------

def test_missing_harness_dep_raises(tmp_path):
    h = make_harness()
    del h._lsp_ret_path
    with pytest.raises(AttributeError):
        m.lsp_grep_refs(h, "foo", path=str(tmp_path))


# ---------- harness wrapper ----------

def test_wrapper_forwards_defaults(monkeypatch):
    seen = {}

    def fake(h, symbol, **kw):
        seen["a"] = (h, symbol, kw)
        return ["sentinel"]
    monkeypatch.setattr(g, "_lsp_grep_refs_core", fake)
    assert g._lsp_grep_refs("sym") == ["sentinel"]
    h, sym, kw = seen["a"]
    assert h is g and sym == "sym"
    assert kw == dict(path=None, def_line=None, maxn=300, def_file=None)


def test_wrapper_forwards_keywords(monkeypatch):
    seen = {}
    monkeypatch.setattr(g, "_lsp_grep_refs_core", lambda h, s, **kw: seen.update(kw) or [])
    g._lsp_grep_refs("s", "/p", 7, maxn=5, def_file="/d")
    assert seen == dict(path="/p", def_line=7, maxn=5, def_file="/d")


def test_wrapper_live_harness(tmp_path, monkeypatch):
    write(tmp_path / "a.py", "def zzq_sym():\n    zzq_sym()\n")
    monkeypatch.setattr(shutil, "which", lambda name: None)
    out = g._lsp_grep_refs("zzq_sym", str(tmp_path), 1, def_file=str(tmp_path / "a.py"))
    assert len(out) == 1 and out[0]["line"] == 2 and out[0]["kind"] == "reference"
