# -*- coding: utf-8 -*-
import io
import json

import gama_headless_events as he


def test_headless_writer_validate_and_convert():
    buf = io.StringIO()
    w = he.EventWriter(buf, session_id="s1")
    w.start()
    w.emit("text_delta", text="hi")
    w.emit("tool_use", tool="fs_read", args={"path": "/x"})
    w.emit("tool_result", tool="fs_read", ok=True)
    w.emit("usage", usage={"input_tokens": 3})
    w.emit("done", status="ok")
    rep = he.validate_stream(buf.getvalue())
    assert rep["ok"] and rep["count"] == 6 and rep["types"]["tool_use"] == 1
    bad = he.validate_stream('{"schema":"gama-headless-jsonl-v1","seq":1,"ts":1,"type":"nope"}\n')
    assert bad["ok"] is False and bad["errors"]
    seq_bad = he.validate_stream("\n".join([
        json.dumps(he.format_event("session_start", seq=1, session_id="s")),
        json.dumps(he.format_event("done", seq=3, status="ok"))]) + "\n")
    assert seq_bad["ok"] is False
    conv = he.from_gamacode_events([{"type": "gama_text", "text": "x"},
                                    {"type": "tool_use", "tool": "shell", "args": {"cmd": "ls"}},
                                    {"type": "usage", "usage": {"input_tokens": 1}},
                                    {"type": "done", "status": "ok"}], session_id="s2")
    rep2 = he.validate_stream("".join(json.dumps(e) + "\n" for e in conv))
    assert rep2["ok"] and rep2["count"] >= 4
    assert he.selftest()["ok"] is True
