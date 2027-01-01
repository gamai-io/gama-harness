"""Extracted from gama_harness (_toolset_current) into gama_core.tools.toolset_current; live harness context resolved at call time."""


def _toolset_current(harness):
    """Return set of allowed tools for CURRENT request (None = profile/default)."""
    h = harness
    _TOOLSET_V = h._TOOLSET_V
    try:
        return _TOOLSET_V.get()
    except Exception:
        return None

