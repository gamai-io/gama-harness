"""Extracted from gama_harness (_fastpath_explicit_off) into gama_core.fastpath.fastpath_explicit_off; live harness context resolved at call time."""


def _fastpath_explicit_off(harness):
    """True only when this request explicitly disabled fastpaths (nofast=true / toolset / plan)."""
    h = harness
    _TL_FAST = h._TL_FAST
    try:
        return getattr(_TL_FAST, "off", None) is True
    except Exception:
        return False

