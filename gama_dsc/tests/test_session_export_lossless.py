"""Lossless session export/import v2, meta preservation, fork isolation, persist signature."""
import json
from collections import deque

import pytest

import gama_harness as g


@pytest.fixture
def clean_sessions(monkeypatch):
    s_sess = dict(g.SESSIONS)
    s_meta = dict(g.SESS_META)
    g.SESSIONS.clear()
    g.SESS_META.clear()
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_owner_ok", lambda sid, tok: True)
    monkeypatch.setattr(g, "_sess_owner_claim", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    yield
    g.SESSIONS.clear(); g.SESSIONS.update(s_sess)
    g.SESS_META.clear(); g.SESS_META.update(s_meta)


def test_export_v2_roundtrip_preserves_fields_and_meta(clean_sessions):
    sid = "test-lossless-src"
    secret = "sk-" + "A" * 24
    g.SESSIONS[sid] = deque([
        {"role": "user", "content": "hello " + secret, "ts": 111,
         "attachments": [{"filename": "a.txt", "path": "/etc/passwd", "is_image": False,
                          "is_audio": False, "mime": "text/plain"}]},
        {"role": "assistant", "content": "answer", "ts": 112, "reasoning": "think",
         "steps": [{"tool": "fs_read", "ok": True}], "receipts": [{"id": "r1"}],
         "model": "m1", "notes": "n1", "compact": "c1", "compact_info": {"k": 1}},
    ], maxlen=g.HIST_MAX)
    g.SESS_META[sid] = {"ts": 100, "n": 2, "name": "Named Session", "plan": "Plan text",
                        "parent_sid": "parent-1", "fork_at": 1}
    ex = g._sess_export(sid)
    assert ex["ok"] and ex["v"] == 2 and ex["redacted"] is True
    assert secret not in ex["messages"][0]["content"]
    assert "reasoning" in ex["session"][1] and ex["session"][1]["steps"][0]["tool"] == "fs_read"
    assert ex["meta_full"]["name"] == "Named Session" and ex["meta_full"]["plan"] == "Plan text"
    assert ex["meta"]["parent_sid"] == "parent-1"

    raw = g._sess_export(sid, raw=True)
    assert raw["ok"] and raw["redacted"] is False and secret in raw["session"][0]["content"]

    dst = "test-lossless-dst"
    r = g._sess_import(dst, ex["session"], token="tok", append=False, meta=ex["meta_full"])
    assert r["ok"] and r["sid"] == dst and r["count"] == 2 and r["v"] == 2
    msgs = list(g.SESSIONS[dst])
    assert msgs[0]["content"].startswith("hello ")
    assert msgs[1]["reasoning"] == "think"
    assert msgs[1]["model"] == "m1" and msgs[1]["notes"] == "n1"
    assert msgs[1]["steps"][0]["tool"] == "fs_read"
    assert "path" not in msgs[0]["attachments"][0]
    assert msgs[0]["attachments"][0]["filename"] == "a.txt"
    m = g.SESS_META[dst]
    assert m.get("name") == "Named Session" and m.get("plan") == "Plan text"
    assert m.get("parent_sid") == "parent-1" and m.get("fork_at") == 1
    assert m.get("n") == 2


def test_import_caps_and_rejects_oversized_payload(clean_sessions, monkeypatch):
    monkeypatch.setenv("GAMA_SESSION_IMPORT_MAX_BYTES", "100")
    r = g._sess_import("test-cap", [{"role": "user", "content": "x" * 200}], token="tok")
    assert r["ok"] is False and "payload too large" in r["err"]

    monkeypatch.setenv("GAMA_SESSION_IMPORT_MAX_BYTES", "2000000")
    too_many = [{"role": "user", "content": "hi"}] * (g.HIST_MAX + 1)
    r2 = g._sess_import("test-cap2", too_many, token="tok")
    assert r2["ok"] is False and "too many messages" in r2["err"]

    # append import must not overwrite existing meta name/plan
    sid = "test-append-meta"
    g.SESSIONS[sid] = deque([{"role": "user", "content": "old"}], maxlen=g.HIST_MAX)
    g.SESS_META[sid] = {"ts": 1, "n": 1, "name": "Keep Name", "plan": "Keep Plan"}
    r3 = g._sess_import(sid, [{"role": "user", "content": "new"}], token="tok", append=True,
                        meta={"name": "New Name", "plan": "New Plan"})
    assert r3["ok"]
    assert g.SESS_META[sid]["name"] == "Keep Name"
    assert g.SESS_META[sid]["plan"] == "Keep Plan"
    assert len(g.SESSIONS[sid]) == 2


def test_hist_user_begin_preserves_session_meta(clean_sessions):
    sid = "test-meta-hist"
    g.SESS_META[sid] = {"ts": 1, "n": 0, "name": "Moja Sesija", "plan": "Plan X",
                        "parent_sid": "p1", "fork_at": 3}
    g._hist_user_begin(sid, "novi zahtjev")
    m = g.SESS_META[sid]
    assert m.get("name") == "Moja Sesija" and m.get("plan") == "Plan X"
    assert m.get("parent_sid") == "p1" and m.get("fork_at") == 3
    assert m.get("n") == 1 and m.get("ts", 0) > 0


def test_fork_deepcopy_and_meta_preserved(clean_sessions):
    sid = "test-fork-src"
    g.SESSIONS[sid] = deque([
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "ok", "steps": [{"tool": "a", "nested": {"x": 1}}]},
    ], maxlen=g.HIST_MAX)
    g.SESS_META[sid] = {"ts": 1, "n": 2, "name": "Parent", "plan": "Parent Plan"}
    r = g._sess_fork(sid, new_sid="test-fork-dst", token="tok")
    assert r["ok"] and r["sid"] == "test-fork-dst"
    fork_msgs = list(g.SESSIONS["test-fork-dst"])
    src_msgs = list(g.SESSIONS[sid])
    fork_msgs[1]["steps"][0]["nested"]["x"] = 999
    assert src_msgs[1]["steps"][0]["nested"]["x"] == 1
    m = g.SESS_META["test-fork-dst"]
    assert m.get("parent_sid") == sid and m.get("fork_at") is None
    assert m.get("plan") == "Parent Plan"
    assert "name" not in m


