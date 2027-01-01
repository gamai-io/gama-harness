"""Extracted from gama_harness (_parse_constraints) into gama_core.text.parse_constraints; live harness context resolved at call time."""


def _parse_constraints(harness, text):
    h = harness
    _re = h._re
    tl = str(text or "").lower()
    n = None
    m = _re.search(r"(?:exactly|tacno|tačno)\s+(\d{1,2})\s+(?:words?|rijeci|riječi)", tl)
    if m:
        n = int(m.group(1))
    letter = None
    m = _re.search(r"(?:no|without|bez)\s+(?:the\s+)?(?:letter|slovo|slova)\s*['\"]?([a-zA-Z])['\"]?", tl)
    if m:
        letter = m.group(1).lower()
    inc = None
    # CONSTRAINT_INCLUDE_V2 (2026-12-15, live audit): "it contains several nested conditions"
    m = _re.search(r"(?:include|sadrzi|sadrži|ukljuci|uključi|contains?\s+(?:the\s+)?(?:word|number|letter|string|digit))"
                   r"\s+(?:the\s+)?(?:number\s+|broj\s+|word\s+|letter\s+|slovo\s+)?['\"]?([A-Za-z0-9_.-]{1,12})['\"]?", tl)
    if m:
        _inc_cand = m.group(1).strip(".,;:")
        if _inc_cand.lower() not in ("a", "an", "the", "several", "few", "many", "some", "any", "multiple", "more", "less", "nested"):
            inc = _inc_cand
    return {"n": n, "letter": letter, "include": inc}

