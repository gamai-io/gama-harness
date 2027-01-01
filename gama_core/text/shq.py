"""Extracted from gama_harness (_shq) into gama_core.text.shq; live harness context resolved at call time."""


def _shq(harness, x):
    """Simple shell-quote for an argument (no dependencies)."""
    h = harness
    _re = h._re
    try:
        s = str(x or "")
        if _re.match(r"^[A-Za-z0-9_./@%+=:,-]+$", s):
            return s
        return "'" + s.replace("'", "'\\''") + "'"
    except Exception:
        return "''"

