"""Batch 192 offline tests: optional tree-sitter code-index symbols/chunks + regex fallback."""
import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_core.integrations import code_ts  # noqa: E402


@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.delenv("GAMA_CODEINDEX_FORCE_REGEX", raising=False)
    monkeypatch.setattr(gama_codeindex, "DB_PATH", str(tmp_path / "ci.db"))
    monkeypatch.setattr(gama_codeindex, "_probe_embed", lambda url=None: None)
    return gama_codeindex


def _has_parser(lang="python"):
    return code_ts._load_parser(lang) is not None


def test_extract_definitions_python_decorator_class_and_method():
    if not _has_parser("python"):
        pytest.skip("tree-sitter python not installed")
    src = "@deco\ndef foo(a):\n    pass\nclass A:\n    def m(self):\n        pass\n"
    defs = code_ts.extract_definitions(src, "a.py")
    assert defs == [
        {"line": 1, "name": "foo", "kind": "function"},
        {"line": 4, "name": "A", "kind": "class"},
        {"line": 5, "name": "m", "kind": "function"},
    ]


def test_extract_definitions_js_ts_go_rs():
    checks = [
        ("javascript", "a.js", "export function foo() {}\nconst bar = () => 1;\nclass C { method() {} }\n",
         {("foo", 1, "function"), ("bar", 2, "function"), ("C", 3, "class"), ("method", 3, "method")}),
        ("typescript", "a.ts", "export interface I { x: number }\ntype T = string;\nexport function foo(): void {}\n",
         {("I", 1, "interface"), ("T", 2, "type"), ("foo", 3, "function")}),
        ("go", "a.go", "package p\nfunc Foo() {}\ntype T struct { X int }\nfunc (t T) Bar() {}\n",
         {("Foo", 2, "function"), ("T", 3, "type"), ("Bar", 4, "method")}),
        ("rust", "a.rs", "pub struct S;\npub enum E { A }\ntrait Tr {}\nfn foo() {}\n",
         {("S", 1, "struct"), ("E", 2, "enum"), ("Tr", 3, "trait"), ("foo", 4, "function")}),
    ]
    for lang, path, src, expect in checks:
        if not _has_parser(lang):
            continue
        defs = code_ts.extract_definitions(src, path)
        got = {(d["name"], d["line"], d["kind"]) for d in defs or []}
        assert expect.issubset(got), (lang, got)


def test_index_repo_multilang_chunks_have_symbols(ci, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "a.py").write_text("class Zebra:\n    def stripe(self):\n        return 1\n")
    (repo / "b.js").write_text("export function jsQuokka() {\n  return 2;\n}\n")
    (repo / "c.ts").write_text("export interface TsOtter { x: number }\nexport function tsLemur() { return 3; }\n")
    (repo / "d.go").write_text("package p\nfunc GoBadger() {\n}\n")
    (repo / "e.rs").write_text("pub struct RustMarten;\nfn rustWeasel() {\n}\n")
    (repo / "f.md").write_text("# MarkdownHeading\n\ntext here\n")
    r = ci.index_repo(str(repo))
    assert r["ok"], r
    assert r["files"] == 6 and r["new"] == 6
    conn = sqlite3.connect(ci.DB_PATH)
    try:
        rows = conn.execute("SELECT file, line, symbol, text FROM chunks").fetchall()
    finally:
        conn.close()
    syms = {(os.path.basename(f), ln, sym) for f, ln, sym, _ in rows}
    assert ("a.py", 1, "Zebra") in syms
    assert ("a.py", 2, "stripe") in syms
    if _has_parser("javascript"):
        assert ("b.js", 1, "jsQuokka") in syms
    if _has_parser("typescript"):
        assert ("c.ts", 1, "TsOtter") in syms
        assert ("c.ts", 2, "tsLemur") in syms
    if _has_parser("go"):
        assert ("d.go", 2, "GoBadger") in syms
    if _has_parser("rust"):
        assert ("e.rs", 1, "RustMarten") in syms
        assert ("e.rs", 2, "rustWeasel") in syms
    assert any(fn == "f.md" and sym for fn, _ln, sym in syms)


