"""Extracted from gama_harness (_helper_available) into gama_core.tools.helper_available; live harness context resolved at call time."""


def _helper_available(harness):
    h = harness
    try:
        import gama_helper_client as _GHC
        return bool(_GHC.available())
    except Exception:
        return False

