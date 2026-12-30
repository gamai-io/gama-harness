"""HTTP contracts for MCP resources/prompts/skills browser endpoints (fake bridge)."""
import json
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import gama_harness as g


class FakeBridge:
    def __init__(self):
        self.calls = []

    def resources_list(self, timeout=None):
        self.calls.append(("resources_list", timeout))
        return {"ok": True, "count": 1, "servers": 1, "answered": 1,
                "resources": [{"uri": "file:///a.txt", "name": "a", "server": "s1",
                               "description": "A file", "mimeType": "text/plain"}],
                "errors": [], "skipped": []}

    def resource_read(self, uri, server="", timeout=None):
        self.calls.append(("resource_read", uri, server))
        if uri == "missing":
            return {"ok": False, "err": "resource not found", "errors": []}
        return {"ok": True, "uri": uri, "server": server or "s1",
                "result": {"contents": [{"uri": uri, "mimeType": "text/plain", "text": "hello resource"}]}}

    def prompts_list(self, timeout=None):
        self.calls.append(("prompts_list", timeout))
        return {"ok": True, "count": 1, "servers": 1, "answered": 1,
                "prompts": [{"name": "review", "server": "s1", "description": "Review code",
                             "arguments": [{"name": "code", "required": True}]}],
                "errors": [], "skipped": []}

    def prompt_get(self, name, args=None, server="", timeout=None):
        self.calls.append(("prompt_get", name, args, server))
        return {"ok": True, "name": name, "server": server or "s1",
                "result": {"messages": [{"role": "user",
                                         "content": {"type": "text", "text": "prompt " + name}}]}}

    def skills_list(self, timeout=None):
        self.calls.append(("skills_list", timeout))
        return {"ok": True, "count": 1,
                "skills": [{"name": "s1:review", "server": "s1", "prompt": "review",
                            "description": "Review code", "arguments": []}],
                "errors": [], "skipped": []}

    def skill_get(self, name, args=None, timeout=None):
        self.calls.append(("skill_get", name, args))
        return {"ok": True, "name": name, "result": {"messages": []}}


@pytest.fixture
def mcp_b_server(monkeypatch):
    monkeypatch.setitem(g.CONFIG, "token", "tok")
    monkeypatch.setattr(g, "_external_profile", lambda: False)
    fb = FakeBridge()
    monkeypatch.setattr(g, "_mcp_bridge", fb)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), g.HarnessHandler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        yield port, fb
    finally:
        srv.shutdown()
        srv.server_close()
        th.join(timeout=3)


def _get(port, path, token="tok"):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path),
                                 headers={"X-Token": token})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8"))


def _err(port, path, token="tok"):
    with pytest.raises(urllib.error.HTTPError) as ei:
        _get(port, path, token=token)
    return ei.value.code


def test_mcp_resources_list_and_read(mcp_b_server):
    port, fb = mcp_b_server
    out = _get(port, "/mcp/resources?timeout=5")
    assert out.get("ok") is True and out.get("count") == 1
    assert out["resources"][0]["uri"] == "file:///a.txt"
    assert fb.calls[0] == ("resources_list", 5.0)
    rd = _get(port, "/mcp/resource?uri=" + urllib.parse.quote("file:///a.txt", safe="") + "&server=s1")
    assert rd.get("ok") is True
    assert rd["result"]["contents"][0]["text"] == "hello resource"
    assert ("resource_read", "file:///a.txt", "s1") in fb.calls
    miss = _get(port, "/mcp/resource?uri=missing")
    assert miss.get("ok") is False and "not found" in miss.get("err", "")
    assert _err(port, "/mcp/resources", token="bad") == 401


def test_mcp_prompts_and_skills_endpoints(mcp_b_server):
    port, fb = mcp_b_server
    pl = _get(port, "/mcp/prompts")
    assert pl.get("ok") is True and pl["prompts"][0]["name"] == "review"
    args = json.dumps({"code": "print(1)"})
    pg = _get(port, "/mcp/prompt?name=review&server=s1&args=" + urllib.parse.quote(args))
    assert pg.get("ok") is True
    assert ("prompt_get", "review", {"code": "print(1)"}, "s1") in fb.calls
    # invalid args JSON -> empty args
    pg2 = _get(port, "/mcp/prompt?name=review&args=not-json")
    assert pg2.get("ok") is True
    assert ("prompt_get", "review", {}, "") in fb.calls
    sl = _get(port, "/mcp/skills")
    assert sl.get("ok") is True and sl["skills"][0]["name"] == "s1:review"
    sg = _get(port, "/mcp/skill?name=" + urllib.parse.quote("s1:review"))
    assert sg.get("ok") is True
    assert ("skill_get", "s1:review", {}) in fb.calls
    assert _err(port, "/mcp/prompts", token="bad") == 401
