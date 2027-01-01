"""Extracted from gama_harness (_ref_session_value) into gama_core.memory.ref_session_value; live harness context resolved at call time."""


def _ref_session_value(harness, hist):
    """Session-first: the last USER message in this session that assigns a ref."""
    h = harness
    _ref_value_from = h._ref_value_from
    try:
        lst = list(hist or [])
    except Exception:
        lst = []
    for m in reversed(lst):
        try:
            if m.get("role") != "user":
                continue
        except Exception:
            continue
        v = _ref_value_from(m.get("content") or "")
        if v:
            return v
    return None

