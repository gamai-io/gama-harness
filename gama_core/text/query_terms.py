"""Extracted from gama_harness (_query_terms) into gama_core.text.query_terms; live harness context resolved at call time."""


def _query_terms(harness, q):
    h = harness
    _re = h._re
    try:
        stop = {"the", "a", "an", "is", "are", "of", "for", "to", "in", "on", "and", "or", "sa", "na", "za", "i", "je", "su", "šta", "sta", "kako", "koji", "koja"}
        return [t for t in _re.findall(r"[\wčćšžđČĆŠŽĐ]{3,}", str(q or "").lower()) if t not in stop][:8]
    except Exception:
        return []

