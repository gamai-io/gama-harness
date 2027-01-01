"""Extracted from gama_harness (_perm_pattern_valid) into gama_core.security.perm_pattern_valid; live harness context resolved at call time."""


def _perm_pattern_valid(harness, pat):
    """Return (ok, err). Pattern must be tool:glob and must not be empty/wild/malformed. """
    h = harness
    try:
        _p = str(pat or "").strip()
        if not _p:
            return False, "nema pattern"
        if len(_p) > 200:
            return False, "pattern predug (max 200)"
        if any(ord(_c) < 32 for _c in _p):
            return False, "pattern sadrzi kontrolne znakove"
        if ":" not in _p:
            return False, "format je tool:glob (npr. shell:git *)"
        _t, _g = _p.split(":", 1)
        if not _t.strip() or not _g.strip():
            return False, "format je tool:glob (npr. shell:git *)"
        return True, ""
    except Exception as e:
        return False, "pattern: %s" % str(e)[:120]

