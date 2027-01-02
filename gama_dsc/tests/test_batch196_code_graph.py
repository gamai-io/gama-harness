"""Batch 196 offline tests: symbol/import graph extraction, storage, query, tool/CLI."""
import json
import os
import sqlite3
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from gama_core.integrations import code_ts  # noqa: E402


@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex as ci
    for k in ("GAMA_CODEINDEX_DB", "GAMA_CODEINDEX_DIR", "GAMA_CODEINDEX_PER_REPO",
              "GAMA_CODEINDEX_FORCE_REGEX", "GAMA_CODEINDEX_TS_MAX_BYTES"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.setattr(ci, "DB_PATH", str(tmp_path / "legacy.db"))
    monkeypatch.setattr(ci, "_probe_embed", lambda url=None: None)
    return ci


def _has(lang="python"):
    return code_ts._load_parser(lang) is not None


def test_extract_code_info_imports_and_defs_compat():
    if not _has("python"):
        pytest.skip("tree-sitter python missing")
    src = ("import os, sys as s\nfrom pkg.mod import x\nfrom .rel import y\n"
           "from .. import z\n\ndef foo():\n    pass\n")
    info = code_ts.extract_code_info(src, "a.py")
    assert info["definitions"] == [{"line": 6, "name": "foo", "kind": "function"}]
    assert info["imports"] == [
        {"line": 1, "module": "os"}, {"line": 1, "module": "sys"},
        {"line": 2, "module": "pkg.mod"}, {"line": 3, "module": ".rel"},
        {"line": 4, "module": ".."},
    ]
    assert code_ts.extract_definitions(src, "a.py") == info["definitions"]
    if _has("javascript"):
        js = "import x from './m';\nimport { y } from 'pkg';\nexport { q } from './re';\nfunction f() {}\n"
        ji = code_ts.extract_code_info(js, "a.js")
        assert [i["module"] for i in ji["imports"]] == ["./m", "pkg", "./re"]
    if _has("go"):
        go = 'package p\nimport (\n  "os"\n  alias "net/http"\n  _ "embed"\n)\nfunc F() {}\n'
        gi = code_ts.extract_code_info(go, "a.go")
        assert [i["module"] for i in gi["imports"]] == ["os", "net/http", "embed"]
    if _has("rust"):
        rs = "use std::collections::HashMap;\nuse crate::foo::{bar, baz as b};\nextern crate libc;\nfn f() {}\n"
        ri = code_ts.extract_code_info(rs, "a.rs")
        assert ri["imports"][0]["module"] == "std::collections::HashMap"
        assert ri["imports"][1]["module"].startswith("crate::foo::")
        assert ri["imports"][2]["module"] == "libc"
    # error / forced regex / size cap / unknown ext -> None; valid no-import -> []
    assert code_ts.extract_imports("def broken(:\n pass\n", "bad.py") is None
    assert code_ts.extract_imports("def f(): pass\n", "a.md") is None
    assert code_ts.extract_imports("def f(): pass\n", "a.py") == []
    # valid file with syntax error only triggers None when parser available
    if _has("rust"):
        assert code_ts.extract_imports("use std::io;\nfn f() {}\n", "a.rs")


def test_index_stores_symbols_imports_and_version_reindex(ci, tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "app.py").write_text("from pkg.mod import helper\nimport os\ndef main():\n    return helper()\n")
    (repo / "pkg").mkdir()
    (repo / "pkg" / "mod.py").write_text("def helper():\n    pass\n")
    (repo / "util.js").write_text("export function util() {}\n")
    (repo / "web.js").write_text("import { util } from './util';\nfunction web() {}\n")
    (repo / "bad.py").write_text("def broken(:\n    pass\n")
    (repo / "notes.md").write_text("# Heading\ntext\n")
    r = ci.index_repo(str(repo))
    assert r["ok"]
    st = ci.stats()
    assert st["files"] == 6
    assert "symbols" in st and "imports" in st
    c = sqlite3.connect(ci.DB_PATH)
    try:
        syms = c.execute("SELECT file, name, kind FROM symbols").fetchall()
        imps = c.execute("SELECT file, module FROM imports").fetchall()
    finally:
        c.close()
    assert any(n == "main" and k == "function" for _f, n, k in syms)
    assert any(n == "helper" for _f, n, _k in syms)
    assert any(n == "util" for _f, n, _k in syms)
    assert any(m == "pkg.mod" for _f, m in imps)
    assert any(m == "./util" for _f, m in imps)
    # chunker version 2 -> forced reindex of unchanged files and stale graph rows removed
    c = sqlite3.connect(ci.DB_PATH)
    try:
        c.execute("UPDATE meta SET value='2' WHERE key='chunker_version'")
        c.execute("INSERT INTO symbols(file,line,name,kind,mtime) VALUES(?,?,?,?,?)",
                  (str(repo / "stale.py"), 1, "stale_sym", "function", 1.0))
        c.execute("UPDATE chunks SET symbol='stale'")
        c.commit()
    finally:
        c.close()
    r2 = ci.index_repo(str(repo))
    assert r2["ok"] and r2["new"] == 6 and r2["skipped"] == 0
    c = sqlite3.connect(ci.DB_PATH)
    try:
        assert c.execute("SELECT COUNT(*) FROM symbols WHERE name='stale_sym'").fetchone()[0] == 0
    finally:
        c.close()


def test_update_file_prune_and_graph_cleanup(ci, tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    f = repo / "a.py"
    f.write_text("import alpha\ndef old_fn():\n    pass\n")
    assert ci.index_repo(str(repo))["ok"]
    f.write_text("import beta\ndef new_fn():\n    pass\n")
    assert ci.update_file(str(f), root=str(repo))["ok"]
    c = sqlite3.connect(ci.DB_PATH)
    try:
        names = [x[0] for x in c.execute("SELECT name FROM symbols").fetchall()]
        mods = [x[0] for x in c.execute("SELECT module FROM imports").fetchall()]
    finally:
        c.close()
    assert "new_fn" in names and "old_fn" not in names
    assert "beta" in mods and "alpha" not in mods
    # add second file, then delete both and prune
    g = repo / "b.py"
    g.write_text("import gamma\ndef b_fn():\n    pass\n")
    assert ci.update_file(str(g), root=str(repo))["ok"]
    f.unlink(); g.unlink()
    pr = ci.prune()
    assert pr["ok"]
    c = sqlite3.connect(ci.DB_PATH)
    try:
        assert c.execute("SELECT COUNT(*) FROM symbols").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM imports").fetchone()[0] == 0
    finally:
        c.close()


def test_graph_query_edges_filters_safety_per_repo(ci, tmp_path, monkeypatch):
    repo = tmp_path / "repo"; (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "mod.py").write_text("def helper():\n    pass\n")
    (repo / "app.py").write_text("from pkg.mod import helper\nimport os\ndef main():\n    return helper()\n")
    (repo / "util.js").write_text("export function util() {}\n")
    (repo / "web.js").write_text("import { util } from './util';\nfunction web() {}\n")
    assert ci.index_repo(str(repo))["ok"]
    g = ci.graph(str(repo))
    assert g["ok"] and g["definitions"] and g["imports"]
    assert any(e["module"] == "pkg.mod" and e["target_file"].endswith("pkg/mod.py") for e in g["edges"])
    assert any(e["module"] == "./util" and e["target_file"].endswith("util.js") for e in g["edges"])
    g2 = ci.graph(str(repo), symbol="main", kind="function")
    assert [d["name"] for d in g2["definitions"]] == ["main"]
    assert ci.graph(str(repo), module="pkg.mod")["imports"] == [
        x for x in g["imports"] if x["module"] == "pkg.mod"]
    assert ci.graph(str(repo), file="app.py", limit=1)["truncated"] in (True, False)
    # SQL injection-looking filters are safe
    gi = ci.graph(str(repo), symbol="x'; DROP TABLE symbols;--", module="' OR 1=1--")
    assert gi["ok"] and gi["definitions"] == []
    c = sqlite3.connect(ci.DB_PATH)
    try:
        assert c.execute("SELECT COUNT(*) FROM symbols").fetchone()[0] >= 4
    finally:
        c.close()
    # read-only has no side effects on missing/corrupt DB
    missing = tmp_path / "nodb" / "x.db"
    gm = ci.graph(str(repo), db_path=str(missing), read_only=True)
    assert gm["ok"] and gm["definitions"] == [] and not missing.parent.exists()
    bad = tmp_path / "bad.db"; bad.write_bytes(b"bad sqlite" * 30)
    gb = ci.graph(str(repo), db_path=str(bad), read_only=True)
    assert gb["ok"] and gb["definitions"] == [] and not list(tmp_path.glob("*.corrupt*"))
    # per-repo isolation
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(tmp_path / "idx"))
    repo2 = tmp_path / "repo2"; repo2.mkdir()
    (repo2 / "other.py").write_text("def other_only():\n    pass\n")
    assert ci.index_repo(str(repo))["ok"] and ci.index_repo(str(repo2))["ok"]
    assert any(d["name"] == "main" for d in ci.graph(str(repo))["definitions"])
    g2 = ci.graph(str(repo2))
    assert [d["name"] for d in g2["definitions"]] == ["other_only"]


def test_graph_tool_schema_and_cli(ci, tmp_path):
    from gama_core.tools import code_index as tool
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "m.py").write_text("def graph_tool_fn():\n    pass\n")
    assert ci.index_repo(str(repo))["ok"]
    h = types.SimpleNamespace(_default_tool_cwd=lambda: str(repo))
    out = tool._code_index(h, {"action": "graph", "path": str(repo), "symbol": "graph_tool_fn"})
    assert out["ok"] and [d["name"] for d in out["definitions"]] == ["graph_tool_fn"]
    # fake module without graph returns clean error; unknown action still error
    fake = types.ModuleType("gama_codeindex")
    fake.index_repo = lambda *a, **k: {"ok": True}
    old = sys.modules.get("gama_codeindex")
    sys.modules["gama_codeindex"] = fake
    try:
        assert tool._code_index(h, {"action": "graph"})["ok"] is False
        assert tool._code_index(h, {"action": "bogus"})["ok"] is False
    finally:
        if old is not None:
            sys.modules["gama_codeindex"] = old
    # schema mentions graph/kind/module/limit
    import gama_harness as g
    schema = next(t for t in g.TOOLS if (t.get("function") or {}).get("name") == "code_index")
    props = schema["function"]["parameters"]["properties"]
    assert "graph" in props["action"]["description"] or "graph" in schema["function"]["description"]
    assert "kind" in props and "module" in props and "limit" in props
    # CLI graph --json
    env = dict(os.environ, GAMA_CODEINDEX_DB=ci.DB_PATH, GAMA_CODEINDEX_MODE="lexical")
    r = subprocess.run([sys.executable, "-I", str(ROOT / "gama_codeindex.py"), "graph",
                        "--path", str(repo), "--symbol", "graph_tool_fn", "--json"],
                       capture_output=True, text=True, env=env, cwd=str(tmp_path), timeout=30)
    assert r.returncode == 0, r.stderr
    data = json.loads(r.stdout)
    assert data["ok"] and data["definitions"][0]["name"] == "graph_tool_fn"


