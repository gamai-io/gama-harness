"""HTTP tests for /permissions/rules (gama_permissions store) and /todos editor API."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def ui_server(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(proj)
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_sess_isolation_on", lambda: False)
    monkeypatch.setattr(g, "_TODOS_DIR", str(tmp_path / "todos"))
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port, proj, home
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


def test_permissions_rules_list_add_remove(ui_server):
    port, proj, home = ui_server
    lst = _req(port, "/permissions/rules", "POST", {"action": "list"})
    assert lst.get("ok") is True and isinstance(lst.get("rules"), list)
    add = _req(port, "/permissions/rules", "POST", {
        "action": "add", "perm_action": "shell", "resource": "git *", "effect": "allow", "scope": "project"})
    assert add.get("ok") is True and add.get("rule", {}).get("action") == "shell"
    assert str(proj / ".gama" / "permissions.json") == add.get("path")
    addg = _req(port, "/permissions/rules", "POST", {
        "action": "add", "perm_action": "webfetch", "resource": "example.com/*", "effect": "ask", "scope": "global"})
    assert addg.get("ok") is True
    assert str(home / ".gama" / "permissions.json") == addg.get("path")
    lst2 = _req(port, "/permissions/rules", "POST", {"action": "list"})
    rules = {(r.get("action"), r.get("resource"), r.get("effect")) for r in lst2.get("rules") or []}
    assert ("shell", "git *", "allow") in rules
    assert ("webfetch", "example.com/*", "ask") in rules
    assert len(lst2.get("files") or []) >= 2
    # invalid effect rejected by module (ok false)
    bad = _req(port, "/permissions/rules", "POST", {
        "action": "add", "perm_action": "shell", "resource": "*", "effect": "nope"})
    assert bad.get("ok") is False
    # remove across scopes
    rm = _req(port, "/permissions/rules", "POST", {
        "action": "remove", "perm_action": "shell", "resource": "git *", "scope": "all"})
    assert rm.get("ok") is True and rm.get("removed") == 1
    lst3 = _req(port, "/permissions/rules", "POST", {"action": "list"})
    rules3 = {(r.get("action"), r.get("resource")) for r in lst3.get("rules") or []}
    assert ("shell", "git *") not in rules3 and ("webfetch", "example.com/*") in rules3


def test_todos_get_post_edit_flow(ui_server):
    port, _proj, _home = ui_server
    sid = "sid-todo-edit"
    w = _req(port, "/todos", "POST", {"sid": sid, "items": [
        {"text": "first", "done": False}, {"text": "second", "done": True}]})
    assert w.get("ok") is True and w.get("count") == 2 and w.get("done") == 1
    g1 = _req(port, "/todos?sid=" + sid)
    assert g1.get("ok") is True and [x["text"] for x in g1["items"]] == ["first", "second"]
    assert g1["items"][1]["done"] is True
    # toggle + add + remove
    t = _req(port, "/todos", "POST", {"sid": sid, "items": [
        {"text": "first", "done": True}, {"text": "second", "done": True}, {"text": "added", "done": False}]})
    assert t.get("ok") is True and t.get("count") == 3 and t.get("done") == 2
    g2 = _req(port, "/todos?sid=" + sid)
    assert g2["items"][0]["done"] is True and g2["items"][2]["text"] == "added"
    # clear
    c = _req(port, "/todos", "POST", {"sid": sid, "items": []})
    assert c.get("ok") is True and c.get("count") == 0
    assert _req(port, "/todos?sid=" + sid).get("count") == 0
    # validation + auth
    code, er = _err(port, "/todos", "POST", {"sid": sid, "items": "nope"})
    assert code == 400
    code, er = _err(port, "/todos", "POST", {"items": []})
    assert code == 400 and "sid" in er["err"]
    code, er = _err(port, "/todos?sid=" + sid, token="bad")
    assert code == 401
