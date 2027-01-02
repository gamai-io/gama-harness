"""Batch 194 offline tests: bounded read-only lexical code-index prompt context."""
import os
import sqlite3
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gama_core.integrations import code_index_context as cic  # noqa: E402


@pytest.fixture
def idx(tmp_path, monkeypatch):
    import gama_codeindex as ci
    monkeypatch.setenv("GAMA_CODEINDEX_MODE", "lexical")
    monkeypatch.delenv("GAMA_CODEINDEX_FORCE_REGEX", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX_K", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX_CHARS", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX_SCAN", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX_TIMEOUT_MS", raising=False)
    monkeypatch.delenv("GAMA_CODEINDEX_CTX_QUERY_CHARS", raising=False)
    db = tmp_path / "ci.db"
    monkeypatch.setattr(ci, "DB_PATH", str(db))
    monkeypatch.setattr(ci, "_probe_embed", lambda url=None: None)
    monkeypatch.setenv("GAMA_CODEINDEX_DB", str(db))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text(
        "def zebra_handler(ticket):\n    return ticket + 1\n\n"
        "def other():\n    return 'zebra zebra'\n")
    (repo / "lib.py").write_text("def zebra_helper():\n    return 'zebra'\n")
    (repo / "notes.md").write_text("# Zebra notes\nzebra pipeline\n")
    r = ci.index_repo(str(repo))
    assert r["ok"], r
    return ci, repo, db


def test_search_lexical_readonly_never_embeds_or_mutates(idx, monkeypatch):
    ci, repo, db = idx
    c = sqlite3.connect(str(db))
    try:
        c.execute("UPDATE meta SET value='embed' WHERE key='mode'")
        c.commit()
    finally:
        c.close()
    monkeypatch.setattr(ci, "_embed", lambda *a, **k: (_ for _ in ()).throw(AssertionError("embed called")))
    monkeypatch.setattr(ci, "_probe_embed", lambda *a, **k: (_ for _ in ()).throw(AssertionError("probe called")))
    before = (os.stat(db).st_mtime_ns, os.stat(db).st_size)
    hits = ci.search(str(repo), "zebra", lexical_only=True, read_only=True, max_rows=50, deadline_ms=500)
    assert hits and all(h["mode"] == "lexical" for h in hits)
    assert (os.stat(db).st_mtime_ns, os.stat(db).st_size) == before
    # row cap respected
    assert len(ci.search(str(repo), "zebra", k=10, lexical_only=True, read_only=True, max_rows=1)) <= 1


def test_readonly_missing_or_corrupt_db_has_no_side_effects(tmp_path, monkeypatch):
    import gama_codeindex as ci
    missing_dir = tmp_path / "nodb"
    missing = missing_dir / "ci.db"
    assert ci.search(str(tmp_path), "needle", db_path=str(missing), read_only=True, lexical_only=True) == []
    assert not missing_dir.exists()
    bad = tmp_path / "bad.db"
    bad.write_bytes(b"not a sqlite database at all" * 20)
    assert ci.search(str(tmp_path), "needle", db_path=str(bad), read_only=True, lexical_only=True) == []
    assert list(tmp_path.glob("*.corrupt*")) == []
    assert list(tmp_path.glob("bad.db*")) == [bad] and bad.read_bytes().startswith(b"not a sqlite")


def test_build_context_format_caps_and_dedupe(idx, monkeypatch):
    ci, repo, db = idx
    monkeypatch.setenv("GAMA_CODEINDEX_CTX_K", "4")
    monkeypatch.setenv("GAMA_CODEINDEX_CTX_CHARS", "600")
    block = cic.build_code_index_context(str(repo), "zebra")
    assert block.startswith(cic.MARKER)
    assert "leksicki" in block and "zastario" in block
    assert "app.py:" in block and "lib.py:" in block
    assert str(repo) not in block
    assert len(block) <= 600
    # per-file cap 2
    app_lines = [ln for ln in block.splitlines() if "app.py:" in ln]
    assert len(app_lines) <= 2
    # existing path:line is not repeated; existing marker prevents second injection
    msgs = [{"role": "system", "content": "BASE"},
            {"role": "user", "content": "see app.py:1 for details"}]
    out, meta = cic.inject_code_index_context(msgs, str(repo), "zebra")
    assert meta["injected"] and out[-1]["role"] == "system"
    assert "app.py:1" not in out[-1]["content"]
    out2, meta2 = cic.inject_code_index_context(out, str(repo), "zebra")
    assert meta2["injected"] is False and meta2["reason"] == "already_present"
    assert out2 is out


def test_build_context_gates_clamps_and_no_refresh_network(idx, monkeypatch):
    ci, repo, db = idx
    monkeypatch.setenv("GAMA_CODEINDEX_CTX", "0")
    assert cic.build_code_index_context(str(repo), "zebra") == ""
    monkeypatch.setenv("GAMA_CODEINDEX_CTX", "1")
    monkeypatch.setenv("GAMA_CODEINDEX_CTX_K", "999")
    monkeypatch.setenv("GAMA_CODEINDEX_CTX_CHARS", "-5")
    monkeypatch.setenv("GAMA_CODEINDEX_CTX_SCAN", "nope")
    block = cic.build_code_index_context(str(repo), "zebra")
    assert block and len(block) <= 2000
    assert cic.build_code_index_context(str(repo), "ab") == ""
    assert cic.build_code_index_context("", "zebra") == ""
    assert cic.build_code_index_context("/", "zebra") == ""
    # must never call refresh/embed/rag paths; existing DB still returns block
    import gama_rag_hybrid as rh
    monkeypatch.setattr(ci, "ensure_fresh", lambda *a, **k: (_ for _ in ()).throw(AssertionError("refresh")))
    monkeypatch.setattr(ci, "index_repo", lambda *a, **k: (_ for _ in ()).throw(AssertionError("index")))
    monkeypatch.setattr(ci, "start_watcher", lambda *a, **k: (_ for _ in ()).throw(AssertionError("watch")))
    monkeypatch.setattr(rh, "auto_context", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rag")))
    assert cic.build_code_index_context(str(repo), "zebra")
    # missing DB -> no hits and no refresh calls
    monkeypatch.setenv("GAMA_CODEINDEX_DB", str(repo / "missing.db"))
    assert cic.build_code_index_context(str(repo), "zebra") == ""


def test_context_tail_preserves_prefix_fingerprint(idx):
    import gama_prompt_prefix as pp
    ci, repo, db = idx
    msgs = [{"role": "system", "content": "BASE PROMPT"}, {"role": "user", "content": "zebra bug"}]
    fp = pp.prefix_fingerprint(msgs)
    out, meta = cic.inject_code_index_context(msgs, str(repo), "zebra")
    assert meta["injected"]
    assert pp.prefix_fingerprint(out) == fp
    assert pp.prefix_messages(out) == [{"role": "system", "content": "BASE PROMPT"}]
    assert out[-1]["role"] == "system" and out[-1]["content"].startswith(cic.MARKER)


def test_context_fail_open_and_wiring_marker(idx, monkeypatch):
    ci, repo, db = idx
    monkeypatch.setattr(cic, "build_code_index_context", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    msgs = [{"role": "system", "content": "BASE"}, {"role": "user", "content": "zebra"}]
    out, meta = cic.inject_code_index_context(msgs, str(repo), "zebra")
    assert out is msgs and meta["injected"] is False
    src = (ROOT / "gama_core" / "agent" / "run_agent_core.py").read_text(encoding="utf-8")
    assert "CODEINDEX_CTX_V1" in src and "inject_code_index_context" in src