def test_update_file_purges_rows_when_file_becomes_symlink_or_unsupported(ci, tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    f = repo / "a.py"
    f.write_text("import alpha\ndef gone_sym():\n    pass\n")
    assert ci.index_repo(str(repo))["ok"]
    other = tmp_path / "other.py"
    other.write_text("def target_fn():\n    pass\n")
    f.unlink()
    try:
        os.symlink(other, f)
    except OSError:
        pytest.skip("symlink unsupported")
    r = ci.update_file(str(f), root=str(repo))
    assert r["ok"] is False and "symlink" in r["err"]
    c = sqlite3.connect(ci.DB_PATH)
    try:
        assert c.execute("SELECT COUNT(*) FROM symbols WHERE name='gone_sym'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM imports WHERE module='alpha'").fetchone()[0] == 0
    finally:
        c.close()
    # unsupported extension path with stale rows is purged as well
    stale = repo / "old.txt"
    stale.write_text("not code")
    c = sqlite3.connect(ci.DB_PATH)
    try:
        c.execute("INSERT INTO symbols(file,line,name,kind,mtime) VALUES(?,?,?,?,?)",
                  (str(stale), 1, "stale_txt_sym", "function", 1.0))
        c.execute("INSERT INTO imports(file,line,module,mtime) VALUES(?,?,?,?)",
                  (str(stale), 1, "stale_mod", 1.0))
        c.commit()
    finally:
        c.close()
    r2 = ci.update_file(str(stale), root=str(repo))
    assert r2["ok"] and r2.get("skipped") is True
    c = sqlite3.connect(ci.DB_PATH)
    try:
        assert c.execute("SELECT COUNT(*) FROM symbols WHERE name='stale_txt_sym'").fetchone()[0] == 0
        assert c.execute("SELECT COUNT(*) FROM imports WHERE module='stale_mod'").fetchone()[0] == 0
    finally:
        c.close()
