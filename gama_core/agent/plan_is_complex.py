"""Extracted from gama_harness (_plan_is_complex) into gama_core.agent.plan_is_complex; live harness context resolved at call time."""


def _plan_is_complex(harness, _txt):
    """PLAN_FIRST_GATE (user 10.10.2026): True if the query is COMPLEX/multi-step/multi-purpose.
    Then fastpaths (partial) must NOT trigger — plan/tool-loop runs. Analytics with our
    COMPLETE recipe (prodaja_sazetak, top-N, stock...) stays deterministic."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        _t = _folda(str(_txt or "").lower())
        if not _t.strip():
            return False
        if len(_t) > 170:
            return True
        _recipe = _re.search(r"(analiz|trend|najbolji\s+mjesec|prosjec|prosjek|koliko\s+faktur|top\s*\d|zalih|ulaz\s+robe|promet)", _t)
        if _re.search(r"(pa\b|zatim|na kraju|i onda|za svakog|svakom|poredaj|uporedi|\bobjasni\b|zasto|zašto|planiraj|razlozi\s+na\s+korake|korak\s+po\s+korak|napravi\s+.*\bplan\b|sažmi|sazmi|izdvoji|prioritiz|preporuk)", _t):
            return not _recipe
        _acts = set(_re.findall(r"\b(nadji|nađi|napravi|napisi|napiši|kreiraj|generi\w*|izracunaj|izračunaj|posalji|pošalji|otvori|pokreni|ukucaj|upisi|spremi|istrazi|istraži|prevedi|dodaj|popuni|unesi)\w*", _t))
        if len(_acts) >= 2:
            return True
        return False
    except Exception:
        return False

