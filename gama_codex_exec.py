#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Codex-compatible `codex exec --json` JSONL adapter (stdlib only).

Two-way interop:
  * parse_jsonl(raw)       -> summary of Codex exec JSONL events (agent messages, tool calls, usage, errors)
  * from_gamacode_events() -> Codex exec JSONL events from GAMACODE event dicts (gama_text/tool_use/tool_result/usage/error)
  * translate_to_gamacode()-> GAMACODE event dicts from Codex exec JSONL
  * to_jsonl(events)       -> newline-delimited JSON text

Tolerant to Codex CLI event variants (item.started/item.completed with nested item, plus
legacy top-level agent_message/error/usage fields). No network, no secrets printed.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

SCHEMA = "codex-exec-jsonl-v1"
_MAX_OUTPUT = 20000


def _clip(text, limit=_MAX_OUTPUT):
    text = str(text or "")
    if len(text) <= limit:
        return text
    return text[:limit] + "\n...[truncated %d chars]" % (len(text) - limit)


def parse_jsonl(raw):
    """Parse Codex exec JSONL text (or iterable of lines) into a compact summary."""
    out = {"ok": True, "schema": SCHEMA, "lines": 0, "events": [], "thread_id": "",
           "item_types": {}, "agent_messages": [], "final_message": "",
           "tool_calls": [], "usage": {}, "errors": [], "parse_errors": 0,
           "turn_completed": False}
    lines = raw.splitlines() if isinstance(raw, str) else list(raw or [])
    for line in lines:
        s = str(line or "").strip()
        if not s:
            continue
        try:
            ev = json.loads(s)
        except Exception:
            out["parse_errors"] += 1
            out["ok"] = False
            continue
        if not isinstance(ev, dict):
            out["parse_errors"] += 1
            out["ok"] = False
            continue
        out["lines"] += 1
        if len(out["events"]) < 20000:
            out["events"].append(ev)
        et = str(ev.get("type") or "")
        if et == "thread.started":
            out["thread_id"] = str(ev.get("thread_id") or ev.get("id") or out["thread_id"])
        if et in ("error", "turn.failed"):
            msg = ev.get("message") or ev.get("error") or (ev.get("item") or {}).get("message") or ""
            if isinstance(msg, dict):
                msg = msg.get("message") or json.dumps(msg, ensure_ascii=False)[:300]
            out["errors"].append(str(msg)[:500])
        if et == "turn.completed":
            out["turn_completed"] = True
            u = ev.get("usage")
            if isinstance(u, dict):
                out["usage"].update(u)
        item = ev.get("item") if isinstance(ev.get("item"), dict) else None
        if item:
            it = str(item.get("type") or "unknown")
            out["item_types"][it] = int(out["item_types"].get(it, 0)) + 1
            if it == "agent_message":
                txt = item.get("text") or item.get("content") or ""
                if isinstance(txt, list):
                    txt = "".join(str(x.get("text") or "") if isinstance(x, dict) else str(x) for x in txt)
                txt = str(txt or "")
                if txt and (et == "item.completed" or et in ("agent_message", "message")):
                    out["agent_messages"].append(txt)
                    out["final_message"] = txt
            elif it in ("command_execution", "file_change", "mcp_tool_call", "web_search", "todo_list"):
                st = str(item.get("status") or "")
                completed = (et == "item.completed") or (st in ("completed", "failed"))
                if it in ("command_execution", "mcp_tool_call", "file_change") and (completed or et == "item.started"):
                    rec = {"id": item.get("id") or item.get("call_id") or "",
                           "type": it, "status": st or ("completed" if completed else "in_progress")}
                    if it == "command_execution":
                        rec["command"] = item.get("command") or ""
                        if completed:
                            rec["exit_code"] = item.get("exit_code")
                            rec["output"] = _clip(item.get("aggregated_output") or item.get("output") or "")
                    else:
                        rec["name"] = item.get("name") or item.get("tool") or item.get("path") or ""
                        if completed:
                            rec["output"] = _clip(item.get("result") or item.get("output") or "")
                    if completed:
                        # merge with existing started record by id when available
                        _merged = False
                        if rec["id"]:
                            for _old in out["tool_calls"]:
                                if _old.get("id") == rec["id"]:
                                    _old.update(rec)
                                    _merged = True
                                    break
                        if not _merged:
                            out["tool_calls"].append(rec)
        elif et in ("agent_message", "message"):
            txt = str(ev.get("message") or ev.get("text") or ev.get("content") or "")
            if txt:
                out["agent_messages"].append(txt)
                out["final_message"] = txt
        elif et == "usage" and isinstance(ev.get("usage"), dict):
            out["usage"].update(ev["usage"])
    out["final_message"] = out["final_message"].strip()
    return out


def _ev(d):
    return json.dumps(d, ensure_ascii=False)


