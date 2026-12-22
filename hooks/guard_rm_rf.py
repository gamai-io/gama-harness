#!/usr/bin/env python3
"""HOOKS_V1 guard: destruktivne rm -rf / mkfs / dd na /dev.

APPROVAL_CTX_V1 (2026-11-28): potvrda dolazi ISKLJUCIVO kao polje `confirm_destructive`
(na args ili na vrhu payloada) koje puni exec_tool iz istog args niza koji je dao korisnik.
Bez potvrde -> blokiraj (exit 2). Sistemske putanje (/ , /etc, /usr ...) se blokiraju UVIJEK.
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
