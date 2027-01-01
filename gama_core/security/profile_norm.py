"""Extracted from gama_harness (_profile_norm) into gama_core.security.profile_norm; live harness context resolved at call time."""


def _profile_norm(harness, v):
    h = harness
    _PROFILE_VALID = h._PROFILE_VALID
    try:
        v = str(v or "").strip().lower()
    except Exception:
        return ""
    return v if v in _PROFILE_VALID else ""

