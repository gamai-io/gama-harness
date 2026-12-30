"""Permissions UI backend: permission_pattern in ask result, GET /permissions overview, add/remove/mode."""
import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


def test_ask_result_permission_pattern_safe_candidates():
    r = g._policy_ask_result("shell", "rule", managed=False, args={"cmd": "git status"})
    assert r.get("ok") is False and r.get("needs_approval") is True
    assert r.get("permission_pattern") == "shell:git status"
    bad = g._policy_ask_result("shell", "rule", args={"cmd": "rm -rf /"})
    assert "permission_pattern" not in bad
    fs = g._policy_ask_result("fs_write", "rule", args={"path": "/tmp/x.txt"})
    assert fs.get("permission_pattern") == "fs_write:/tmp/x.txt"
    ws = g._policy_ask_result("web_search", "rule", args={"query": "docs"})
    assert ws.get("permission_pattern") == "web_search:docs"
    noargs = g._policy_ask_result("web_search", "rule", args={})
    assert noargs.get("permission_pattern") == "web_search:*"


@pytest.fixture
def perm_server_real(tmp_path, monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_PERM_FILE", str(tmp_path / "permissions.json"))
    monkeypatch.setattr(g, "_perm_project", lambda: str(tmp_path / "proj"))
    (tmp_path / "proj").mkdir()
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
    if token:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    with pytest.raises(urllib.error.HTTPError) as ei:
        urllib.request.urlopen(req, timeout=10)
    raise ei.value


def test_permissions_overview_and_mutations(perm_server_real):
    sid = "sid-perm-ui"
    ov = _req(perm_server_real, "/permissions?sid=" + sid)
    assert ov.get("ok") is True
    assert ov.get("modes") == ["default", "plan", "ask", "acceptEdits", "yolo"]
    assert isinstance(ov.get("session"), list) and isinstance(ov.get("project"), dict)
    assert "policy_rules" in ov and "file" in ov
    # mode change
    mr = _req(perm_server_real, "/permissions/mode", "POST", {"sid": sid, "mode": "ask"})
    assert mr.get("ok") is True and mr.get("mode") == "ask"
    ov2 = _req(perm_server_real, "/permissions?sid=" + sid)
    assert ov2.get("mode") == "ask"
    # invalid mode rejected
    with pytest.raises(urllib.error.HTTPError) as ei:
        _req(perm_server_real, "/permissions/mode", "POST", {"sid": sid, "mode": "nope"})
    assert ei.value.code == 400
    # add session pattern via UI endpoint
    add = _req(perm_server_real, "/permissions/add", "POST",
               {"sid": sid, "pattern": "shell:git status", "scope": "session"})
    assert add.get("ok") is True
    ov3 = _req(perm_server_real, "/permissions?sid=" + sid)
    assert any(x.get("pattern") == "shell:git status" for x in ov3.get("session") or [])
    # add project pattern
    addp = _req(perm_server_real, "/permissions/add", "POST",
                {"sid": sid, "pattern": "fs_read:/tmp/x", "scope": "project"})
    assert addp.get("ok") is True
    ov4 = _req(perm_server_real, "/permissions?sid=" + sid)
    assert "fs_read:/tmp/x" in ov4["project"]["patterns"]
    # remove them
    rm1 = _req(perm_server_real, "/permissions/remove", "POST",
               {"sid": sid, "pattern": "shell:git status", "scope": "session"})
    assert rm1.get("ok") is True
    rm2 = _req(perm_server_real, "/permissions/remove", "POST",
               {"sid": sid, "pattern": "fs_read:/tmp/x", "scope": "project"})
    assert rm2.get("ok") is True
    ov5 = _req(perm_server_real, "/permissions?sid=" + sid)
    assert not any(x.get("pattern") == "shell:git status" for x in ov5.get("session") or [])
    assert "fs_read:/tmp/x" not in ov5.get("project", {}).get("patterns", [])
    # invalid sid rejected
    with pytest.raises(urllib.error.HTTPError) as ei2:
        _req(perm_server_real, "/permissions?sid=bad%2Fsid")
    assert ei2.value.code == 400
    # auth required
    with pytest.raises(urllib.error.HTTPError) as ei3:
        _req(perm_server_real, "/permissions", token="")
    assert ei3.value.code == 401
