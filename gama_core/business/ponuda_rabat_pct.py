"""Extracted from gama_harness (_ponuda_rabat_pct) into gama_core.business.ponuda_rabat_pct; live harness context resolved at call time."""


def _ponuda_rabat_pct(harness, text):
    h = harness
    _agent_first = h._agent_first
    _re = h._re
    if _agent_first():
        return None
    """PONUDA_RABAT_V1: '10% rabata' / 'sa rabatom 10' / 'rabat 10' -> float; 0 < N <= 60, inace 0."""
    try:
        t = (text or "").lower()
        m = (_re.search(r"\b(?:rabat|popust|skonto)\w*\s*(?:od\s*)?(\d{1,2}(?:[.,]\d+)?)\s*%", t)
             or _re.search(r"\b(?:rabat|popust|skonto)\w*\s*(?:od\s*)?(\d{1,2}(?:[.,]\d+)?)\s*$", t)
             or _re.search(r"(\d{1,2}(?:[.,]\d+)?)\s*%\s*(?:rabat|popust|skonto)\w*", t))
        if not m:
            return 0.0
        v = float(m.group(1).replace(",", "."))
        return v if 0.0 < v <= 60.0 else 0.0
    except Exception:
        return 0.0

