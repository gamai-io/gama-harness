"""Extracted from gama_harness (_rf_norm_err) into gama_core.validation.rf_norm_err; live harness context resolved at call time."""


def _rf_norm_err(harness, line):
    """RF_NORM_V1: error without path and line numbers (for comparison with baseline)."""
    h = harness
    _re = h._re
    _t = str(line or "").strip()
    _t = _re.sub(r"^.*?:\d+:\d+:\s*", "", _t)     # /path:12:3: MSG
    _t = _re.sub(r"^.*?:\d+:\s*", "", _t)          # path:12: MSG
    return _t[:180]

