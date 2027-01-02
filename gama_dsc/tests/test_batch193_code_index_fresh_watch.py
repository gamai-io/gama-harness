"""Batch 193 offline tests: code-index update_file/ensure_fresh + env-gated watcher."""
import os
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture
def ci(tmp_path, monkeypatch):
    import gama_codeindex
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.delenv("GAMA_CODEINDEX_FORCE_REGEX", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_WATCH", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_AUTOFRESH", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_WATCH_S", raising=False)
    monkeypatch.setattr(gama_codeindex, "DB_PATH", str(tmp_path / "ci.db"))
    monkeypatch.setattr(gama_codeindex, "_probe_embed", lambda url=None: None)
    yield gama_codeindex
    gama_codeindex.stop_watcher()


def test_update_file_add_modify_delete(ci, tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    a = repo / "a.py"
    a.write_text("def old_sym():\n    return 1\n")
    assert ci.index_repo(str(repo))["new"] == 1
    a.write_text("def new_sym():\n    return 2\n")
    u = ci.update_file(str(a))
    assert u["ok"] and u["new"] == 1 and u["chunks"] >= 1
    assert ci.search(str(repo), "new_sym") and ci.search(str(repo), "old_sym") == []
    assert ci.stats()["files"] == 1
    b = repo / "b.py"
    b.write_text("def added_sym():\n    return 3\n")
    assert ci.update_file(str(b))["ok"]
    assert ci.stats()["files"] == 2 and ci.search(str(repo), "added_sym")
    a.unlink()
    d = ci.update_file(str(a))
    assert d["ok"] and d.get("removed") is True
    assert ci.search(str(repo), "new_sym") == []
    assert ci.stats()["files"] == 1
    nope = ci.update_file(str(tmp_path / "nope.py"))
    assert nope["ok"] and nope.get("removed_chunks") == 0
    assert ci.update_file(str(repo))["ok"] is False
    assert ci.update_file("")["ok"] is False


def test_update_file_rejects_symlink_and_outside_root(ci, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.py"
    secret.write_text("def symlink_leak_needle():\n    pass\n")
    (repo / "ok.py").write_text("def ok_sym():\n    pass\n")
    link = repo / "link.py"
    try:
        os.symlink(secret, link)
    except OSError:
        pytest.skip("symlink unsupported")
    r = ci.index_repo(str(repo))
    assert r["ok"]
    assert ci.search(str(repo), "symlink_leak_needle") == []
    assert not any("link.py" in str(x.get("file")) for x in ci.search(str(repo), "pass"))
    assert ci.update_file(str(link))["ok"] is False
    assert ci.update_file(str(secret), root=str(repo))["ok"] is False
    assert ci.search(str(repo), "symlink_leak_needle") == []
    assert ci.update_file(str(repo / "ok.py"), root=str(repo))["ok"] is True


def test_update_file_and_ensure_fresh_recover_corrupt_db(ci, tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    a = repo / "a.py"
    a.write_text("def corrupt_a():\n    pass\n")
    Path(ci.DB_PATH).write_bytes(b"not a sqlite file at all" * 20)
    r = ci.update_file(str(a))
    assert r["ok"] and r.get("recovered") is True
    assert r.get("quarantined") and os.path.exists(r["quarantined"])
    assert ci.stats()["ok"] is True
    Path(ci.DB_PATH).write_bytes(b"garbage again" * 30)
    r2 = ci.ensure_fresh(str(repo), 3600)
    assert r2["ok"] and r2.get("refreshed") is True and r2.get("recovered") is True
    assert r2.get("quarantined") and os.path.exists(r2["quarantined"])
    assert ci.stats()["files"] == 1


def test_ensure_fresh_interval_root_and_validation(ci, tmp_path):
    r1 = tmp_path / "r1"
    r1.mkdir()
    (r1 / "a.py").write_text("def fresh_a():\n    pass\n")
    a = ci.ensure_fresh(str(r1), 3600)
    assert a["ok"] and a["refreshed"] is True and a["reason"] in ("never", "db_missing", "stale")
    b = ci.ensure_fresh(str(r1), 3600)
    assert b["ok"] and b["refreshed"] is False and b["reason"] == "fresh" and b["age_s"] >= 0
    (r1 / "c.py").write_text("def fresh_new_symbol():\n    pass\n")
    c = ci.ensure_fresh(str(r1), 0)
    assert c["ok"] and c["refreshed"] is True and c["new"] >= 1
    assert ci.search(str(r1), "fresh_new_symbol")
    r2 = tmp_path / "r2"
    r2.mkdir()
    (r2 / "d.py").write_text("def other_root_symbol():\n    pass\n")
    d = ci.ensure_fresh(str(r2), 3600)
    assert d["ok"] and d["refreshed"] is True and d["reason"] == "root_changed"
    assert ci.search(str(r2), "other_root_symbol")
    assert ci.ensure_fresh(str(tmp_path / "missing"), 60)["ok"] is False
    assert ci.ensure_fresh("", 60)["ok"] is False


def test_watcher_env_gated_idempotent_and_stop(ci, tmp_path, monkeypatch):
    repo = tmp_path / "watch"
    repo.mkdir()
    off = ci.start_watcher(str(repo))
    assert off["ok"] and off["enabled"] is False and off["running"] is False
    assert ci.watcher_status()["running"] is False
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH_S", "0.05")
    r1 = ci.start_watcher(str(repo))
    assert r1["ok"] and r1["started"] is True and r1["running"] is True
    r2 = ci.start_watcher(str(repo))
    assert r2["ok"] and r2["started"] is False and r2["running"] is True
    assert r2["thread_id"] == r1["thread_id"]
    assert ci.watcher_status()["count"] == 1
    (repo / "w.py").write_text("def watch_needle_symbol():\n    pass\n")
    hit = []
    for _ in range(80):
        if ci.search(str(repo), "watch_needle_symbol"):
            hit = ci.search(str(repo), "watch_needle_symbol")
            break
        time.sleep(0.05)
    assert hit
    s1 = ci.stop_watcher(str(repo))
    assert s1["ok"] and s1["alive"] == 0
    assert ci.watcher_status()["running"] is False
    s2 = ci.stop_watcher(str(repo))
    assert s2["ok"] and s2["alive"] == 0


def test_watcher_survives_errors_and_stops_fast(ci, tmp_path, monkeypatch):
    repo = tmp_path / "watch_err"
    repo.mkdir()
    orig = ci.ensure_fresh
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return orig(*a, **k)

    monkeypatch.setattr(ci, "ensure_fresh", flaky)
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH_S", "60")
    r = ci.start_watcher(str(repo))
    assert r["ok"] and r["started"] is True
    for _ in range(50):
        st = ci.watcher_status(str(repo))
        if st["count"] and st["threads"][0].get("runs", 0) >= 1:
            break
        time.sleep(0.02)
    st = ci.watcher_status(str(repo))
    assert st["count"] == 1 and st["threads"][0]["alive"] is True
    assert st["threads"][0]["last_error"] == "RuntimeError: boom"
    t0 = time.monotonic()
    s = ci.stop_watcher(str(repo))
    assert s["ok"] and s["alive"] == 0 and time.monotonic() - t0 < 2.0
    assert ci.start_watcher(str(tmp_path / "no_such_dir"))["ok"] is False


def test_code_index_tool_autofresh_and_watch_env_gated(tmp_path, monkeypatch):
    from gama_core.tools import code_index as tool
    seen = {"fresh": [], "watch": [], "search": []}
    fake = types.ModuleType("gama_codeindex")

    def search(path, query, k=10, **kw):
        seen["search"].append((path, query, k, kw))
        return []

    def ensure_fresh(path, interval_s=60, db_path=None, max_files=None):
        seen["fresh"].append((path, interval_s, db_path, max_files))
        return {"ok": True}

    def start_watcher(path, db_path=None, **kw):
        seen["watch"].append((path, db_path))
        return {"ok": True}

    def index_repo(path, max_files=None, **kw):
        return {"ok": True}

    fake.search = search
    fake.ensure_fresh = ensure_fresh
    fake.start_watcher = start_watcher
    fake.index_repo = index_repo
    monkeypatch.setitem(sys.modules, "gama_codeindex", fake)
    h = types.SimpleNamespace(_default_tool_cwd=lambda: str(tmp_path))
    monkeypatch.delenv("GAMA_CODEINDEX_AUTOFRESH", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_WATCH", raising=False)
    tool._code_index(h, {"action": "search", "query": "x", "path": str(tmp_path)})
    assert seen["fresh"] == [] and seen["watch"] == [] and seen["search"]
    monkeypatch.setenv("GAMA_CODEINDEX_AUTOFRESH", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_REFRESH_S", "30")
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    tool._code_index(h, {"action": "search", "query": "x", "path": str(tmp_path)})
    assert seen["fresh"][-1] == (str(tmp_path), 30.0, None, None)
    assert seen["watch"][-1] == (str(tmp_path), None)
    # fake without ensure_fresh still works when env is on
    fake2 = types.ModuleType("gama_codeindex")
    fake2.search = lambda path, query, k=10, **kw: []
    fake2.index_repo = lambda path, max_files=None, **kw: {"ok": True}
    monkeypatch.setitem(sys.modules, "gama_codeindex", fake2)
    out = tool._code_index(h, {"action": "search", "query": "x", "path": str(tmp_path)})
    assert out == []


def test_watcher_rejects_symlink_to_filesystem_root(ci, tmp_path, monkeypatch):
    monkeypatch.setenv("GAMA_CODEINDEX_WATCH", "1")
    link = tmp_path / "root_link"
    try:
        os.symlink("/", link)
    except OSError:
        pytest.skip("symlink unsupported")
    r = ci.start_watcher(str(link))
    assert r["ok"] is False and "root" in (r.get("err") or "")
