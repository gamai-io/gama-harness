"""Extracted from gama_harness (_policy_action) into gama_core.security.policy_action; live harness context resolved at call time."""


def _policy_action(harness, tool, args=None):
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _is_owner_token = h._is_owner_token
    _policy_load = h._policy_load
    _policy_match = h._policy_match
    _policy_rules_action = h._policy_rules_action
    _policy_text = h._policy_text
    _profile_full = h._profile_full
    _re = h._re
    _superadmin = h._superadmin
    try:
        if _profile_full() or _is_owner_token(_CUR_TOKEN_V.get()) or _superadmin(str(_CUR_SID_V.get() or "")):
            return {"action": "allow", "rule": "policy:full-profile", "tool": str(tool or "")}
    except Exception:
        pass
    pol = _policy_load()
    t = str(tool or "")
    txt = _re.sub(r"\s+", " ", ("%s\n%s" % (t, _policy_text(args))).lower())
    for rule in pol.get("deny") or []:
        if _policy_match(rule, t, txt):
            return {"action": "deny", "rule": rule, "tool": t}
    # PERMISSION_RULES_V1: eksplicitna tool+pattern pravila (deny > ask > allow).
    _rr = _policy_rules_action(t, args) if "_policy_rules_action" in vars(harness) else None  # PERMISSION_RULES_V1 (loader-safe)
    if _rr:
        return _rr
    if pol.get("allow_read") and t in set(pol.get("read_tools") or []):
        return {"action": "allow", "rule": "read", "tool": t, "read": True}
    for rule in pol.get("ask") or []:
        if _policy_match(rule, t, txt):
            return {"action": "ask", "rule": rule, "tool": t, "needs_approval": True}
    return {"action": "allow", "rule": "", "tool": t}

