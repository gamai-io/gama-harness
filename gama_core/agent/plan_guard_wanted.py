"""Extracted from gama_harness (_plan_guard_wanted) into gama_core.agent.plan_guard_wanted; live harness context resolved at call time."""


def _plan_guard_wanted(harness, txt):
    h = harness
    _PLAN_BODY_RE = h._PLAN_BODY_RE
    _PLAN_INTENT_RE = h._PLAN_INTENT_RE
    _re = h._re
    try:
        _t = str(txt or "")
        if not _t.strip() or len(_t) > 1200:
            return False
        if not _PLAN_INTENT_RE.search(_t):
            if not (_re.match(r"^\s*kako\s+bi\b", _t, _re.I) and _re.search(r"\bkorak", _t, _re.I)):
                return False
        return bool(_PLAN_BODY_RE.search(_t))
    except Exception:
        return False

