#!/usr/bin/env python3
"""HOOKS_V1 audit log: jedan JSON red po eventu u /var/log/gama/hooks.log (nikad ne blokira)."""
import json, os, sys, time

ev = sys.argv[1] if len(sys.argv) > 1 else "?"
try:
    d = json.load(sys.stdin)
except Exception:
    d = {}
rec = {"ts": int(time.time()), "event": ev, "tool": d.get("tool"), "sid": str(d.get("sid") or "")[:80]}
if ev == "PostToolUse":
    r = d.get("result") if isinstance(d.get("result"), dict) else {}
    rec["ok"] = r.get("ok")
elif ev == "Stop":
    rec["ok"] = d.get("ok")
    rec["steps"] = d.get("steps")
try:
    with open("/var/log/gama/hooks.log", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
except Exception:
    pass
sys.exit(0)
