"""Share links management HTTP: GET /session/shares + POST /session/share/revoke."""
import json
import threading
import urllib.error
import urllib.request
from collections import deque
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def share_server(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_SHARES", {})
    monkeypatch.setattr(g, "_SHARES_FILE", str(tmp_path / "_shares.json"))
    monkeypatch.setattr(g, "_sess_persist", lambda *a, **k: None)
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


def _req(port, path, method="GET", body=None, token="tok"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"X-Token": token}
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data,
                                 headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, method="GET", body=None, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(port, path, method=method, body=body, token=token)
    return ei.value.code, json.loads(ei.value.read().decode("utf-8"))


def test_share_list_and_revoke_flow(share_server):
    port = share_server
    sid = "sid-share-ux"
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque([
            {"role": "user", "content": "hello share"},
            {"role": "assistant", "content": "shared answer"},
        ], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 2}
    try:
        # initially empty
        l0 = _req(port, "/session/shares?sid=" + sid)
        assert l0.get("ok") is True and l0.get("count") == 0
        # create two links
        c1 = _req(port, "/session/share", "POST", {"sid": sid, "ttl_s": 3600})
        c2 = _req(port, "/session/share", "POST", {"sid": sid, "ttl_s": 86400})
        assert c1.get("ok") is True and c1.get("token") and c1.get("url", "").startswith("/share/")
        assert c2.get("ok") is True
        l1 = _req(port, "/session/shares?sid=" + sid)
        assert l1.get("ok") is True and l1.get("count") == 2
        toks = {x.get("token") for x in l1.get("shares") or []}
        assert toks == {c1["token"], c2["token"]}
        row = [x for x in l1["shares"] if x["token"] == c1["token"]][0]
        assert row["url"] == "/share/" + c1["token"] + "/view"
        assert row["ttl_s"] == 3600 and row["expires"] > row["created"] and row["active"] is True
        # link works via lookup before revoke
        lk = g._share_lookup(c1["token"])
        assert lk and lk.get("ok") is True and lk.get("sid") == sid
        # revoke one
        rv = _req(port, "/session/share/revoke", "POST", {"sid": sid, "token": c1["token"]})
        assert rv.get("ok") is True and rv.get("revoked") == 1
        assert g._share_lookup(c1["token"]) is None
        l2 = _req(port, "/session/shares?sid=" + sid)
        assert l2.get("count") == 1
        assert l2["shares"][0]["token"] == c2["token"]
        # revoke unknown -> 404
        code, er = _err(port, "/session/share/revoke", "POST", {"sid": sid, "token": "no-such"})
        assert code == 404
        # validation/auth
        code, er = _err(port, "/session/share/revoke", "POST", {"sid": sid})
        assert code == 400
        code, er = _err(port, "/session/shares", "GET", token="bad")
        assert code == 401
        code, er = _err(port, "/session/shares")
        assert code == 400
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)


def test_expired_share_removed_on_lookup_and_list(share_server, monkeypatch):
    port = share_server
    sid = "sid-share-exp"
    import time as _t
    with g.SESSIONS_LOCK:
        g.SESSIONS[sid] = deque([{"role": "user", "content": "x"}], maxlen=g.HIST_MAX)
        g.SESS_META[sid] = {"ts": 1, "n": 1}
    try:
        g._SHARES["expiredtok123456"] = {"sid": sid, "ts": _t.time() - 7200,
                                         "exp": _t.time() - 3600, "owner": ""}
        assert g._share_lookup("expiredtok123456") is None
        assert "expiredtok123456" not in g._SHARES  # lookup cleaned it
        g._SHARES["expiredtok999999"] = {"sid": sid, "ts": _t.time() - 7200,
                                         "exp": _t.time() - 3600, "owner": ""}
        lst = _req(port, "/session/shares?sid=" + sid)
        assert lst.get("ok") is True and lst.get("count") == 0
        assert "expiredtok999999" not in g._SHARES
    finally:
        with g.SESSIONS_LOCK:
            g.SESSIONS.pop(sid, None)
            g.SESS_META.pop(sid, None)
