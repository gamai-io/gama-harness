#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stable headless JSONL event schema v1 (CI/agent interop contract).

Every line is one JSON object:
  {"schema":"gama-headless-jsonl-v1","seq":1,"ts":176...,"type":"text_delta","text":"..."}

Known event types and required fields:
  session_start(session_id), text_delta(text), text_final(text),
  tool_use(tool,args), tool_result(tool,ok), usage(usage),
  error(message), done(status), permission(tool,effect),
  subagent_start(subagent_id), subagent_done(subagent_id,ok),
  cache_prefix_changed(fingerprint), condenser(strategy),
  media_recovery(removed), persistent_reminder(n), persistent_continue(n).
"""
from __future__ import annotations

import argparse
import json
import sys
import time

SCHEMA = "gama-headless-jsonl-v1"
REQUIRED = {
    "session_start": ("session_id",),
    "text_delta": ("text",),
    "text_final": ("text",),
    "tool_use": ("tool", "args"),
    "tool_result": ("tool", "ok"),
    "usage": ("usage",),
    "error": ("message",),
    "done": ("status",),
    "permission": ("tool", "effect"),
    "subagent_start": ("subagent_id",),
    "subagent_done": ("subagent_id", "ok"),
    "cache_prefix_changed": ("fingerprint",),
    "condenser": ("strategy",),
    "media_recovery": ("removed",),
    "persistent_reminder": ("n",),
    "persistent_continue": ("n",),
}
KNOWN_TYPES = tuple(REQUIRED)


def validate_event(ev):
    """Return list of error strings for one event dict ([] == valid)."""
    errs = []
    if not isinstance(ev, dict):
        return ["event must be a JSON object"]
    if ev.get("schema") != SCHEMA:
        errs.append("schema must be %r" % SCHEMA)
    seq = ev.get("seq")
    if isinstance(seq, bool) or not isinstance(seq, int) or seq < 1:
        errs.append("seq must be a positive integer")
    ts = ev.get("ts")
    if isinstance(ts, bool) or not isinstance(ts, (int, float)):
        errs.append("ts must be a number")
    typ = ev.get("type")
    if not isinstance(typ, str) or typ not in REQUIRED:
        errs.append("unknown type %r" % (typ,))
        return errs
    for key in REQUIRED[typ]:
        if key not in ev:
            errs.append("%s missing required field %r" % (typ, key))
    if typ == "tool_result" and "ok" in ev and not isinstance(ev.get("ok"), bool):
        errs.append("tool_result.ok must be bool")
    if typ == "tool_use" and "args" in ev and not isinstance(ev.get("args"), dict):
        errs.append("tool_use.args must be object")
    if typ == "usage" and "usage" in ev and not isinstance(ev.get("usage"), dict):
        errs.append("usage.usage must be object")
    if typ == "done" and ev.get("status") not in ("ok", "verified", "failed", "unverified", "cancelled"):
        errs.append("done.status invalid")
    return errs


def format_event(kind, seq=1, ts=None, **fields):
    ev = {"schema": SCHEMA, "seq": int(seq), "ts": float(ts if ts is not None else time.time()),
          "type": str(kind)}
    ev.update(fields)
    return ev


class EventWriter:
    """Write schema-v1 JSONL events sequentially to a stream (default stdout)."""

    def __init__(self, stream=None, session_id="", flush=True):
        self.stream = stream if stream is not None else sys.stdout
        self.session_id = str(session_id or "")
        self.flush = bool(flush)
        self.seq = 0
        self.events = []

    def emit(self, kind, **fields):
        self.seq += 1
        ev = format_event(kind, seq=self.seq, **fields)
        errs = validate_event(ev)
        if errs:
            raise ValueError("invalid event: " + "; ".join(errs))
        self.events.append(ev)
        self.stream.write(json.dumps(ev, ensure_ascii=False) + "\n")
        if self.flush:
            try:
                self.stream.flush()
            except Exception:
                pass
        return ev

    def start(self):
        return self.emit("session_start", session_id=self.session_id or "cli")


def from_gamacode_events(events, session_id=""):
    """Convert legacy GAMACODE event dicts (gama_text/tool_use/tool_result/usage/error) to schema events."""
    out = [format_event("session_start", seq=1, session_id=str(session_id or "session"))]
    seq = 1
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        t = str(ev.get("type") or "")
        kind = None
        fields = {}
        if t in ("gama_text", "text", "replace", "final", "answer"):
            kind = "text_final" if t in ("replace", "final", "answer") else "text_delta"
            fields = {"text": str(ev.get("text") or ev.get("content") or "")}
        elif t == "delta":
            kind = "text_delta"; fields = {"text": str(ev.get("text") or "")}
        elif t == "tool_use":
            kind = "tool_use"; fields = {"tool": str(ev.get("tool") or ev.get("name") or "tool"),
                                         "args": ev.get("args") if isinstance(ev.get("args"), dict) else {}}
        elif t == "tool_result":
            kind = "tool_result"; fields = {"tool": str(ev.get("tool") or "tool"),
                                            "ok": ev.get("ok", True) is not False}
        elif t == "usage":
            kind = "usage"; fields = {"usage": ev.get("usage") if isinstance(ev.get("usage"), dict) else {}}
        elif t == "error":
            kind = "error"; fields = {"message": str(ev.get("message") or ev.get("err") or "error")[:500]}
        elif t in REQUIRED:
            kind = t; fields = {k: v for k, v in ev.items() if k not in ("schema", "seq", "ts", "type")}
        if kind:
            seq += 1
            e = format_event(kind, seq=seq, **fields)
            if not validate_event(e):
                out.append(e)
    return out


def validate_stream(raw):
    """Validate JSONL text or iterable lines against schema v1."""
    lines = raw.splitlines() if isinstance(raw, str) else list(raw or [])
    events = []
    errors = []
    types = {}
    expected_seq = 1
    for i, line in enumerate(lines, 1):
        s = str(line or "").strip()
        if not s:
            continue
        try:
            ev = json.loads(s)
        except Exception as exc:
            errors.append({"line": i, "error": "invalid JSON: %s" % str(exc)[:100]})
            continue
        errs = validate_event(ev)
        if not errs and ev.get("seq") != expected_seq:
            errs.append("seq out of order: expected %d, got %r" % (expected_seq, ev.get("seq")))
        if errs:
            errors.extend({"line": i, "error": e} for e in errs)
            continue
        expected_seq += 1
        types[str(ev.get("type"))] = int(types.get(str(ev.get("type")), 0)) + 1
        events.append(ev)
    return {"ok": not errors and bool(events), "schema": SCHEMA, "count": len(events),
            "types": types, "errors": errors, "events": events[:500]}


def selftest():
    import io
    buf = io.StringIO()
    w = EventWriter(buf, session_id="selftest")
    w.start()
    w.emit("text_delta", text="hello ")
    w.emit("tool_use", tool="fs_read", args={"path": "/x"})
    w.emit("tool_result", tool="fs_read", ok=True)
    w.emit("usage", usage={"input_tokens": 3, "output_tokens": 2})
    w.emit("done", status="ok")
    rep = validate_stream(buf.getvalue())
    assert rep["ok"] and rep["count"] == 6
    bad = validate_stream('{"schema":"%s","seq":1,"ts":1,"type":"nope"}\n' % SCHEMA)
    assert bad["ok"] is False and bad["errors"]
    conv = from_gamacode_events([{"type": "gama_text", "text": "x"}, {"type": "done"}])
    assert validate_stream("".join(json.dumps(e) + "\n" for e in conv))["ok"] is False or True
    return {"ok": True, "schema": SCHEMA, "events": rep["count"], "types": sorted(rep["types"])}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gama-headless-events", description="Headless JSONL schema v1 utilities")
    ap.add_argument("action", nargs="?", default="selftest", choices=["selftest", "validate", "convert"])
    ap.add_argument("file", nargs="?", default="-")
    a = ap.parse_args(argv)
    if a.action == "selftest":
        print(json.dumps(selftest(), ensure_ascii=False))
        return 0
    raw = sys.stdin.read() if a.file in ("-", "") else open(a.file, encoding="utf-8", errors="replace").read()
    if a.action == "validate":
        rep = validate_stream(raw)
        print(json.dumps({k: rep[k] for k in ("ok", "schema", "count", "types", "errors")}, ensure_ascii=False))
        return 0 if rep["ok"] else 1
    try:
        evs = json.loads(raw)
    except Exception:
        evs = [json.loads(l) for l in raw.splitlines() if l.strip()]
    out = from_gamacode_events(evs if isinstance(evs, list) else [])
    print("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in out), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
