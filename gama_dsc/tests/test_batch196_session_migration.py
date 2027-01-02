"""Batch 196 offline tests: SQLite migration marker prevents legacy re-import/resurrection."""
import json
import os
import sqlite3

import pytest

import gama_session_store as ss


@pytest.fixture
def sq(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_HIST_MAX",
              "GAMA_DATA_DIR", "GAMA_SESSION_TTL_S", "GAMA_SESSION_TTL",
              "GAMA_SESSION_TTL_DAYS", "GAMA_MAX_SESSIONS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ss, "_FTS_AVAIL", None)
    return tmp_path


def U(t):
    return {"role": "user", "content": t}


def test_default_unset_remains_file_and_no_db(tmp_path, monkeypatch):
    monkeypatch.delenv("GAMA_SESSION_STORE", raising=False)
    monkeypatch.delenv("GAMA_SESSION_DB", raising=False)
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    assert not ss.sqlite_enabled() and not ss.dir_enabled() and not ss.store_enabled()
    assert not (tmp_path / "sessions.db").exists()


def test_migrate_marker_skips_second_and_prevents_resurrection(sq):
    legacy = sq / "_sessions.json"
    legacy.write_text(json.dumps({"a": [U("hi")]}))
    r1 = ss.migrate_from_monolith(str(legacy))
    assert r1["saved"] == 1 and not r1.get("already")
    assert r1.get("migrated") is True
    assert ss.migration_status()["migrated"] is True
    r2 = ss.migrate_from_monolith(str(legacy))
    assert r2.get("already") is True and r2["saved"] == 0
    # simulate emptied DB after operator cleanup: marker prevents stale legacy re-import
    ss.delete_session("a")
    assert ss.load_all() == {}
    r3 = ss.migrate_from_monolith(str(legacy))
    assert r3.get("already") is True and ss.load_all() == {}
    # db_stats additive migration status
    assert ss.db_stats()["legacy_migration"]["source"] == str(legacy)


def test_migration_failure_is_not_marked_and_retries(sq, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"b": [U("x")]}))
    # make one item fail by monkeypatching save_session? easier: legacy root list fails
    notdict = tmp_path / "notdict.json"
    notdict.write_text("[]")
    r0 = ss.migrate_from_monolith(str(notdict))
    assert r0["failed"] == 1 and ss.migration_status()["migrated"] is False
    # valid migration after a failure works and marks
    r1 = ss.migrate_from_monolith(str(bad))
    assert r1["saved"] == 1 and r1["failed"] == 0
    assert ss.migration_status()["migrated"] is True


def test_migration_marker_survives_missing_db_on_status(sq):
    assert ss.migration_status() == {"ok": True, "migrated": False, "marker": {}}
    assert not (sq / "sessions.db").exists()