def from_gamacode_events(events, thread_id="gama", usage=None):
    """Return list of Codex-compatible event dicts for GAMACODE event dicts."""
    out = [{"type": "thread.started", "thread_id": str(thread_id or "gama")}]
    n_msg = n_tool = 0
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        t = str(ev.get("type") or "")
        if t in ("gama_text", "text", "replace", "final", "answer"):
            txt = str(ev.get("text") or ev.get("content") or "")
            if txt:
                n_msg += 1
                out.append({"type": "item.completed", "item": {
                    "id": "msg_%d" % n_msg, "type": "agent_message", "text": txt}})
        elif t == "tool_use":
            n_tool += 1
            tool = str(ev.get("tool") or ev.get("name") or "tool")
            args = ev.get("args") if isinstance(ev.get("args"), dict) else {}
            out.append({"type": "item.started", "item": {
                "id": str(ev.get("id") or "call_%d" % n_tool), "type": "command_execution",
                "command": str(args.get("cmd") or args.get("command") or json.dumps(args, ensure_ascii=False))[:4000],
                "status": "in_progress", "tool": tool}})
        elif t == "tool_result":
            n_tool += 1
            ok = ev.get("ok", True) is not False
            out.append({"type": "item.completed", "item": {
                "id": str(ev.get("id") or "call_%d" % n_tool), "type": "command_execution",
                "command": str(ev.get("command") or ev.get("tool") or "")[:4000],
                "aggregated_output": _clip(ev.get("output") or ev.get("text") or ev.get("out") or ""),
                "exit_code": 0 if ok else int(ev.get("exit_code") or 1),
                "status": "completed" if ok else "failed"}})
        elif t == "usage":
            u = ev.get("usage") if isinstance(ev.get("usage"), dict) else {}
            if u:
                usage = dict(usage or {})
                usage.update(u)
        elif t == "error":
            out.append({"type": "error", "message": str(ev.get("message") or ev.get("err") or "error")[:500]})
    if isinstance(usage, dict) and usage:
        out.append({"type": "turn.completed", "usage": usage})
    else:
        out.append({"type": "turn.completed", "usage": {}})
    return out


def translate_to_gamacode(events_or_text):
    """Convert Codex exec JSONL (text or parsed events) into GAMACODE event dicts."""
    if isinstance(events_or_text, str):
        events = []
        for _line in events_or_text.splitlines():
            _s = str(_line or "").strip()
            if not _s:
                continue
            try:
                _ev0 = json.loads(_s)
            except Exception:
                continue
            if isinstance(_ev0, dict):
                events.append(_ev0)
    elif isinstance(events_or_text, (list, tuple)):
        events = list(events_or_text)
    else:
        events = list(events_or_text or [])
    out = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        et = str(ev.get("type") or "")
        item = ev.get("item") if isinstance(ev.get("item"), dict) else None
        if et == "error" or et == "turn.failed":
            msg = ev.get("message") or ev.get("error") or "error"
            out.append({"type": "error", "message": str(msg)[:500]})
        elif et == "turn.completed" and isinstance(ev.get("usage"), dict):
            out.append({"type": "usage", "usage": dict(ev["usage"])})
        elif item:
            it = str(item.get("type") or "")
            if it == "agent_message" and et == "item.completed":
                txt = str(item.get("text") or item.get("content") or "")
                if txt:
                    out.append({"type": "gama_text", "text": txt})
            elif it == "command_execution":
                cmd = str(item.get("command") or "")
                if et == "item.started":
                    out.append({"type": "tool_use", "tool": "shell", "args": {"command": cmd},
                                "id": item.get("id") or ""})
                elif et == "item.completed":
                    _ec = item.get("exit_code")
                    try:
                        _ec_i = int(_ec) if _ec is not None else None
                    except (TypeError, ValueError):
                        _ec_i = None
                    _ok = (_ec_i == 0) and str(item.get("status") or "") != "failed"
                    out.append({"type": "tool_result", "tool": "shell", "id": item.get("id") or "",
                                "ok": _ok,
                                "exit_code": _ec_i,
                                "text": _clip(item.get("aggregated_output") or item.get("output") or "")})
        elif et == "agent_message" and (ev.get("message") or ev.get("text")):
            out.append({"type": "gama_text", "text": str(ev.get("message") or ev.get("text"))})
    return out


def to_jsonl(events):
    return "".join(_ev(e) + "\n" for e in (events or []) if isinstance(e, dict))


def selftest():
    sample = "\n".join([
        _ev({"type": "thread.started", "thread_id": "t1"}),
        _ev({"type": "item.started", "item": {"id": "c1", "type": "command_execution", "command": "pytest -q", "status": "in_progress"}}),
        _ev({"type": "item.completed", "item": {"id": "c1", "type": "command_execution", "command": "pytest -q", "aggregated_output": "1 passed", "exit_code": 0, "status": "completed"}}),
        _ev({"type": "item.completed", "item": {"id": "m1", "type": "agent_message", "text": "done"}}),
        _ev({"type": "turn.completed", "usage": {"input_tokens": 10, "output_tokens": 5}}),
    ])
    s = parse_jsonl(sample)
    assert s["ok"] and s["final_message"] == "done" and s["thread_id"] == "t1"
    assert s["tool_calls"] and s["tool_calls"][0]["exit_code"] == 0
    gm = translate_to_gamacode(sample)
    assert any(e["type"] == "gama_text" and e["text"] == "done" for e in gm)
    assert any(e["type"] == "tool_result" and e["ok"] for e in gm)
    codex = from_gamacode_events(gm, thread_id="t1", usage=s["usage"])
    s2 = parse_jsonl(to_jsonl(codex))
    assert s2["final_message"] == "done" and s2["usage"].get("input_tokens") == 10
    assert translate_to_gamacode(to_jsonl(codex))
    return {"ok": True, "schema": SCHEMA, "messages": len(s["agent_messages"]),
            "tool_calls": len(s["tool_calls"])}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-codex-exec", description="Codex exec JSONL interop adapter")
    ap.add_argument("action", nargs="?", default="selftest", choices=["selftest", "parse", "convert"])
    ap.add_argument("file", nargs="?", default="-")
    a = ap.parse_args(argv)
    if a.action == "selftest":
        print(json.dumps(selftest(), ensure_ascii=False))
        return 0
    raw = sys.stdin.read() if a.file in ("-", "") else open(a.file, encoding="utf-8", errors="replace").read()
    if a.action == "parse":
        print(json.dumps(parse_jsonl(raw), ensure_ascii=False))
    else:
        print(json.dumps(translate_to_gamacode(raw), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
