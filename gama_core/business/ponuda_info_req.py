"""Extracted from gama_harness (_ponuda_info_req) into gama_core.business.ponuda_info_req; live harness context resolved at call time."""


def _ponuda_info_req(harness, t):
    h = harness
    _re = h._re
    try:
        _tl = str(t or "").lower()
        return bool(_re.search(r"\b(zadnj\w*\s+ponud|broj\s+ponud|koji\s+je\s+broj|koja\s+je\s+ponud|daj\s+mi\s+.*ponud|prikazi\s+.*ponud|sadrzaj\s+ponud|pokazi\s+.*ponud)", _tl))
    except Exception:
        return False

