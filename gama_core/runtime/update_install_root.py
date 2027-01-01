"""Extracted from gama_harness (_update_install_root) into gama_core.runtime.update_install_root; live harness context resolved at call time."""


def _update_install_root(harness):
    h = harness
    os = h.os
    sys = h.sys
    __file__ = h.__file__
    try:
        if getattr(sys, "frozen", False):
            return os.path.dirname(os.path.abspath(sys.executable))
    except Exception:
        pass
    return os.path.dirname(os.path.abspath(__file__))

