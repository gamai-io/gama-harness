"""Extracted from gama_harness (_is_opencode_escalation) into gama_core.validation.is_opencode_escalation; live harness context resolved at call time."""


def _is_opencode_escalation(harness, out):
    """Recognize delegation to opencode (any variant)."""
    h = harness
    try:
        _o = out or {}
        _via = str(_o.get("via") or "")
        if _o.get("escalated") or "opencode_escalate" in _via:
            return True
        _eng = str(_o.get("engine") or "")
        if _eng.startswith("opencode"):
            return True
        if "opencode" in str(_o.get("hybrid") or "").lower():
            return True
    except Exception:
        pass
    return False

