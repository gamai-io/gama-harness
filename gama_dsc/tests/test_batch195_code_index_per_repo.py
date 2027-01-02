"""Batch 195 offline tests: per-repo SQLite code-index DB resolver + integration."""
import hashlib
import os
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from gama_core.integrations import code_index_context as cic  # noqa: E402


@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex as ci
    for k in ("GAMA_CODEINDEX_DB", "GAMA_CODEINDEX_DIR", "GAMA_CODEINDEX_PER_REPO",
              "GAMA_CODEINDEX_WATCH", "GAMA_CODEINDEX_WATCH_S", "GAMA_CODEINDEX_CTX"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.delenv("GAMA_CODEINDEX_FORCE_REGEX", raising=False)
    monkeypatch.setattr(ci, "DB_PATH", str(tmp_path / "legacy.db"))
    monkeypatch.setattr(ci, "_probe_embed", lambda url=None: None)
    yield ci
    ci.stop_watcher()


def _mkrepo(root, name, symbol):
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_text("def %s():\n    return '%s'\n" % (symbol, symbol))
    return root


def test_resolve_db_path_precedence_and_determinism(ci, tmp_path, monkeypatch):
    r1 = tmp_path / "repo1"; r1.mkdir()
    r2 = tmp_path / "repo2"; r2.mkdir()
    assert ci.resolve_db_path(str(r1)) == ci.DB_PATH
    assert ci.resolve_db_path(str(r1), "/tmp/explicit.db") == "/tmp/explicit.db"
    # runtime env GAMA_CODEINDEX_DB must not override monkeypatched DB_PATH (env-file regression)
    monkeypatch.setenv("GAMA_CODEINDEX_DB", "/var/lib/gama/codeindex.db")
    assert ci.resolve_db_path(str(r1), None) == ci.DB_PATH
    assert ci.resolve_db_path(str(r1), "/tmp/explicit.db") == "/tmp/explicit.db"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(tmp_path / "idx"))
    p1 = ci.resolve_db_path(str(r1))
    assert p1.startswith(str(tmp_path / "idx"))  # explicit per-repo opt-in outranks legacy DB_PATH
    monkeypatch.delenv("GAMA_CODEINDEX_DB")
    assert ci.resolve_db_path(str(r1)) == p1
    assert p1.startswith(str(tmp_path / "idx")) and p1.endswith(".db")
    assert ci.resolve_db_path(str(r1)) == p1
    assert ci.resolve_db_path(str(r2)) != p1
    assert p1 == ci.resolve_db_path(str(r1) + os.sep)  # abspath normalize
    # symlink root resolves to same key via realpath
    link = tmp_path / "r1link"
    try:
        os.symlink(r1, link)
        assert ci.resolve_db_path(str(link)) == p1
    except OSError:
        pass
    # per-repo without root stays legacy; PER_REPO flag default dir string
    assert ci.resolve_db_path(None) == ci.DB_PATH
    monkeypatch.delenv("GAMA_CODEINDEX_DIR")
    monkeypatch.setenv("GAMA_CODEINDEX_PER_REPO", "1")
    p2 = ci.resolve_db_path(str(r1))
    assert p2.startswith("/var/lib/gama/codeindex") and p2.endswith(".db")


def test_index_search_stats_update_isolated_per_repo(ci, tmp_path, monkeypatch):
    idx = tmp_path / "idx"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(idx))
    a = _mkrepo(tmp_path / "a", "a.py", "alpha_symbol")
    b = _mkrepo(tmp_path / "b", "b.py", "beta_symbol")
    ra = ci.index_repo(str(a))
    rb = ci.index_repo(str(b))
    assert ra["ok"] and rb["ok"]
    assert ra["db"] != rb["db"]
    assert Path(ra["db"]).is_file() and Path(rb["db"]).is_file()
    assert [h["file"] for h in ci.search(str(a), "alpha_symbol")] and ci.search(str(a), "beta_symbol") == []
    assert [h["file"] for h in ci.search(str(b), "beta_symbol")] and ci.search(str(b), "alpha_symbol") == []
    assert ci.stats(root=str(a))["files"] == 1 and ci.stats(root=str(b))["files"] == 1
    fa = ci.ensure_fresh(str(a), 3600)
    assert fa["ok"] and fa["db"] == ra["db"] and fa["refreshed"] is False
    # update_file with root updates only repo A's DB
    (a / "a.py").write_text("def gamma_symbol():\n    pass\n")
    u = ci.update_file(str(a / "a.py"), root=str(a))
    assert u["ok"] and [h["file"] for h in ci.search(str(a), "gamma_symbol")]
    assert ci.search(str(a), "alpha_symbol") == []
    assert ci.search(str(b), "beta_symbol")
    # explicit db overrides per-repo resolver
    other = tmp_path / "explicit.db"
    rx = ci.index_repo(str(a), db_path=str(other))
    assert rx["db"] == str(other) and Path(other).is_file()


