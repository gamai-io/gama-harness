# -*- coding: utf-8 -*-
import json
import subprocess
import sys

import gama_acp as acp
import gama_codex_exec as cx


class Capture:
    def __init__(self):
        self.calls = []

    def result(self, rid, payload):
        self.calls.append(("result", rid, payload))

    def error(self, rid, code, message, data=None):
        self.calls.append(("error", rid, code, message, data))

    def notify(self, method, params):
        self.calls.append(("notify", method, params))


def test_acp_capability_matrix(monkeypatch):
    cap = Capture()
    monkeypatch.setattr(acp, "OUT", cap)
    acp.m_initialize(1, {"protocolVersion": 1})
    kind, rid, res = cap.calls[-1]
    assert kind == "result" and rid == 1
    assert res["protocolVersion"] == 1
    ac = res["agentCapabilities"]
    assert ac["loadSession"] is True
    assert ac["promptCapabilities"]["image"] is True
    assert ac["promptCapabilities"]["audio"] is False
    assert ac["sessionCapabilities"]["list"] is True
    assert res["agentInfo"]["name"] == "GAMA Harness" and res["agentInfo"]["version"]
    assert {"initialize", "session/new", "session/list", "session/load",
            "session/prompt", "session/cancel"} <= set(acp.METHODS)
    acp.m_session_new(2, "invalid")
    assert cap.calls[-1][0] == "error" and cap.calls[-1][2] == -32602
    acp.m_session_cancel(3, {"sessionId": "missing"})
    assert cap.calls[-1][0] == "error" and cap.calls[-1][2] == -32602


def test_acp_selftest_cli():
    r = subprocess.run([sys.executable, "gama_acp.py", "--selftest"],
                       capture_output=True, text=True, timeout=30,
                       cwd=__import__("pathlib").Path(acp.__file__).parent)
    assert r.returncode == 0
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out.get("ok") is True and out.get("protocolVersion") == 1


def test_codex_exec_jsonl_parse_convert_roundtrip():
    sample = "\n".join([
        json.dumps({"type": "thread.started", "thread_id": "t9"}),
        json.dumps({"type": "item.started", "item": {"id": "c1", "type": "command_execution",
                                                     "command": "pytest -q", "status": "in_progress"}}),
        json.dumps({"type": "item.completed", "item": {"id": "c1", "type": "command_execution",
                                                       "command": "pytest -q", "aggregated_output": "1 passed",
                                                       "exit_code": 0, "status": "completed"}}),
        json.dumps({"type": "item.completed", "item": {"id": "m1", "type": "agent_message", "text": "done"}}),
        json.dumps({"type": "turn.completed", "usage": {"input_tokens": 12, "output_tokens": 3}}),
    ])
    s = cx.parse_jsonl(sample)
    assert s["ok"] and s["thread_id"] == "t9" and s["final_message"] == "done"
    assert s["tool_calls"] and s["tool_calls"][0]["exit_code"] == 0
    assert s["usage"]["input_tokens"] == 12
    gm = cx.translate_to_gamacode(sample)
    assert [e["type"] for e in gm].count("gama_text") == 1
    assert any(e["type"] == "tool_use" for e in gm)
    assert any(e["type"] == "tool_result" and e["ok"] for e in gm)
    codex = cx.from_gamacode_events(gm, thread_id="t9", usage=s["usage"])
    s2 = cx.parse_jsonl(cx.to_jsonl(codex))
    assert s2["final_message"] == "done" and s2["usage"].get("output_tokens") == 3
    assert cx.parse_jsonl("not-json\n")["ok"] is False
