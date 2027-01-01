"""Extracted from gama_harness (_dev_have) into gama_core.tools.dev_have; live harness context resolved at call time."""


def _dev_have(harness, name):
    h = harness
    try:
        import shutil as _sh7
        return bool(_sh7.which(str(name)))
    except Exception:
        return False

