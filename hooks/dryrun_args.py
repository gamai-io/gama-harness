#!/usr/bin/env python3
"""HOOKS_V1 args mutator: only for the HOOKTEST tag, adds '--dry-run' (proof that the hook modifies args)."""
import json, sys

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
a = d.get("args") if isinstance(d.get("args"), dict) else {}
cmd = str(a.get("cmd") or "")
if "HOOKTEST" in cmd and "--dry-run" not in cmd:
    a = dict(a)
    a["cmd"] = cmd + " --dry-run"
    print(json.dumps({"allow": True, "args": a,
                      "context": "dryrun_args: dodan --dry-run (test args mutacije)"}))
sys.exit(0)
