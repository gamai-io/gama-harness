# -*- coding: utf-8 -*-
import sys
import time
from gama_mcp_stdio import MCPStdio, MCPManager

SRV = '''import sys,json
def send(x): print(json.dumps(x),flush=True)
N={"jsonrpc":"2.0","method":"notifications/tools/list_changed","params":{"k":1}}
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{},"serverInfo":{"name":"fake"}}})
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[{"name":"echo","description":"e","inputSchema":{"type":"object"}}]}})
 elif m=="tools/call":
  send(N)
  send({"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps({"ok":True,"echo":d["params"]["arguments"].get("x")})}]}})
  send(N)
'''


def _kill(m):
    with m.lock:
        m._killed = True
        m._teardown_locked()


def test_notifications_captured_and_calls_ok(tmp_path):
    srv = tmp_path / "srv.py"
    srv.write_text(SRV)
    m = MCPStdio("fake", [sys.executable, str(srv)], timeout=5)
    try:
        assert m.call("echo", {"x": "a"}).get("echo") == "a"
        assert m.call("echo", {"x": "b"}).get("echo") == "b"
        time.sleep(0.3)
        got = m.drain_notifications()
        assert len(got) == 4
        assert got[0]["method"] == "notifications/tools/list_changed"
        assert got[0]["params"] == {"k": 1} and got[0]["server"] == "fake" and "ts" in got[0]
        assert m.drain_notifications() == []
    finally:
        _kill(m)


def test_manager_drain(tmp_path):
    srv = tmp_path / "srv.py"
    srv.write_text(SRV)
    m = MCPStdio("fake", [sys.executable, str(srv)], timeout=5)
    try:
        assert m.call("echo", {"x": "a"}).get("echo") == "a"
        time.sleep(0.3)
        mgr = MCPManager(servers={})
        mgr.servers["fake"] = m
        got = mgr.drain_notifications()
        assert len(got) == 2 and m.notifications == []
    finally:
        _kill(m)
