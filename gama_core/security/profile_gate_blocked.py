"""Extracted from gama_harness (_profile_gate_blocked) into gama_core.security.profile_gate_blocked; live harness context resolved at call time."""


def _profile_gate_blocked(harness, tool, args=None, sid=None):
    h = harness
    _profile_gate_check = h._profile_gate_check
    d = _profile_gate_check(tool, args, sid)
    if d.get("effect") == "deny":
        return {"ok": False, "denied": "permission_profile", "profile": d,
                "err": "PERMISSION_PROFILE: %s" % d.get("reason")}
    if d.get("effect") == "ask":
        return {"ok": False, "gated": True, "needs_confirm": True, "profile": d,
                "err": "PERMISSION_PROFILE: confirmation required (%s)" % d.get("reason")}
    return None

