"""Extracted from gama_harness (try_fast_hands) into gama_core.fastpath.try_fast_hands; live harness context resolved at call time."""


def try_fast_hands(harness, text):
    """Recognize 'koristi fanout_smart: who' / 'fanout who' / 'fanout_smart inventory'."""
    h = harness
    _re = h._re
    t = text if isinstance(text, str) else str(text)
    m = _re.match(r'^\s*(?:koristi\s+|pokreni\s+|izvrsi\s+|izvrši\s+)?(fanout_smart|fanout)\s*[:\-]?\s*(.+?)\s*$', t, _re.I)
    if not m:
        return None
    rest = m.group(2).strip()
    mm = _re.match(r'^(who|inventory|size|ping|focus)\b', rest, _re.I)
    cmd = mm.group(1).lower() if mm else rest
    if not cmd:
        return None
    return cmd, None

