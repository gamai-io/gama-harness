"""Extracted from gama_harness (_toolset_reset) into gama_core.tools.toolset_reset; live harness context resolved at call time."""


def _toolset_reset(harness, token=None, prev=None):
    h = harness
    _TOOLSET_V = h._TOOLSET_V
    try:
        if token is not None:
            _TOOLSET_V.reset(token)
    except Exception:
        pass

