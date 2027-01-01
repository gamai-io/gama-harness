"""Extracted from gama_harness (_nt_out_dir) into gama_core.runtime.nt_out_dir; live harness context resolved at call time."""


def _nt_out_dir(harness):
    h = harness
    os = h.os
    _d = "/tmp"
    try:
        os.makedirs(_d, exist_ok=True)
    except Exception:
        pass
    return _d

