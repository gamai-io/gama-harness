"""Extracted from gama_harness (_is_sysfact) into gama_core.sessions.is_sysfact; live harness context resolved at call time."""


def _is_sysfact(harness, text):
    h = harness
    _SYSFACT_RE = h._SYSFACT_RE
    try:
        t = str(text or "").strip()
        return len(t) <= 80 and bool(_SYSFACT_RE.search(t))
    except Exception:
        return False

