"""Edit-and-resend backend (/message/edit) + per-hunk preview HTTP (/change/hunks)."""
import difflib
import json
import threading
import urllib.error
import urllib.request
from collections import deque
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


def _seed(sid, msgs):
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque([dict(m) for m in msgs], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": len(msgs)}


def test_sess_edit_message_replaces_user_and_truncates(monkeypatch):
    sid = "sid-edit-1"
    _seed(sid, [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "answer one"},
        {"role": "user", "content": "second"},
        {"role": "assistant", "content": "answer two"},
    ])
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_meta_save", lambda *a, **k: None)
    try:
        r = g._sess_edit_message(sid, 0, "  first edited  ")
        assert r["ok"] is True, r
        assert r["index"] == 0 and r["count"] == 1 and r["removed"] == 3
        assert r["message"]["content"] == "first edited" and r["message"]["edited"] is True
        cur = list(g.SESSIONS[sid])
        assert len(cur) == 1
        assert cur[0]["content"] == "first edited" and cur[0].get("edited") is True
        assert len(r["messages"]) == 1 and r["messages"][0]["content"] == "first edited"
        # edit the last user message after re-seeding: attachments replaceable
        _seed(sid, [
            {"role": "user", "content": "a"},
            {"role": "assistant", "content": "b"},
            {"role": "user", "content": "c", "attachments": [{"name": "old.txt"}]},
        ])
        r2 = g._sess_edit_message(sid, 2, "c2", files=[{"filename": "new.txt", "mime": "text/plain", "local_url": "x"}])
        assert r2["ok"] is True and r2["count"] == 3 and r2["removed"] == 0
        assert list(g.SESSIONS[sid])[2]["attachments"] == [{"filename": "new.txt", "mime": "text/plain"}]
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


def test_sess_edit_message_validation():
    sid = "sid-edit-val"
    _seed(sid, [
        {"role": "user", "content": "u"},
        {"role": "assistant", "content": "a"},
    ])
    try:
        assert g._sess_edit_message(sid, 1, "x")["ok"] is False  # assistant message
        assert g._sess_edit_message(sid, 9, "x")["ok"] is False  # out of range
        assert g._sess_edit_message(sid, -1, "x")["ok"] is False
        assert g._sess_edit_message(sid, True, "x")["ok"] is False
        assert g._sess_edit_message(sid, 0, "   ")["ok"] is False
        assert g._sess_edit_message(sid, 0, None)["ok"] is False
        assert g._sess_edit_message(sid, 0, "x" * 100001)["ok"] is False
        assert g._sess_edit_message(sid, 0, "ok", files="not-list")["ok"] is False
        assert g._sess_edit_message("missing-sid", 0, "x")["ok"] is False
        assert len(list(g.SESSIONS[sid])) == 2  # untouched
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


@pytest.fixture
def edit_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_meta_save", lambda *a, **k: None)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _post(port, path, body, token="tok"):
    data = json.dumps(body).encode("utf-8")
    headers = {"X-Token": token, "Content-Type": "application/json"}
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _post_err(port, path, body, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _post(port, path, body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_message_edit_http_and_hunk_endpoints(edit_server, tmp_path):
    sid = "sid-edit-http"
    _seed(sid, [
        {"role": "user", "content": "hi"},
        {"role": "assistant", "content": "hello"},
        {"role": "user", "content": "bye"},
        {"role": "assistant", "content": "cya"},
    ])
    try:
        r = _post(edit_server, "/message/edit", {"sid": sid, "index": 0, "text": "hi again"})
        assert r["ok"] is True and r["count"] == 1 and r["removed"] == 3
        assert list(g.SESSIONS[sid])[0]["content"] == "hi again"
        code, er = _post_err(edit_server, "/message/edit", {"sid": sid, "index": 5, "text": "x"})
        assert code == 400 and er["ok"] is False
        code, er = _post_err(edit_server, "/message/edit", {"index": 0, "text": "x"})
        assert code == 400
        code, er = _post_err(edit_server, "/message/edit", {"sid": sid, "index": 0, "text": ""})
        assert code == 400

        # two-hunk diff on a file under /tmp (pytest tmp_path)
        target = tmp_path / "sample.txt"
        orig = ["line %02d" % i for i in range(1, 41)]
        target.write_text("\n".join(orig) + "\n", encoding="utf-8")
        mod = list(orig)
        mod[0] = "line 01 changed"
        mod[35] = "line 36 changed"
        diff = "".join(difflib.unified_diff([x + "\n" for x in orig], [x + "\n" for x in mod],
                                            fromfile="a/" + str(target),
                                            tofile="b/" + str(target), n=2))
        pv = _post(edit_server, "/change/hunks", {"patch": diff})
        assert pv["ok"] is True and pv["count"] == 2
        assert [h["index"] for h in pv["hunks"]] == [0, 1]
        assert all(h["file"].endswith("sample.txt") for h in pv["hunks"])
        assert pv["hunks"][0]["adds"] == 1 and pv["hunks"][0]["dels"] == 1
        code, er = _post_err(edit_server, "/change/hunks", {"patch": ""})
        assert code == 400
        # apply only hunk 1
        ap = _post(edit_server, "/change/apply", {"patch": diff, "select": [1]})
        assert ap["ok"] is True, ap
        assert ap["applied"] == [1] and 0 in ap["rejected"] or 0 in ap.get("skipped", [])
        txt = target.read_text(encoding="utf-8")
        assert "line 01\n" in txt and "line 36 changed\n" in txt
        # explicit empty selection is rejected (not treated as "all")
        code, er = _post_err(edit_server, "/change/apply", {"patch": diff, "select": []})
        assert code == 400 and "no hunks" in er["err"]
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


def test_edit_prunes_stale_rewind_snapshots(tmp_path, monkeypatch):
    sid = "sid-edit-rewind"
    monkeypatch.setattr(g, "_REWIND_DIR", str(tmp_path / "_rewind"))
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
    monkeypatch.setattr(g, "_sess_meta_save", lambda *a, **k: None)
    _seed(sid, [
        {"role": "user", "content": "u0"},
        {"role": "assistant", "content": "a0"},
        {"role": "user", "content": "u1"},
        {"role": "assistant", "content": "a1"},
    ])
    recs = [
        {"messages_len": 0, "turn_index": 0},
        {"messages_len": 2, "turn_index": 1},
        {"messages_len": 4, "turn_index": 2},
    ]
    g._rewind_save(sid, recs)
    assert len(g._rewind_load(sid)) == 3
    try:
        r = g._sess_edit_message(sid, 2, "u1 edited")
        assert r["ok"] is True and r["count"] == 3 and r["removed"] == 1
        kept = g._rewind_load(sid)
        assert [x["messages_len"] for x in kept] == [0, 2]  # len 4 snapshot (discarded tail) pruned
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)
