"""Extracted from gama_harness (_sc_math_ok) into gama_core.sessions.sc_math_ok; live harness context resolved at call time."""


def _sc_math_ok(harness, raw):
    """SC_MATH_V1 (2026-11-22): pure arithmetic ('2+2', 'how much is 12*7') goes
    deterministically even under agent-first — prevents wandering answers to trivial questions."""
    h = harness
    _is_code_task = h._is_code_task
    _re = h._re
    try:
        t = str(raw or "").strip().lower().rstrip("?!. ")
        if not t or len(t) > 60:
            return False
        if _is_code_task(raw):
            return False
        t = _re.sub(r"^(?:samo\s+(?:broj|brojku|rezultat|cifru)|odgovori\s+(?:samo\s+)?(?:brojem|brojkom|cifrom)|"
                    r"rezultat\s*:)\s*:?\s*", "", t)
        t = _re.sub(r"^(?:koliko\s+je|izracunaj|sracunaj|koliko|what\s+is|what's|whats|calculate|compute|evaluate)\s+", "", t)
        t = t.replace("x", "*").replace("\u00d7", "*").replace("\u00f7", "/")
        return bool(_re.fullmatch(r"-?\d+(?:[.,]\d+)?(?:\s*[+\-*/]\s*-?\d+(?:[.,]\d+)?)+", t))
    except Exception:
        return False

