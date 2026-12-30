"""Memory management HTTP endpoints: GET /memory/list|get|search, POST /memory/save|delete."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def mem_server(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    monkeypatch.delenv("GAMA_MEMORY_DIR", raising=False)
    monkeypatch.setitem(g.CONFIG, "token", "tok")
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


def test_memory_http_crud_search(mem_server):
    port = mem_server
    sv = _req(port, "/memory/save", "POST", {"topic": "alpha", "content": "hello memory world"})
    assert sv.get("ok") is True and sv.get("name") == "alpha"
    lst = _req(port, "/memory/list")
    assert lst.get("ok") is True and lst.get("count") == 1
    assert lst["topics"][0]["name"] == "alpha"
    assert "file" not in lst["topics"][0] and "path" not in lst["topics"][0]  # no local path leak
    got = _req(port, "/memory/get?topic=alpha")
    assert got.get("ok") is True and "hello memory world" in got.get("content", "")
    # append mode
    ap = _req(port, "/memory/save", "POST", {"topic": "alpha", "content": "second line", "mode": "append"})
    assert ap.get("ok") is True
    got2 = _req(port, "/memory/get?topic=alpha")
    assert "hello memory world" in got2["content"] and "second line" in got2["content"]
    # search
    hits = _req(port, "/memory/search?q=second")
    assert hits.get("ok") is True and hits.get("count") == 1
    assert hits["hits"][0]["name"] == "alpha"
    # secrets rejected
    code, er = _err(port, "/memory/save", "POST",
                    {"topic": "leak", "content": "key sk-1234567890abcdefghij"})
    assert code == 400 and er.get("ok") is False
    # validation
    code, er = _err(port, "/memory/save", "POST", {"topic": "../evil", "content": "x"})
    assert code == 400
    code, er = _err(port, "/memory/get?topic=missing")
    assert code == 404
    code, er = _err(port, "/memory/list", token="bad")
    assert code == 401
    # delete requires confirm
    code, er = _err(port, "/memory/delete", "POST", {"topic": "alpha"})
    assert code == 400
    dl = _req(port, "/memory/delete", "POST", {"topic": "alpha", "confirm": True})
    assert dl.get("ok") is True and dl.get("trashed") is True
    assert "trashed_to" not in dl and "path" not in dl
    assert _req(port, "/memory/list").get("count") == 0
