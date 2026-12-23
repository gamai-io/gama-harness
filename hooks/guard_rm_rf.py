#!/usr/bin/env python3
"""HOOKS_V1 guard: destructive rm -rf / mkfs / dd on /dev.

APPROVAL_CTX_V1 (2026-11-28): confirmation comes EXCLUSIVELY as the `confirm_destructive` field
(on args or at the top of the payload) populated by exec_tool from the same args array provided by the user.
Without confirmation -> block (exit 2). System paths (/ , /etc, /usr ...) are ALWAYS blocked.
"""
import json, re, sys

try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)

a = d.get("args") if isinstance(d.get("args"), dict) else {}
cmd = " ".join(str(a.get(k) or "") for k in ("cmd", "command", "script", "code"))
_confirm = bool(a.get("confirm_destructive")) or bool(d.get("confirm_destructive"))

pat = r"(rm\s+-[a-zA-Z]*r[a-zA-Z]*f|rm\s+-[a-zA-Z]*f[a-zA-Z]*r|\bmkfs\b|dd\s+if=.*of=/dev/)"
sys_pat = (r"(?i)(rm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+/(\s|$)"
           r"|rm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+/(etc|usr|var|boot|dev|root|home|bin|sbin|lib|lib64|opt|srv|run|sys|proc)(/|\s|$)"
           r"|\bmkfs\b|dd\s+if=.*of=/dev/)")

if re.search(pat, cmd, re.I):
    if re.search(sys_pat, cmd):
        print(json.dumps({"allow": False,
                          "reason": "guard_rm_rf: sistemska putanja je uvijek blokirana"}))
        sys.exit(2)
    if not _confirm:
        print(json.dumps({"allow": False,
                          "reason": "guard_rm_rf: destruktivna komanda trazi confirm_destructive=true"}))
        sys.exit(2)
sys.exit(0)
