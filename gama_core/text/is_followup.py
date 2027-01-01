"""Extracted from gama_harness (_is_followup) into gama_core.text.is_followup; live harness context resolved at call time."""


def _is_followup(harness, text, hist):
    h = harness
    _FOLLOW_RE = h._FOLLOW_RE
    try:
        if not hist:
            return False
        t = str(text or "")
        if len(t) > 120:
            return False
        return bool(_FOLLOW_RE.search(t))
    except Exception:
        return False

