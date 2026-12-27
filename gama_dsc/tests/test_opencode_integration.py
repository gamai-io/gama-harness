# -*- coding: utf-8 -*-
import json
import os
import stat
import time

import gama_harness as g


def test_parse_ndjson_text_session_cost():
    raw = (json.dumps({"type": "text", "part": {"text": "hello"}}) + "\n" +
           json.dumps({"type": "step_finish", "part": {"sessionID": "s-1", "cost": 0.01,
                                                       "tokens": {"input": 2, "output": 3}}}))
    p = g._opencode_parse_json_output(raw)
    assert p["text"] == "hello"
    assert p["session_id"] == "s-1"
    assert p["cost"] == 0.01


def test_opencode_cli_batch_and_tool_opencode(monkeypatch, tmp_path):
    exe = tmp_path / "opencode"
    exe.write_text('''#!/usr/bin/env python3
import sys, json, time
args = sys.argv[1:]
if "--version" in args:
    print("opencode v2.3.2"); sys.exit(0)
prompt = sys.stdin.read()
if "sleep" in prompt:
    time.sleep(0.3)
print(json.dumps({"type": "text", "part": {"text": "ok:" + prompt.strip()}}))
print(json.dumps({"type": "step_finish", "part": {"sessionID": "s1", "cost": 0.001}}))
''')
    os.chmod(exe, 0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ.get("PATH", ""))
    r = g.tool_opencode("hello", model="deepseek/deepseek-chat")
    assert r["ok"] and "ok:hello" in r["out"] and r["session_id"] == "s1"
    assert not g.tool_opencode("x", model="bad;rm -rf /")["ok"]
    t = time.time()
    b = g._opencode_cli({"action": "run_batch", "tasks": ["sleep 1", "sleep 2"], "max_workers": 2})
    assert b["ok"] and b["count"] == 2 and time.time() - t < 0.5
    assert [x["say"] for x in b["results"]] == ["ok:sleep 1", "ok:sleep 2"]
