"""Extracted from gama_harness (_garbled) into gama_core.text.garbled; live harness context resolved at call time."""


def _garbled(harness, t):
    """Heuristic: words with 4+ consonants in a row or without vowels = probably gibberish."""
    h = harness
    _re = h._re
    try:
        for w in _re.findall(r"[A-Za-z]{5,}", str(t)):
            lw = w.lower()
            if not any(c in lw for c in "aeiou"):
                return True
            if _re.search(r"[bcdfghjklmnpqrstvwxz]{4,}", lw):
                return True
    except Exception:
        pass
    return False

