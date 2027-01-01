"""Extracted from gama_harness (_nt3_code_name_denied) into gama_core.tools.nt3_code_name_denied; live harness context resolved at call time."""


def _nt3_code_name_denied(harness, name):
    """True for dangerous/mutating/sending tool (legacy _NT3_CODE_ALLOW always remains allowed)."""
    h = harness
    _NT3_CODE_ALLOW = h._NT3_CODE_ALLOW
    _NT3_CODE_BROAD_DENY = h._NT3_CODE_BROAD_DENY
    _n = str(name or "").strip()
    if not _n or _n in _NT3_CODE_ALLOW:
        return False
    return _n in _NT3_CODE_BROAD_DENY

