# -*- coding: utf-8 -*-
"""Guardian preflight: deterministic read-only policy evaluator.

Guardian can only tighten a base permission decision (allow -> ask -> deny), never
loosen it. It never executes tools or mutates files (only optional 0600 JSONL audit).
Opt-in integration: GAMA_GUARDIAN=1 in gama_permission_profiles.check_tool.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid

VERSION = "GUARDIAN_PREFLIGHT_V1"
_RANK = {"allow": 0, "ask": 1, "deny": 2}
_DECISIONS = ("allow", "ask", "deny")
_DIRECT_WRITE_TOOLS = {"fs_write", "write_file", "file_write", "apply_patch", "fs_edit",
                       "multi_file_edit", "file_put", "edit", "write", "fs_delete"}

# (rule id, decision, regex, reason, tool filter or None for all)
_RULES = (
    ("rm_rf_root", "deny",
     r"(?i)\brm\s+(?:-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|--recursive\s+--force|--force\s+--recursive)\b[^\n;|&]*(?:\s(?:/|/\*|~|\$HOME)(?:\s|$))",
     "recursive delete of root/home"),
    ("mtools_disk", "deny", r"(?i)\bmkfs(?:\.\w+)?\b|\bdd\b[^\n]*\bof=/dev/|>\s*/dev/sd[a-z]",
     "disk/device destructive command"),
    ("fork_bomb", "deny", r":\(\)\s*\{\s*:\|:&\s*\};:", "fork bomb"),
    ("curl_pipe_shell", "deny", r"(?i)\b(?:curl|wget)\b[^\n|]*\|\s*(?:ba|z|da)?sh\b",
     "download piped to shell"),
    ("sql_drop", "ask",
     r"(?i)\b(?:DROP\s+(?:DATABASE|TABLE|SCHEMA)|TRUNCATE\s+TABLE)\b",
     "destructive SQL statement", {"sql", "sql_write", "mcp_call"}),
    ("git_force_push", "ask", r"(?i)\bgit\s+push\b[^\n]*\s(?:--force|-f)(?:\s|$)",
     "force push"),
    ("git_reset_hard", "ask", r"(?i)\bgit\s+reset\s+--hard\b", "hard reset"),
    ("chmod_chown_rec", "ask", r"(?i)\b(?:chmod|chown)\s+[^\n]*\s-R\b|\b(?:chmod|chown)\s+-R\b",
     "recursive permission/owner change"),
    ("sudo", "ask", r"(?i)\bsudo\b", "privilege escalation"),
    ("shutdown", "ask", r"(?i)\b(?:shutdown|reboot|poweroff|halt)\b", "system power command"),
)


def _flatten_strings(obj, out=None, depth=0):
    if out is None:
        out = []
    if depth > 8 or len(out) > 200:
        return out
    if isinstance(obj, str):
        out.append(obj[:8000])
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and len(k) < 80:
                _flatten_strings(v, out, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj[:100]:
            _flatten_strings(v, out, depth + 1)
    return out


def _under(path, roots):
    try:
        p = os.path.realpath(os.path.abspath(os.fspath(path)))
        for r in roots:
            rr = os.path.realpath(os.path.abspath(os.fspath(r)))
            if p == rr or p.startswith(rr.rstrip("/") + "/"):
                return True
    except Exception:
        pass
    return False


def _check_profile_paths(tool, args, profile):
    rules = []
    if not isinstance(profile, dict) or not profile.get("fs_roots"):
        return rules
    if tool not in _DIRECT_WRITE_TOOLS and tool not in ("fs_read", "fs_glob", "fs_grep"):
        return rules
    roots = profile.get("fs_roots") or []
    for k in ("path", "file", "target", "src", "dst", "source", "dest", "repo", "cwd", "workdir"):
        v = args.get(k) if isinstance(args, dict) else None
        if isinstance(v, str) and v:
            if not _under(v, roots):
                rules.append({"id": "path_outside_fs_roots", "decision": "deny",
                              "reason": "path outside configured fs_roots"})
                break
    # sensitive path hint for writes
    if tool in _DIRECT_WRITE_TOOLS:
        for s in _flatten_strings(args):
            if re.search(r"(?i)(?:^|/)(?:\.ssh|/etc/shadow|/etc/sudoers)(?:/|$)", s):
                rules.append({"id": "sensitive_path", "decision": "ask",
                              "reason": "write to sensitive path"})
                break
    return rules


def evaluate(tool, args=None, base_decision="allow", profile=None, audit=False,
             ledger_path=None, context=None):
    """Return guardian decision; never loosens base_decision; never executes tools."""
    tool_n = str(tool or "").strip().lower()
    args = args if isinstance(args, dict) else {}
    base = str(base_decision or "allow").strip().lower()
    base_invalid = base not in _RANK
    if base_invalid:
        base = "deny"
    matched = []
    blob = "\n".join(_flatten_strings(args))
    for rule in _RULES:
        rid, dec, rx, reason = rule[0], rule[1], rule[2], rule[3]
        tf = rule[4] if len(rule) > 4 else None
        if tf is not None and tool_n not in tf:
            continue
        try:
            if re.search(rx, blob):
                matched.append({"id": rid, "decision": dec, "reason": reason})
        except Exception:
            pass
    matched.extend(_check_profile_paths(tool_n, args, profile))
    gdec = "allow"
    for m in matched:
        if _RANK.get(m["decision"], 1) > _RANK.get(gdec, 0):
            gdec = m["decision"]
    final = base if _RANK[base] >= _RANK[gdec] else gdec
    reason = "base:" + base
    if matched:
        top = [m for m in matched if m["decision"] == gdec] or matched
        reason = "; ".join("%s: %s" % (m["id"], m["reason"]) for m in top[:4])
    res = {
        "ok": True,
        "version": VERSION,
        "decision": final,
        "base_decision": base,
        "guardian_decision": gdec,
        "reason": reason[:500],
        "rules": matched[:20],
        "read_only": True,
        "audit_id": uuid.uuid4().hex[:12] if audit else None,
    }
    if base_invalid:
        res["base_invalid"] = True
    if audit:
        _audit_append(res, tool_n, args, context=context, ledger_path=ledger_path)
    return res


def preflight(tool, args=None, profile=None, base_decision="allow", audit=False,
              ledger_path=None, context=None):
    return evaluate(tool, args=args, base_decision=base_decision, profile=profile,
                    audit=audit, ledger_path=ledger_path, context=context)


def _audit_append(res, tool, args, context=None, ledger_path=None):
    path = os.path.expanduser(
        ledger_path or os.environ.get("GAMA_GUARDIAN_AUDIT") or "~/.gamacode/guardian_audit.jsonl")
    try:
        d = os.path.dirname(path) or "."
        os.makedirs(d, mode=0o700, exist_ok=True)
        rec = {
            "ts": int(time.time()),
            "audit_id": res.get("audit_id"),
            "tool": tool[:80],
            "decision": res.get("decision"),
            "base_decision": res.get("base_decision"),
            "guardian_decision": res.get("guardian_decision"),
            "rules": [m.get("id") for m in res.get("rules") or []],
            "reason": str(res.get("reason") or "")[:300],
            "args_sha256": hashlib.sha256(json.dumps(args, ensure_ascii=False, sort_keys=True,
                                                      default=str).encode("utf-8", "replace")).hexdigest()[:16],
            "context": str((context or {}).get("sid") if isinstance(context, dict) else (context or ""))[:80],
        }
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(path, flags, 0o600)
        try:
            os.write(fd, (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8"))
        finally:
            os.close(fd)
        try:
            os.chmod(path, 0o600)
        except Exception:
            pass
    except Exception:
        pass
