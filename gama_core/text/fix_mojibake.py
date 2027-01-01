"""Extracted from gama_harness (_fix_mojibake) into gama_core.text.fix_mojibake; live harness context resolved at call time."""


def _fix_mojibake(harness, s):
    """'izvrÅ¡ava' -> 'izvršava'. Normal strings are untouched; latin-1/utf-8
    roundtrip is accepted ONLY if it succeeds and does not worsen the state."""
    h = harness
    _looks_mojibake = h._looks_mojibake
    if not _looks_mojibake(s):
        return s
    try:
        fixed = s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    except Exception:
        return s
    if not fixed or fixed == s:
        return s
    if fixed.count("Ã") + fixed.count("Â") > s.count("Ã") + s.count("Â"):
        return s
    return fixed