def test_chunk_long_definition_respects_max_chars_and_lines(ci):
    lines = ["def big():" ] + ["    x%d = %d" % (i, i) for i in range(120)]
    text = "\n".join(lines) + "\n"
    parts = ci._chunk_file_auto(text, "big.py", max_chars=200)
    assert len(parts) > 1
    assert all(sym == "big" for _ln, _body, sym in parts)
    assert parts[0][0] == 1
    # each chunk <= max_chars (all lines are short) and line numbers are contiguous
    prev_end = 0
    for ln, body, _sym in parts:
        assert len(body) <= 200
        assert ln == prev_end + 1
        prev_end += len(body.splitlines())
    assert prev_end == len(lines)


def test_syntax_error_falls_back_to_regex_chunker(ci):
    text = "def broken(:\n    pass\n\nclass Later:\n    def ok(self):\n        pass\n"
    parts = ci._chunk_file_auto(text, "bad.py")
    assert parts and all(isinstance(x[0], int) for x in parts)


def test_force_regex_env_disables_tree_sitter(ci, monkeypatch):
    if not _has_parser("python"):
        pytest.skip("tree-sitter python not installed")
    monkeypatch.setenv("GAMA_CODEINDEX_FORCE_REGEX", "1")
    assert code_ts._load_parser("python") is None
    assert ci._chunk_file_ts("def foo():\n    pass\n", "a.py") is None
    parts = ci._chunk_file_auto("def foo():\n    pass\n", "a.py")
    assert parts and parts[0][1].startswith("def foo")


def test_markdown_uses_regex_fallback(ci):
    text = "intro\n# Heading One\nbody\n## Sub Two\nmore\n"
    parts = ci._chunk_file_auto(text, "x.md")
    assert any(sym == "Heading One" for _ln, _body, sym in parts)
    assert any(sym == "Sub Two" for _ln, _body, sym in parts)


def test_unknown_extension_uses_regex(ci):
    assert code_ts.extract_definitions("x", "a.unknown") is None
    parts = ci._chunk_file_auto("def foo():\n    pass\n", "a.unknown")
    assert parts and parts[0][1]


def test_line_numbers_not_shifted_by_formfeed_or_unicode_separators(ci):
    text = "def first():\n    pass\n\x0c\ndef second():\n    pass\n"
    lines = ci._split_text_lines(text)
    assert len(lines) == 5
    if _has_parser("python"):
        defs = code_ts.extract_definitions(text, "a.py")
        assert defs is not None
        by_name = {d["name"]: d["line"] for d in defs}
        assert by_name.get("first") == 1 and by_name.get("second") == 4
        parts = ci._chunk_file_auto(text, "a.py")
        assert any(ln == 4 and "second" in sym for ln, _b, sym in parts)
    # regex fallback line numbers also use only newline semantics
    parts_r = ci._chunk_file_auto(text, "a.md")
    assert any(ln == 4 for ln, _b, _s in parts_r)


def test_chunker_version_upgrade_reindexes_unchanged_files(ci, tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    f = repo / "a.py"
    f.write_text("def old_symbol():\n    pass\n")
    r1 = ci.index_repo(str(repo))
    assert r1["new"] == 1
    # simulate an index written by the old regex chunker
    conn = sqlite3.connect(ci.DB_PATH)
    try:
        conn.execute("UPDATE meta SET value='1' WHERE key='chunker_version'")
        conn.execute("UPDATE chunks SET symbol='stale'")
        conn.commit()
    finally:
        conn.close()
    r2 = ci.index_repo(str(repo))
    assert r2["ok"] and r2["new"] == 1 and r2["skipped"] == 0
    conn = sqlite3.connect(ci.DB_PATH)
    try:
        syms = [x[0] for x in conn.execute("SELECT symbol FROM chunks").fetchall()]
    finally:
        conn.close()
    assert "stale" not in syms and "old_symbol" in syms


def test_tree_sitter_size_cap_falls_back_to_regex(ci, monkeypatch):
    if not _has_parser("python"):
        pytest.skip("tree-sitter python not installed")
    monkeypatch.setenv("GAMA_CODEINDEX_TS_MAX_BYTES", "10")
    assert code_ts.extract_definitions("def foo():\n    pass\n", "a.py") is None
    parts = ci._chunk_file_auto("def foo():\n    pass\n", "a.py")
    assert parts and parts[0][1].startswith("def foo")


def test_same_line_js_definitions_retain_all_names(ci):
    if not _has_parser("javascript"):
        pytest.skip("tree-sitter javascript not installed")
    parts = ci._chunk_file_auto("class C { method() {} } function foo() {}", "min.js")
    assert parts and "C" in parts[0][2] and "method" in parts[0][2] and "foo" in parts[0][2]
