"""Extracted from gama_harness (_review_under_root) into gama_core.validation.review_under_root; live harness context resolved at call time."""


def _review_under_root(harness, p):
    h = harness
    _REVIEW_ROOTS = h._REVIEW_ROOTS
    os = h.os
    try:
        rp = os.path.realpath(p)
    except Exception:
        return False
    return any(rp == r or rp.startswith(r + os.sep) for r in _REVIEW_ROOTS)

