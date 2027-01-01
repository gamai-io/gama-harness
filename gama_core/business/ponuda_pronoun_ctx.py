"""Extracted from gama_harness (_ponuda_pronoun_ctx) into gama_core.business.ponuda_pronoun_ctx; live harness context resolved at call time."""


def _ponuda_pronoun_ctx(harness, text):
    """CTX_PRENOUN_V1: offer request with a pronoun (njega/ga/mu/isti/taj) instead of the customer name."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda((text or "").lower())
        if not any(w in t for w in ("ponud", "predracun")):
            return False
        for w in ("njega", "nje", "njemu", "ga", "mu", "istog", "isti", "istom", "taj", "tog",
                  "ovaj", "ovog", "onaj", "onog", "gore", "navedenog", "spomenutog", "kupca", "kupcu",
                  "moje podatke", "moj podatak", "iz razgovora", "kao kupac"):
            if _re.search(r"\b" + w + r"\b", t):
                return True
        return False
    except Exception:
        return False

