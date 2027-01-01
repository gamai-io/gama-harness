"""Extracted from gama_harness (_otel_begin) into gama_core.runtime.otel_begin; live harness context resolved at call time."""


def _otel_begin(harness, name, attributes=None):
    """GAMA_OTEL_HOOK_V1: safe span entry (if the module is missing, returns None)."""
    h = harness
    try:
        import gama_otel as _go
        _cm = _go.span(str(name), attributes=attributes or {})
        _sp = _cm.__enter__()
        return _cm, _sp
    except Exception:
        return None, None

