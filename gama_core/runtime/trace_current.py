"""Extracted from gama_harness (_trace) into gama_core.runtime.trace_current; live harness context resolved at call time."""


def _trace(harness):
    """TRACE_V1: lazy import (trace is optional infrastructure, must not crash the harness)."""
    h = harness
    if h._TRACE is None:
        try:
            import gama_trace as _t
            h._TRACE = _t
        except Exception:
            h._TRACE = False
    return h._TRACE or None
