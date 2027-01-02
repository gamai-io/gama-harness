"""Batch 180: offline tests for native FTS5 (gama_fts) + uncapped code index."""
import os
import shutil
import sqlite3
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _has_fts5():
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(a)")
        c.close()
        return True
    except Exception:
        return False


HAS_FTS5 = _has_fts5()
HAS_CLI = shutil.which("sqlite3") is not None


@pytest.fixture
def fts(tmp_path, monkeypatch):
    import gama_fts
    monkeypatch.setattr(gama_fts, "DB", str(tmp_path / "fts.db"))
    return gama_fts


@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.setattr(gama_codeindex, "DB_PATH", str(tmp_path / "ci.db"))
    monkeypatch.setattr(gama_codeindex, "_probe_embed", lambda url=None: None)
    return gama_codeindex


def _need_fts():
    if not (HAS_FTS5 or HAS_CLI):
        pytest.skip("no FTS5 backend available")


# ----------------------------------------------------------------- gama_fts --
def test_fts_index_search_shapes(fts, tmp_path):
    _need_fts()
    f = tmp_path / "a.txt"
    f.write_text("alpha line\nbeta zebrafish here\ngamma\n")
    assert fts.index_file(str(f)) == 3
    hits = fts.search("zebrafish")
    assert len(hits) == 1
    assert hits[0]["path"] == str(f)
    assert int(hits[0]["line"]) == 2
    assert "snippet" in hits[0]
    full = fts.search("zebrafish", full=True)
    assert len(full) == 1
    assert full[0]["path"] == str(f)
    assert "zebrafish" in full[0]["content"]
    assert len(fts.search("zebrafish", limit=1)) == 1


def test_fts_index_dir_update_delete_idempotent(fts, tmp_path):
    _need_fts()
    d = tmp_path / "proj"
    (d / "sub").mkdir(parents=True)
    (d / "node_modules").mkdir()
    (d / "x.py").write_text("def quokka():\n    pass\n")
    (d / "sub" / "y.md").write_text("# heading\nwombat text\n")
    (d / "node_modules" / "z.py").write_text("quokka skipped\n")
    assert fts.index_dir(str(d)) == 4
    assert len(fts.search("quokka")) == 1  # node_modules skipped
    assert len(fts.search("wombat")) == 1
    fts.index_dir(str(d))  # idempotent
    assert len(fts.search("quokka")) == 1
    assert len(fts.search("wombat")) == 1
    (d / "x.py").write_text("def numbat():\n    pass\n")  # update
    fts.index_file(str(d / "x.py"))
    assert fts.search("quokka") == []
    assert len(fts.search("numbat")) == 1
    assert fts.index_dir(str(d), exts=[".md"]) == 2
    for name in ("delete_file", "remove_file", "delete", "remove"):  # optional API
        fn = getattr(fts, name, None)
        if callable(fn):
            fn(str(d / "sub" / "y.md"))
            assert fts.search("wombat") == []
            break


def test_fts_missing_file_and_special_queries(fts, tmp_path):
    _need_fts()
    assert fts.index_file(str(tmp_path / "nope.txt")) == 0
    f = tmp_path / "s.txt"
    f.write_text("it's a \"quoted\" (paren) thing: foo-bar * baz\n")
    fts.index_file(str(f))
    for q in ["'", '"', "(", ")", "foo-bar", "*", "a AND", "NEAR(", "x:y", "%",
              "; DROP TABLE files;--", "", "   ", "it's"]:
        assert isinstance(fts.search(q), list)
        assert isinstance(fts.search(q, full=True), list)