def test_persist_signature_catches_reasoning_update(monkeypatch, tmp_path):
    s_sess = dict(g.SESSIONS); s_meta = dict(g.SESS_META)
    old_file, old_meta_file = g.SESSION_FILE, g.SESS_META_FILE
    old_sig = g._SESS_LAST_SIG
    try:
        g.SESSIONS.clear(); g.SESS_META.clear()
        monkeypatch.setenv("GAMA_SESS_PERSIST_MIN_S", "0")
        monkeypatch.setattr(g, "SESSION_FILE", str(tmp_path / "_sessions.json"))
        monkeypatch.setattr(g, "SESS_META_FILE", str(tmp_path / "_sessions_meta.json"))
        monkeypatch.setattr(g, "_SESS_LAST_SIG", None)
        sid = "test-sig"
        g.SESSIONS[sid] = deque([{"role": "assistant", "content": "ans", "reasoning": "r1"}], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 1, "name": "Keep"}
        g._sess_persist()
        d1 = json.load(open(tmp_path / "_sessions.json", encoding="utf-8"))
        assert d1[sid][0].get("reasoning") == "r1"
        g.SESSIONS[sid][0]["reasoning"] = "r2-longer"
        g._sess_persist()
        d2 = json.load(open(tmp_path / "_sessions.json", encoding="utf-8"))
        assert d2[sid][0].get("reasoning") == "r2-longer"
        meta = json.load(open(tmp_path / "_sessions_meta.json", encoding="utf-8"))
        assert meta[sid].get("name") == "Keep"
    finally:
        g.SESSIONS.clear(); g.SESSIONS.update(s_sess)
        g.SESS_META.clear(); g.SESS_META.update(s_meta)
        monkeypatch.setattr(g, "SESSION_FILE", old_file)
        monkeypatch.setattr(g, "SESS_META_FILE", old_meta_file)
        monkeypatch.setattr(g, "_SESS_LAST_SIG", old_sig)
