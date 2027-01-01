"""Extracted from gama_harness (_managed_action) into gama_core.security.managed_action; live harness context resolved at call time."""


def _managed_action(harness, tool, args=None):
    """Managed policy decision for a tool (deny/ask/allow). Error => deny (fail-closed)."""
    h = harness
    _managed_load = h._managed_load
    _policy_text = h._policy_text
    _profile_full = h._profile_full
    _re = h._re
    _tool_canon = h._tool_canon
    fnmatch = h.fnmatch
    # FULL_PROFILE_UNLOCK_V1: the owner's full profile is intentionally unrestricted.
    # RISK/ACTION gates still apply for genuinely destructive operations.
    try:
        if _profile_full():
            return {"action": "allow", "rule": "managed:full-profile", "tool": str(tool or "")}
    except Exception:
        pass
    pol, err = _managed_load()
    t = str(tool or "")
    tc = _tool_canon(t)
    txt = _policy_text(args)
    if err:
        return {"action": "deny", "rule": "managed:invalid", "tool": t, "err": err}
    for pat in pol.get("deny_tools") or []:
        if fnmatch.fnmatchcase(t, pat) or fnmatch.fnmatchcase(tc, pat):
            return {"action": "deny", "rule": "managed:tool:%s" % pat, "tool": t}
    for rx in pol.get("deny_commands") or []:
        try:
            if _re.search(rx[3:] if rx.lower().startswith("re:") else rx, txt, _re.I):
                return {"action": "deny", "rule": "managed:cmd:%s" % rx, "tool": t}
        except _re.error:
            return {"action": "deny", "rule": "managed:bad-regex:%s" % rx, "tool": t}
    for pat in pol.get("allow_tools") or []:
        if fnmatch.fnmatchcase(t, pat) or fnmatch.fnmatchcase(tc, pat):
            return {"action": "allow", "rule": "managed:allow:%s" % pat, "tool": t}
    for pat in pol.get("ask_tools") or []:
        if fnmatch.fnmatchcase(t, pat) or fnmatch.fnmatchcase(tc, pat):
            return {"action": "ask", "rule": "managed:ask:%s" % pat, "tool": t, "needs_approval": True}
    for rx in pol.get("ask_commands") or []:
        try:
            if _re.search(rx[3:] if rx.lower().startswith("re:") else rx, txt, _re.I):
                return {"action": "ask", "rule": "managed:ask-cmd:%s" % rx, "tool": t,
                        "needs_approval": True}
        except _re.error:
            return {"action": "deny", "rule": "managed:bad-regex:%s" % rx, "tool": t}
    return {"action": pol.get("default") or "allow", "rule": "managed:default", "tool": t,
            "needs_approval": (pol.get("default") == "ask")}

