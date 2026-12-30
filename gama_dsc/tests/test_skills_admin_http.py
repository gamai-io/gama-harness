"""Skills management HTTP endpoints: GET /skills/list|get, POST /skills/create|delete."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


@pytest.fixture
def skills_server(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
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


def test_skills_http_crud(skills_server, tmp_path):
    port = skills_server
    proj = tmp_path / "proj"
    proj.mkdir()
    q = "?cwd=" + urllib.parse.quote(str(proj))
    cr = _req(port, "/skills/create", "POST", {
        "name": "proj-skill", "description": "Project helper",
        "body": "Do the steps.", "scope": "project", "cwd": str(proj)})
    assert cr.get("ok") is True and cr.get("name") == "proj-skill"
    assert str(proj / ".gama" / "skills" / "proj-skill" / "SKILL.md") == cr.get("path")
    lst = _req(port, "/skills/list" + q)
    assert lst.get("ok") is True and lst.get("count") == 1
    sk = lst["skills"][0]
    assert sk["name"] == "proj-skill" and sk["description"] == "Project helper"
    assert sk["source"] == "project"
    assert any(d.get("source") == "project" for d in lst.get("dirs") or [])
    got = _req(port, "/skills/get?name=PROJ-SKILL&cwd=" + urllib.parse.quote(str(proj)))
    assert got.get("ok") is True and "Do the steps." in got.get("body", "")
    # duplicate create without overwrite fails
    code, er = _err(port, "/skills/create", "POST", {
        "name": "proj-skill", "description": "x", "body": "y", "scope": "project", "cwd": str(proj)})
    assert code == 400 and er.get("ok") is False
    # overwrite works
    cr2 = _req(port, "/skills/create", "POST", {
        "name": "proj-skill", "description": "x", "body": "updated", "scope": "project",
        "cwd": str(proj), "overwrite": True})
    assert cr2.get("ok") is True
    got2 = _req(port, "/skills/get?name=proj-skill&cwd=" + urllib.parse.quote(str(proj)))
    assert "updated" in got2.get("body", "")
    # user scope
    ucr = _req(port, "/skills/create", "POST", {
        "name": "user-skill", "description": "User helper", "body": "b", "scope": "user"})
    assert ucr.get("ok") is True
    ulst = _req(port, "/skills/list" + q)
    assert ulst.get("count") == 2
    assert {s["name"] for s in ulst["skills"]} == {"proj-skill", "user-skill"}
    # validation + missing
    code, er = _err(port, "/skills/create", "POST", {"name": "../evil", "body": "b", "scope": "project", "cwd": str(proj)})
    assert code == 400
    code, er = _err(port, "/skills/get?name=no-such-skill")
    assert code == 404
    code, er = _err(port, "/skills/list", token="bad")
    assert code == 401
    # delete project + user
    dl = _req(port, "/skills/delete", "POST", {"name": "proj-skill", "scope": "project", "cwd": str(proj)})
    assert dl.get("ok") is True
    dl2 = _req(port, "/skills/delete", "POST", {"name": "user-skill", "scope": "user"})
    assert dl2.get("ok") is True
    assert _req(port, "/skills/list" + q).get("count") == 0
