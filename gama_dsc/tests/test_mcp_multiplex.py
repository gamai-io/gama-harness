# -*- coding: utf-8 -*-
import os, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from gama_mcp_stdio import MCPStdio


def test_mcp_stdio_multiplexes_concurrent_calls(tmp_path):
    srv = tmp_path / "srv.py"
    srv.write_text('''import sys,json,threading,time
def send(x): print(json.dumps(x),flush=True)
def handle(d):
 m=d.get("method"); rid=d.get("id")
 if m=="initialize": send({"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{},"serverInfo":{"name":"fake"}}})
 elif m=="notifications/initialized": pass
 elif m=="ping": send({"jsonrpc":"2.0","id":rid,"result":{}})
 elif m=="tools/list": send({"jsonrpc":"2.0","id":rid,"result":{"tools":[{"name":"echo","description":"e","inputSchema":{"type":"object"}}]}})
 elif m=="tools/call":
  a=d.get("params",{}).get("arguments",{})
  if a.get("slow"): time.sleep(float(a["slow"]))
  send({"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps({"ok":True,"echo":a.get("x")})}]}})
for line in sys.stdin:
 line=line.strip()
 if not line: continue
 try: d=json.loads(line)
 except Exception: continue
 threading.Thread(target=handle,args=(d,),daemon=True).start()
''')
    m = MCPStdio("fake", [sys.executable, str(srv)], timeout=5)
    try:
        assert m.call("echo", {"x": "first"}).get("echo") == "first"
        t = time.time()
        with ThreadPoolExecutor(max_workers=2) as ex:
            f1 = ex.submit(m.call, "echo", {"x": "slow", "slow": 0.3}, 5)
            f2 = ex.submit(m.call, "echo", {"x": "fast", "slow": 0.05}, 5)
            r1, r2 = f1.result(), f2.result()
        assert r1.get("echo") == "slow" and r2.get("echo") == "fast"
        assert time.time() - t < 0.5
    finally:
        with m.lock:
            m._killed = True
            m._teardown_locked()
