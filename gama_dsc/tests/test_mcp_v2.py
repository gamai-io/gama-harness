# -*- coding: utf-8 -*-
import json
import sys
import time

import gama_mcp_stdio as ms
import gama_mcp_bridge as mb
from gama_mcp_stdio import MCPStdio, MCPManager


def _write_srv(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body)
    return [sys.executable, str(p)]


def test_mcp_protocol_negotiation_and_discovery(tmp_path):
    cmd = _write_srv(tmp_path, "modern.py", '''import sys,json
def send(x): print(json.dumps(x),flush=True)
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":d.get("params",{}).get("protocolVersion"),"capabilities":{"tools":{},"resources":{},"prompts":{}},"serverInfo":{"name":"modern","version":"1"},"instructions":"hello"}})
 elif m=="notifications/initialized": pass
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[{"name":"echo","description":"e","inputSchema":{"type":"object"}}]}})
 elif m=="resources/list": send({"jsonrpc":"2.0","id":rid,"result":{"resources":[{"uri":"file:///a","name":"a"}]}})
 elif m=="prompts/list": send({"jsonrpc":"2.0","id":rid,"result":{"prompts":[{"name":"sum","description":"s"}]}})
 elif m=="ping": send({"jsonrpc":"2.0","id":rid,"result":{}})
''')
    m = MCPStdio("modern", cmd, timeout=5)
    try:
        with m.lock:
            m._spawn()
        assert m.protocol_version == "2025-11-25"
        assert m.protocol_requested == "2025-11-25"
        assert set(m.server_capabilities) >= {"tools", "resources", "prompts"}
        assert m.server_info.get("name") == "modern"
        assert m.instructions == "hello"
        assert [t["name"] for t in m.tools] == ["echo"]
        assert m.resources_cache and m.resources_cache[0]["uri"] == "file:///a"
        assert m.prompts_cache and m.prompts_cache[0]["name"] == "sum"
        assert m.supports("resources") is True
        assert m.supports("sampling") is False
        info = m.info()
        assert info["protocol_version"] == "2025-11-25" and info["cached_tools"] is False
    finally:
        with m.lock:
            m._killed = True
            m._teardown_locked()


def test_mcp_protocol_downgrade_retry_on_unsupported(tmp_path):
    cmd = _write_srv(tmp_path, "legacy.py", '''import sys,json
def send(x): print(json.dumps(x),flush=True)
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize":
  pv=d.get("params",{}).get("protocolVersion")
  if pv!="2024-11-05": send({"jsonrpc":"2.0","id":rid,"error":{"code":-32602,"message":"Unsupported protocol version"}})
  else: send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{},"serverInfo":{"name":"legacy"}}})
 elif m=="notifications/initialized": pass
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[{"name":"old","description":"o","inputSchema":{"type":"object"}}]}})
''')
    m = MCPStdio("legacy", cmd, timeout=5)
    try:
        with m.lock:
            m._spawn()
        assert m.protocol_version == "2024-11-05"
        assert [t["name"] for t in m.tools] == ["old"]
        assert m.supports("resources") is None
    finally:
        with m.lock:
            m._killed = True
            m._teardown_locked()


def test_mcp_capability_guard_and_rpc_error(tmp_path):
    cmd = _write_srv(tmp_path, "guard.py", '''import sys,json
def send(x): print(json.dumps(x),flush=True)
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2025-11-25","capabilities":{"tools":{}},"serverInfo":{"name":"guard"}}})
 elif m=="notifications/initialized": pass
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[]}})
 elif m in ("resources/list","prompts/list"): send({"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":"Method not found"}})
''')
    m = MCPStdio("guard", cmd, timeout=5)
    try:
        r = m.resources_list()
        assert r["ok"] is False and r["kind"] == "unsupported"
        assert "resources" in r["err"]
        p = m.prompts_list()
        assert p["ok"] is False and p["kind"] == "unsupported"
    finally:
        with m.lock:
            m._killed = True
            m._teardown_locked()