def test_prompt_context_uses_per_repo_db(ci, tmp_path, monkeypatch):
    idx = tmp_path / "idx"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(idx))
    repo = _mkrepo(tmp_path / "repo", "m.py", "perrepo_needle")
    assert ci.index_repo(str(repo))["ok"]
    block = cic.build_code_index_context(str(repo), "perrepo_needle")
    assert block and "m.py:" in block
    # a different repo has no index -> no block (must not read repo1's per-repo DB)
    other = _mkrepo(tmp_path / "other", "x.py", "other_symbol")
    assert cic.build_code_index_context(str(other), "perrepo_needle") == ""


def test_shared_db_readonly_root_filter_before_limit(ci, tmp_path):
    shared = tmp_path / "shared.db"
    a = _mkrepo(tmp_path / "a", "a.py", "shared_needle")
    b = _mkrepo(tmp_path / "b", "b.py", "shared_needle")
    assert ci.index_repo(str(a), db_path=str(shared))["ok"]
    assert ci.index_repo(str(b), db_path=str(shared))["ok"]
    hits = ci.search(str(a), "shared_needle", db_path=str(shared), read_only=True,
                     lexical_only=True, max_rows=1)
    assert hits and os.path.realpath(hits[0]["file"]).startswith(os.path.realpath(str(a)) + os.sep)


def test_watcher_and_tool_use_per_repo_db(ci, tmp_path, monkeypatch):
    idx = tmp_path / "idx"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(idx))
    repo = _mkrepo(tmp_path / "watchrepo", "w.py", "watch_perrepo")
    # tool action index/stats/search all resolve the same per-repo db
    from gama_core.tools import code_index as tool
    h = types.SimpleNamespace(_default_tool_cwd=lambda: str(repo))
    r = tool._code_index(h, {"action": "index", "path": str(repo)})
    assert r["ok"] and r["db"].startswith(str(idx))
    st = tool._code_index(h, {"action": "stats", "path": str(repo)})
    assert st["ok"] and st["files"] == 1
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH_S", "0.05")
    wr = ci.start_watcher(str(repo))
    assert wr["ok"] and wr["started"] and wr["db"].startswith(str(idx))
    (repo / "new.py").write_text("def watch_new_perrepo():\n    pass\n")
    found = []
    for _ in range(80):
        found = ci.search(str(repo), "watch_new_perrepo")
        if found:
            break
        time.sleep(0.05)
    assert found
    assert ci.stop_watcher(str(repo))["alive"] == 0


def test_symlink_alias_uses_canonical_root_and_same_db(ci, tmp_path, monkeypatch):
    idx = tmp_path / "idx"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(idx))
    real = _mkrepo(tmp_path / "realrepo", "r.py", "canonical_symbol")
    link = tmp_path / "aliasrepo"
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("symlink unsupported")
    r = ci.index_repo(str(link))
    assert r["ok"] and ci.stats(root=str(link))["root"] == os.path.realpath(str(real))
    assert ci.search(str(real), "canonical_symbol")
    assert ci.search(str(link), "canonical_symbol")
    assert ci.stats(root=str(link))["files"] == 1
    assert ci.ensure_fresh(str(real), 3600)["refreshed"] is False
    assert ci.update_file(str(link / "r.py"), root=str(real))["ok"]


def test_watcher_stop_and_status_accept_symlink_alias(ci, tmp_path, monkeypatch):
    idx = tmp_path / "idx"
    monkeypatch.setenv("GAMA_CODEINDEX_DIR", str(idx))
    real = _mkrepo(tmp_path / "wreal", "x.py", "alias_watch_symbol")
    link = tmp_path / "walias"
    try:
        os.symlink(real, link)
    except OSError:
        pytest.skip("symlink unsupported")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH_S", "0.05")
    r = ci.start_watcher(str(real))
    assert r["ok"] and r["started"]
    assert ci.watcher_status(str(link))["count"] == 1
    s = ci.stop_watcher(str(link))
    assert s["ok"] and s["stopped"] == 1 and s["alive"] == 0
    assert ci.watcher_status(str(link))["count"] == 0