@pytest.mark.skipif(not HAS_FTS5, reason="python sqlite3 lacks FTS5")
def test_fts_native_no_subprocess(fts, tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("subprocess used while native FTS5 available")
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    f = tmp_path / "n.txt"
    f.write_text("one\ntwo pangolin\n")
    assert fts.index_file(str(f)) == 2
    hits = fts.search("pangolin")
    assert len(hits) == 1 and int(hits[0]["line"]) == 2
    assert "pangolin" in fts.search("pangolin", full=True)[0]["content"]
    assert os.path.exists(fts.DB)


@pytest.mark.skipif(not HAS_CLI, reason="sqlite3 CLI missing")
def test_fts_cli_fallback_when_native_unavailable(fts, tmp_path, monkeypatch):
    if not hasattr(fts, "sqlite3"):
        pytest.skip("gama_fts does not expose sqlite3 module")

    def no_native(*a, **k):
        raise sqlite3.OperationalError("no such module: fts5")
    monkeypatch.setattr(fts.sqlite3, "connect", no_native)
    for name in ("_NATIVE", "_native_ok", "_NATIVE_OK", "_native_checked"):
        if hasattr(fts, name):
            monkeypatch.setattr(fts, name, None)
    f = tmp_path / "c.txt"
    f.write_text("first\nsecond capybara\n")
    assert fts.index_file(str(f)) == 2
    hits = fts.search("capybara")
    assert len(hits) == 1 and int(hits[0]["line"]) == 2


# ------------------------------------------------------------ gama_codeindex --
def _mk_repo(root, n):
    root.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        (root / ("m%04d.py" % i)).write_text("def fn_%04d():\n    return %d\n" % (i, i))
    return root


def test_index_repo_default_unlimited(ci, tmp_path):
    repo = _mk_repo(tmp_path / "big", 520)
    r = ci.index_repo(str(repo))
    assert r["ok"], r
    assert r["files"] == 520
    assert r["new"] == 520
    assert r["chunks"] >= 520
    assert ci.stats(str(tmp_path / "ci.db"))["files"] == 520


def test_index_repo_explicit_cap(ci, tmp_path):
    repo = _mk_repo(tmp_path / "big", 30)
    r = ci.index_repo(str(repo), max_files=10)
    assert r["ok"] and r["files"] == 10
    assert ci.stats(str(tmp_path / "ci.db"))["files"] == 10


def test_index_repo_incremental(ci, tmp_path):
    repo = _mk_repo(tmp_path / "r", 5)
    r1 = ci.index_repo(str(repo))
    assert r1["new"] == 5 and r1["skipped"] == 0
    r2 = ci.index_repo(str(repo))
    assert r2["new"] == 0 and r2["skipped"] == 5
    (repo / "added.py").write_text("def brand_new_symbol():\n    return 1\n")
    p = repo / "m0000.py"
    p.write_text("def changed_symbol():\n    return 9\n")
    os.utime(p, (p.stat().st_atime, p.stat().st_mtime + 10))
    (repo / "m0001.py").unlink()
    r3 = ci.index_repo(str(repo))
    assert r3["new"] == 2 and r3["skipped"] == 3 and r3["removed"] == 1
    assert r3["files"] == 5
    assert ci.stats(str(tmp_path / "ci.db"))["files"] == 5


def test_search_finds_symbol(ci, tmp_path):
    repo = _mk_repo(tmp_path / "s", 3)
    (repo / "special.py").write_text(
        "class ZebraHandler:\n    def run_zebra(self):\n        return 1\n")
    ci.index_repo(str(repo))
    hits = ci.search(str(repo), "ZebraHandler")
    assert hits
    assert any("special.py" in str(h) for h in hits)


def test_code_index_tool_default_max_files_zero(monkeypatch):
    from gama_core.tools import code_index as tool
    seen = {}
    fake = types.ModuleType("gama_codeindex")

    def index_repo(path, max_files=None, **kw):
        seen["path"] = path
        seen["max_files"] = max_files
        return {"ok": True}
    fake.index_repo = index_repo
    monkeypatch.setitem(sys.modules, "gama_codeindex", fake)
    h = types.SimpleNamespace(_default_tool_cwd=lambda: "/tmp/x")
    assert tool._code_index(h, {"action": "index"})["ok"]
    assert seen["max_files"] == 0
    tool._code_index(h, {"action": "index", "max_files": 7, "path": "/tmp/y"})
    assert seen["max_files"] == 7 and seen["path"] == "/tmp/y"


def test_code_map_build_env_cap(tmp_path, monkeypatch):
    from gama_core.integrations import code_map as cm
    monkeypatch.setattr(cm, "CODE_INDEX_DIR", str(tmp_path / "idx"))
    proj = tmp_path / "p"
    _mk_repo(proj, 12)
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "0")
    r = cm.code_index_build(str(proj), force=True)
    assert r["ok"] and r["counts"]["files"] == 12
    monkeypatch.setenv("GAMA_CODEINDEX_MAX_FILES", "4")
    r = cm.code_index_build(str(proj), force=True)
    assert r["ok"] and r["counts"]["files"] <= 4
    monkeypatch.delenv("GAMA_CODEINDEX_MAX_FILES")
    r = cm.code_index_build(str(proj), force=True)
    assert r["ok"] and r["counts"]["files"] == 12


def test_cli_basic(tmp_path):
    _need_fts()
    f = tmp_path / "c.txt"
    f.write_text("hello lemur\n")
    env = dict(os.environ, GAMA_FTS_DB=str(tmp_path / "cli.db"))
    cmd = [sys.executable, "-I", str(ROOT / "gama_fts.py")]
    r = subprocess.run(cmd + ["index", str(f)], capture_output=True, text=True,
                       env=env, cwd=str(tmp_path))
    assert r.returncode == 0 and "indexed" in r.stdout
    r = subprocess.run(cmd + ["search", "lemur"], capture_output=True, text=True,
                       env=env, cwd=str(tmp_path))
    assert r.returncode == 0 and "lemur" in r.stdout


def test_fts_connection_cache_lru_bounded(fts, tmp_path, monkeypatch):
    _need_fts()
    monkeypatch.setattr(fts, "_MAX_CONNS", 2)
    fts.close_conns()
    counter = iter(range(100))
    monkeypatch.setattr(fts, "_conn_key", lambda: (fts._db_path(), next(counter)))
    c1 = fts._get_conn()
    c2 = fts._get_conn()
    c3 = fts._get_conn()
    assert len(fts._CONNS) == 2
    # oldest connection should have been closed/evicted
    try:
        c1.execute("SELECT 1")
        closed = False
    except Exception:
        closed = True
    assert closed
    for c in fts._CONNS.values():
        c.close()
    fts.close_conns()