def test_mcp_manager_offline_cache_skills_and_all_fail(tmp_path, monkeypatch):
    cache = tmp_path / "mcp_tools.json"
    monkeypatch.setenv("GAMA_MCP_TOOL_CACHE", str(cache))
    counter = tmp_path / "runs.txt"
    cmd = _write_srv(tmp_path, "srv.py", '''import sys,json,os
cf = %r
try: n = int(open(cf).read().strip() or 0)
except Exception: n = 0
n += 1
open(cf, "w").write(str(n))
if n == 2:  # simulate a dropped/offline server on the next start
    sys.exit(1)
def send(x): print(json.dumps(x),flush=True)
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2025-11-25","capabilities":{"tools":{},"prompts":{}},"serverInfo":{"name":"s"}}})
 elif m=="notifications/initialized": pass
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[{"name":"echo","description":"e","inputSchema":{"type":"object"}}]}})
 elif m=="tools/call": send({"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps({"ok":True,"echo":d.get("params",{}).get("arguments",{}).get("x")})}]}})
 elif m=="prompts/list": send({"jsonrpc":"2.0","id":rid,"result":{"prompts":[{"name":"summarize","description":"d"}]}})
 elif m=="prompts/get": send({"jsonrpc":"2.0","id":rid,"result":{"messages":[{"role":"user","content":{"type":"text","text":"hi"}}]}})
 elif m=="ping": send({"jsonrpc":"2.0","id":rid,"result":{}})
''' % str(counter))
    mgr = MCPManager(servers={"good": (cmd, {})})
    try:
        mgr.start(blocking=True)
        assert "echo" in mgr.tool_map
        assert cache.exists()
        sk = mgr.skills_list()
        assert sk["ok"] and sk["count"] == 1
        assert sk["skills"][0]["name"] == "good:summarize"
        sg = mgr.skill_get("good:summarize")
        assert sg["ok"] and sg["result"]["messages"][0]["role"] == "user"
        st = mgr.status(deep=False)
        assert st["good"]["protocol_version"] == "2025-11-25"
        assert "prompts" in st["good"]["capabilities"]
        assert MCPManager._tool_cache_for("good", cmd, {})  # keyed by command+env
        assert MCPManager._tool_cache_for("good", [sys.executable, "-c", "pass"], {}) == []
    finally:
        mgr.stop()

    # offline server registers cached tool catalog and reconnects lazily on next call
    mgr2 = MCPManager(servers={"good": (cmd, {})})
    try:
        mgr2.start(blocking=True)
        assert mgr2.tool_map.get("echo") == "good"
        assert any(d["function"]["name"] == "echo" for d in mgr2.defs())
        st2 = mgr2.status(deep=False)
        assert st2["good"]["alive"] is False and st2["good"]["cached_tools"] is True
        with mgr2.servers["good"].lock:
            assert mgr2.servers["good"].cached_tools is True
        rc = mgr2.call("echo", {"x": "reconnected"}, timeout=5)
        assert rc.get("ok") and rc.get("echo") == "reconnected"
    finally:
        mgr2.stop()

    # explicit capabilities without resources/prompts -> skipped, all skipped means ok false
    cmd2 = _write_srv(tmp_path, "tools_only.py", '''import sys,json
def send(x): print(json.dumps(x),flush=True)
for line in sys.stdin:
 try: d=json.loads(line)
 except Exception: continue
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2025-11-25","capabilities":{"tools":{}},"serverInfo":{"name":"t"}}})
 elif m=="notifications/initialized": pass
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[]}})
 elif m=="ping": send({"jsonrpc":"2.0","id":rid,"result":{}})
''')
    mgr3 = MCPManager(servers={"t": (cmd2, {})})
    try:
        mgr3.start(blocking=True)
        r = mgr3.resources_list()
        assert r["ok"] is False and r["skipped"] == ["t"]
        p = mgr3.prompts_list()
        assert p["ok"] is False and p["skipped"] == ["t"]
        rr = mgr3.resource_read("file:///nope")
        assert rr["ok"] is False and rr["kind"]
        pg = mgr3.prompt_get("nope")
        assert pg["ok"] is False and pg["kind"]
        assert mgr3.resource_read("file:///x", server="missing")["kind"] == "not_found"
        assert mgr3.prompt_get("x", server="missing")["kind"] == "not_found"
    finally:
        mgr3.stop()


def test_bridge_forwards_timeout_and_skills(monkeypatch):
    calls = {}
    class FakeMgr:
        tool_map = {"echo": "srv"}
        def call(self, name, args, timeout=180):
            calls["timeout"] = timeout
            return {"ok": True, "echo": args.get("x"), "timeout": timeout}
        def skills_list(self, timeout=None):
            calls["skills_timeout"] = timeout
            return {"ok": True, "count": 0, "skills": []}
        def resources_list(self, timeout=None):
            calls["res_timeout"] = timeout
            return {"ok": True, "count": 0, "resources": []}
    old_cb = dict(mb._CB)
    try:
        mb._CB["exec_tool"] = lambda *a, **k: {"ok": True}
        mb._CB["mcp_mgr"] = lambda: FakeMgr()
        r = mb.call("echo", {"x": 1}, route="stdio", timeout=7, no_cache=True)
        assert r["ok"] is True and calls["timeout"] == 7
        assert mb.skills_list(timeout=3)["ok"] is True and calls["skills_timeout"] == 3
        assert mb.resources_list(timeout=4)["ok"] is True and calls["res_timeout"] == 4
    finally:
        mb._CB.clear()
        mb._CB.update(old_cb)
