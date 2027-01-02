"""Batch 192 offline tests: SQLite/FTS5 session message search + ownership filtering."""
import json
import os
import sqlite3
import threading
import types

import pytest

import gama_session_store as ss


@pytest.fixture
def sq(tmp_path, monkeypatch):
    for k in ("GAMA_SESSION_DB", "GAMA_SESSION_STORE_DIR", "GAMA_SESSION_HIST_MAX",
              "GAMA_DATA_DIR", "GAMA_SESSION_FTS_BACKFILL_MAX"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GAMA_SESSION_STORE", "sqlite")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(ss, "_FTS_AVAIL", None)
    return tmp_path


def U(txt, role="user"):
    return {"role": role, "content": txt}


@pytest.mark.parametrize("val", ["alpha", "zebra", "čšž", "'", '"', "NEAR(", "foo-bar",
                                 "DROP TABLE sessions;--", "a AND", "x:y"])
def test_fts_special_and_unicode_queries_never_raise(sq, val):
    ss.save_session("s", [U("hello alpha zebra čšž world")])
    res = ss.search_sessions(val)
    assert isinstance(res, list)


def test_fts_finds_middle_message(sq):
    ss.save_session("s1", [U("first alpha", "user"),
                           U("middle zebra content", "assistant"),
                           U("last omega", "user")])
    hits = ss.search_sessions("zebra")
    assert len(hits) == 1
    h = hits[0]
    assert h["sid"] == "s1" and h["msg_idx"] == 1 and h["role"] == "assistant"
    assert "zebra" in h["snippet"] and h["source"] == "fts"


def test_fts_append_overwrite_delete_keep_index_fresh(sq):
    ss.save_session("s", [U("oldtoken")])
    assert ss.search_sessions("oldtoken")
    ss.save_session("s", [U("newtoken"), U("second term")])
    assert ss.search_sessions("oldtoken") == []
    assert ss.search_sessions("newtoken")
    ss.append_message("s", U("appended quokka"))
    assert ss.search_sessions("quokka")
    ss.append_messages("s", [U("more wombat"), U("extra")])
    assert ss.search_sessions("wombat")
    ss.delete_session("s")
    assert ss.search_sessions("newtoken") == []
    assert ss.search_sessions("quokka") == []


def test_fts_save_many_and_deleted(sq):
    ss.save_session("old", [U("obsolete")])
    res = ss.save_many({"a": [U("alpha one")], "b": [U("beta two")]}, deleted=["old"])
    assert res["saved"] == 2 and res["deleted"] == 1
    assert ss.search_sessions("obsolete") == []
    assert ss.search_sessions("alpha one")
    assert ss.search_sessions("beta two")
    ss.save_many({}, deleted=["a"])
    assert ss.search_sessions("alpha") == []
    assert ss.search_sessions("beta")


def test_fts_limit_clamped(sq):
    for i in range(8):
        ss.save_session("s%d" % i, [U("common term %d" % i)])
    assert len(ss.search_sessions("common", limit=3)) == 3
    assert len(ss.search_sessions("common", limit=999)) == 8
    assert len(ss.search_sessions("common", limit=0)) == 1


def test_fts_legacy_db_backfill(sq):
    db = sq / "sessions.db"
    conn = sqlite3.connect(str(db))
    try:
        conn.execute("CREATE TABLE sessions (sid TEXT PRIMARY KEY, messages TEXT NOT NULL, "
                     "ts REAL NOT NULL, v INTEGER NOT NULL)")
        conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
        conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                     ("legacy", json.dumps([U("legacy pangolin message")]), 1.0, 1))
        conn.commit()
    finally:
        conn.close()
    hits = ss.search_sessions("pangolin")
    assert hits and hits[0]["sid"] == "legacy"
    conn = sqlite3.connect(str(db))
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='fts_version'").fetchone()
        assert row and row[0] == str(ss.FTS_VERSION)
    finally:
        conn.close()


def test_fts_like_fallback_when_fts_unavailable(sq, monkeypatch):
    ss.save_session("s", [U("hello zebra world")])
    monkeypatch.setattr(ss, "_fts_available", lambda: False)
    hits = ss.search_sessions("zebra")
    assert hits and hits[0]["sid"] == "s" and hits[0]["source"] == "like"
    # substring (not whole token) also works through LIKE fallback
    hits2 = ss.search_sessions("ebra")
    assert hits2 and hits2[0]["sid"] == "s" and hits2[0]["source"] == "like"


