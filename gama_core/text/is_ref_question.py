"""Extracted from gama_harness (_is_ref_question) into gama_core.text.is_ref_question; live harness context resolved at call time."""


def _is_ref_question(harness, t):
    h = harness
    _REF_Q_RE = h._REF_Q_RE
    _REF_Q_SHORT_RE = h._REF_Q_SHORT_RE
    try:
        s = str(t or "").strip()
        if len(s) > 70:
            return False
        return bool(_REF_Q_RE.match(s) or _REF_Q_SHORT_RE.match(s))
    except Exception:
        return False

