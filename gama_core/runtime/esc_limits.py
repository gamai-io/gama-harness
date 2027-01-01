"""Extracted from gama_harness (_esc_limits) into gama_core.runtime.esc_limits; live harness context resolved at call time."""


def _esc_limits(harness):
    h = harness
    os = h.os
    try:
        _c = int(float(os.environ.get("GAMA_OPENCODE_MAX_CALLS", "1") or 1))
    except Exception:
        _c = 1
    try:
        _u = float(os.environ.get("GAMA_OPENCODE_MAX_USD", "0.02") or 0.02)
    except Exception:
        _u = 0.02
    return (max(1, _c), max(0.0, _u))