def test_fts_falls_back_to_like_when_tokens_miss(sq):
    ss.save_session("s", [U("hello zebra world")])
    hits = ss.search_sessions("ebra")
    assert hits and hits[0]["sid"] == "s" and hits[0]["source"] == "like"


def test_search_sessions_non_sqlite_and_empty(sq, monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    ss.save_session("s", [U("x")])
    assert ss.search_sessions("x") == []
    assert ss.search_sessions("") == []


def test_sessions_search_endpoint_shape_and_redaction(sq):
    from gama_core.sessions.sessions_search import _sessions_search

    ss.save_session("s1", [U("alpha user"), U("hidden secret SK-123 zebra", "assistant")])
    ss.save_session("s2", [U("other zebra")])
    rows = [{"sid": "s1", "name": "Alpha", "title": "alpha", "last": "zebra"}]

    def rowsf(lb, tok):
        return list(rows)

    h = types.SimpleNamespace(
        _SESS_SEARCH_MAX=50, _sessions_rows=rowsf,
        _sess_store_mod=lambda: ss,
        _redact_secrets=lambda s: s.replace("SK-123", "[REDACTED]"),
    )
    r = _sessions_search(h, "zebra", is_loopback=True, token="")
    assert r["ok"] and r["count"] == 1 and [x["sid"] for x in r["sessions"]] == ["s1"]
    assert r["hits"] and len(r["hits"]) == 1 and r["hits"][0]["sid"] == "s1"
    assert "SK-123" not in r["hits"][0]["snippet"]
    assert "[REDACTED]" in r["hits"][0]["snippet"]
    assert r["match"] == "fts+metadata"
    # FTS matches for a foreign/unauthorized sid (s2) are filtered out
    h._sessions_rows = lambda lb, tok: list(rows)
    r2 = _sessions_search(h, "zebra", is_loopback=False, token="other")
    assert [x["sid"] for x in r2["sessions"]] == ["s1"]
    assert r2["count"] == 1 and [x["sid"] for x in r2["hits"]] == ["s1"]


def test_sessions_search_redacts_full_message_not_bracketed_snippet(sq):
    import re
    from gama_core.sessions.sessions_search import _sessions_search

    secret = "sk-ABCDEF123456"
    ss.save_session("s1", [U("prefix " + secret + " suffix otherword")])
    h = types.SimpleNamespace(
        _SESS_SEARCH_MAX=50,
        _sessions_rows=lambda lb, tok: [{"sid": "s1", "name": "", "title": "prefix", "last": "x"}],
        _sess_store_mod=lambda: ss,
        _redact_secrets=lambda s: re.sub(r"sk-[A-Za-z0-9]{6,}", "[REDACTED]", s),
    )
    # query the secret prefix so FTS snippet would bracket "sk" and break regex on the snippet
    r = _sessions_search(h, "sk", is_loopback=True, token="")
    assert r["hits"]
    assert secret not in r["hits"][0]["snippet"]
    assert "ABCDEF123456" not in r["hits"][0]["snippet"]
    assert "[REDACTED]" in r["hits"][0]["snippet"]


def test_sessions_search_redaction_failure_drops_hit(sq):
    from gama_core.sessions.sessions_search import _sessions_search

    ss.save_session("s1", [U("top secretword payload")])
    def boom(s):
        raise RuntimeError("redactor down")
    h = types.SimpleNamespace(
        _SESS_SEARCH_MAX=50,
        _sessions_rows=lambda lb, tok: [{"sid": "s1", "name": "", "title": "x", "last": "y"}],
        _sess_store_mod=lambda: ss,
        _redact_secrets=boom,
    )
    r = _sessions_search(h, "secretword", is_loopback=True, token="")
    assert r["hits"] == []
    assert r["count"] == 0


def test_search_sessions_allowed_sids_prevents_foreign_starvation(sq):
    for i in range(6):
        ss.save_session("foreign%d" % i, [U("common starved")])
    ss.save_session("mine", [U("common starved mine")])
    assert ss.search_sessions("common", limit=2, allowed_sids={"mine"})[0]["sid"] == "mine"
    assert ss.search_sessions("common", limit=2, allowed_sids=set()) == []


def test_like_fallback_scan_cap_and_allowed(sq, monkeypatch):
    monkeypatch.setattr(ss, "_fts_available", lambda: False)
    for i in range(4):
        ss.save_session("s%d" % i, [U("needle substring%d" % i)])
    monkeypatch.setenv("GAMA_SESSION_LIKE_SCAN_MAX", "4")
    hits = ss.search_sessions("needle", allowed_sids={"s0", "s1"})
    assert {h["sid"] for h in hits} == {"s0", "s1"}
    assert ss.search_sessions("needle", allowed_sids={"s0"}, limit=5)[0]["sid"] == "s0"
    monkeypatch.setenv("GAMA_SESSION_LIKE_SCAN_MAX", "2")
    assert len(ss.search_sessions("needle", limit=5)) <= 2


def test_sessions_search_non_sqlite_keeps_exact_old_shape(monkeypatch):
    from gama_core.sessions.sessions_search import _sessions_search
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    rows = [{"sid": "abc", "name": "Alpha", "title": "t", "last": "hi"}]
    h = types.SimpleNamespace(_SESS_SEARCH_MAX=50, _sessions_rows=lambda lb, tok: list(rows),
                              _sess_store_mod=lambda: ss)
    r = _sessions_search(h, "alpha")
    assert r == {"ok": True, "q": "alpha", "count": 1, "sessions": rows}


def test_fts_sync_failure_invalidates_version_for_rebuild(sq, monkeypatch):
    ss.save_session("s1", [U("before marker")])
    assert ss.search_sessions("marker")
    orig_sync = ss._fts_sync_conn
    monkeypatch.setattr(ss, "_fts_sync_conn", lambda conn, sid, msgs: False)
    ss.save_session("s1", [U("after rebuildword")])
    conn = sqlite3.connect(str(sq / "sessions.db"))
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='fts_version'").fetchone()
    finally:
        conn.close()
    assert row is None
    monkeypatch.setattr(ss, "_fts_sync_conn", orig_sync)
    hits = ss.search_sessions("rebuildword")
    assert hits and hits[0]["sid"] == "s1"
    conn = sqlite3.connect(str(sq / "sessions.db"))
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='fts_version'").fetchone()
    finally:
        conn.close()
    assert row and row[0] == str(ss.FTS_VERSION)


def test_search_allowed_sids_over_800_batches_no_starvation(sq):
    for i in range(5):
        ss.save_session("foreign%d" % i, [U("common zebra foreign")])
    ss.save_session("mine", [U("common zebra mine")])
    allowed = {"mine"} | {"ghost%d" % i for i in range(850)}
    hits = ss.search_sessions("common", limit=5, allowed_sids=allowed)
    assert hits and hits[0]["sid"] == "mine"


def test_live_backfill_lease_falls_back_to_like(sq):
    ss.save_session("s1", [U("lease fallback quokka")])
    conn = sqlite3.connect(str(sq / "sessions.db"))
    try:
        conn.execute("DELETE FROM meta WHERE key='fts_version'")
        conn.execute("INSERT INTO meta(key,value) VALUES('fts_build', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                     ("other|%f" % (9999999999.0),))
        conn.commit()
    finally:
        conn.close()
    hits = ss.search_sessions("quokka")
    assert hits and hits[0]["sid"] == "s1" and hits[0]["source"] == "like"


def test_save_bumps_fts_generation(sq):
    ss.save_session("s1", [U("gen one")])
    conn = sqlite3.connect(str(sq / "sessions.db"))
    try:
        g1 = int(conn.execute("SELECT value FROM meta WHERE key='fts_gen'").fetchone()[0])
    finally:
        conn.close()
    ss.save_session("s1", [U("gen two")])
    conn = sqlite3.connect(str(sq / "sessions.db"))
    try:
        g2 = int(conn.execute("SELECT value FROM meta WHERE key='fts_gen'").fetchone()[0])
    finally:
        conn.close()
    assert g2 > g1
