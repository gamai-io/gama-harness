"""Harness integration for opt-in GAMA_SESSION_STORE=dir."""
import hashlib
import json
from collections import deque
from pathlib import Path

import gama_harness as g
import gama_session_store as store


def _setup_dir(tmp_path, monkeypatch, legacy=None):
    monkeypatch.setenv("GAMA_SESSION_STORE", "dir")
    monkeypatch.setenv("GAMA_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("GAMA_SESSION_STORE_DIR", str(tmp_path / "sessions"))
    monkeypatch.setenv("GAMA_SESS_PERSIST_MIN_S", "0")
    monkeypatch.setattr(g, "DATA_DIR", str(tmp_path))
    monkeypatch.setattr(g, "SESSION_FILE", str(tmp_path / "_sessions.json"))
    monkeypatch.setattr(g, "SESS_META_FILE", str(tmp_path / "_sessions_meta.json"))
    monkeypatch.setattr(g, "SESS_DELETED_FILE", str(tmp_path / "_sessions_deleted.json"))
    monkeypatch.setattr(g, "_SESS_LAST_SIG", None)
    g._SESS_DIR_LAST_SIG.clear()
    g.SESSIONS.clear(); g.SESS_META.clear()
    g._SESS_LAST_WRITE[0] = 0.0
    if legacy is not None:
        Path(g.SESSION_FILE).write_text(json.dumps(legacy), encoding="utf-8")


def test_dir_store_persist_and_load_roundtrip(tmp_path, monkeypatch):
    s_sess = dict(g.SESSIONS); s_meta = dict(g.SESS_META)
    old_data, old_file, old_meta = g.DATA_DIR, g.SESSION_FILE, g.SESS_META_FILE
    old_sig, old_dir = g._SESS_LAST_SIG, dict(g._SESS_DIR_LAST_SIG)
    try:
        _setup_dir(tmp_path, monkeypatch)
        sid = "dirsid-1"
        g.SESSIONS[sid] = deque([{"role": "user", "content": "hello"},
                                 {"role": "assistant", "content": "hi", "reasoning": "r"}], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 2, "name": "Keep"}
        g._sess_persist()
        assert not Path(g.SESSION_FILE).exists()
        p = store.session_path(sid)
        assert Path(p).is_file()
        assert store.load_session(sid)[1]["reasoning"] == "r"
        g.SESSIONS.clear(); g.SESS_META.clear()
        g._sess_load()
        assert sid in g.SESSIONS
        assert list(g.SESSIONS[sid])[0]["content"] == "hello"
    finally:
        g.SESSIONS.clear(); g.SESSIONS.update(s_sess)
        g.SESS_META.clear(); g.SESS_META.update(s_meta)
        monkeypatch.setattr(g, "DATA_DIR", old_data)
        monkeypatch.setattr(g, "SESSION_FILE", old_file)
        monkeypatch.setattr(g, "SESS_META_FILE", old_meta)
        monkeypatch.setattr(g, "_SESS_LAST_SIG", old_sig)
        g._SESS_DIR_LAST_SIG.clear(); g._SESS_DIR_LAST_SIG.update(old_dir)


def test_dir_store_migrates_legacy_monolith(tmp_path, monkeypatch):
    s_sess = dict(g.SESSIONS); s_meta = dict(g.SESS_META)
    old_data, old_file, old_meta = g.DATA_DIR, g.SESSION_FILE, g.SESS_META_FILE
    old_sig, old_dir = g._SESS_LAST_SIG, dict(g._SESS_DIR_LAST_SIG)
    try:
        legacy = {"old-1": [{"role": "user", "content": "legacy msg"}],
                  "old-2": [{"role": "assistant", "content": "legacy ans"}]}
        _setup_dir(tmp_path, monkeypatch, legacy=legacy)
        g._sess_load()
        assert set(g.SESSIONS.keys()) >= {"old-1", "old-2"}
        assert list(g.SESSIONS["old-1"])[0]["content"] == "legacy msg"
        assert Path(store.session_path("old-1")).is_file()
        assert Path(g.SESSION_FILE).is_file()  # legacy kept intact
    finally:
        g.SESSIONS.clear(); g.SESSIONS.update(s_sess)
        g.SESS_META.clear(); g.SESS_META.update(s_meta)
        monkeypatch.setattr(g, "DATA_DIR", old_data)
        monkeypatch.setattr(g, "SESSION_FILE", old_file)
        monkeypatch.setattr(g, "SESS_META_FILE", old_meta)
        monkeypatch.setattr(g, "_SESS_LAST_SIG", old_sig)
        g._SESS_DIR_LAST_SIG.clear(); g._SESS_DIR_LAST_SIG.update(old_dir)


def test_dir_store_delete_removes_file_and_artifacts(tmp_path, monkeypatch):
    s_sess = dict(g.SESSIONS); s_meta = dict(g.SESS_META)
    old_data, old_file, old_meta = g.DATA_DIR, g.SESSION_FILE, g.SESS_META_FILE
    old_sig, old_dir = g._SESS_LAST_SIG, dict(g._SESS_DIR_LAST_SIG)
    try:
        _setup_dir(tmp_path, monkeypatch)
        sid = "dirsid-del"
        g.SESSIONS[sid] = deque([{"role": "user", "content": "bye"}], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 1}
        g._sess_persist()
        h = hashlib.sha256(sid.encode()).hexdigest()[:32]
        rewind = tmp_path / "_rewind" / (h + ".jsonl"); rewind.parent.mkdir()
        rewind.write_text("{}\n", encoding="utf-8")
        compact = tmp_path / "_compact_archive" / (h + ".jsonl"); compact.parent.mkdir()
        compact.write_text("{}\n", encoding="utf-8")
        upload = tmp_path / "uploads" / sid / "a.txt"; upload.parent.mkdir(parents=True)
        upload.write_text("x", encoding="utf-8")
        assert Path(store.session_path(sid)).is_file()
        r = g._session_delete(sid)
        assert r.get("ok") is True
        assert not Path(store.session_path(sid)).exists()
        assert not rewind.exists() and not compact.exists() and not upload.parent.exists()
        assert sid not in g.SESSIONS
    finally:
        g.SESSIONS.clear(); g.SESSIONS.update(s_sess)
        g.SESS_META.clear(); g.SESS_META.update(s_meta)
        monkeypatch.setattr(g, "DATA_DIR", old_data)
        monkeypatch.setattr(g, "SESSION_FILE", old_file)
        monkeypatch.setattr(g, "SESS_META_FILE", old_meta)
        monkeypatch.setattr(g, "_SESS_LAST_SIG", old_sig)
        g._SESS_DIR_LAST_SIG.clear(); g._SESS_DIR_LAST_SIG.update(old_dir)
