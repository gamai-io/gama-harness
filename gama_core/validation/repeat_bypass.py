"""Extracted from gama_harness (_repeat_bypass) into gama_core.validation.repeat_bypass; live harness context resolved at call time."""


def _repeat_bypass(harness, text):
    """Korisnik izricito trazi ponovno izvrsenje -> ne vracaj kes."""
    h = harness
    _REPEAT_BYPASS = h._REPEAT_BYPASS
    try:
        return bool(_REPEAT_BYPASS.search(str(text or '')))
    except Exception:
        return False

