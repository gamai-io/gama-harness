"""Extracted from gama_harness (cheap_ok) into gama_core.llm.cheap_ok; live harness context resolved at call time."""


def cheap_ok(harness, text):
    """Cheap model (local/small) ONLY for mechanical tasks, not for facts."""
    h = harness
    _re = h._re
    t = (text or "").strip().lower()
    if not t or len(t) > 160:
        return False
    # CHEAP_NO_GREET_V1: pozdravi NE idu na slabi 7B (nego na glavni model / tool-loop)

    if _re.fullmatch(r'[\d\s\.\,\+\-\*/\(\)x×:%=]+', t):
        return True
    if any(k in t for k in ("koliko je", "izracunaj", "izračunaj", "sracunaj", "sračunaj")) and _re.search(r'\d', t):
        words = t.split()
        if len(words) <= 8 and not any(w in t for w in ("pdv", "rabat", "vpc", "nabavn", "kupac", "masin", "mašin",
                                                         "faktur", "ispod", "marz", "marž", "iznos", "ponud", "cijen")):
            return True
        return False
    if t.startswith(("velika slova", "mala slova", "izbroj rijeci", "izbroj riječi")):
        return True
    return False

