"""Lazy optional module imports extracted from gama_harness.py (2027-01-01)."""
import sys


def load_optional_modules(harness):
    """Import optional runtime modules into the live harness namespace."""
    h = harness
    try:
        import gama_ctx as _CTX
    except Exception:
        _CTX = None
    try:
        import gama_critic as _CRITIC
    except Exception:
        _CRITIC = None
    try:
        import gama_autocapture as _AUTOCAP
    except Exception:
        _AUTOCAP = None
    try:
        import gama_tool_rag as _TRAG
    except Exception:
        _TRAG = None
    try:
        import gama_registry as _REGISTRY
    except Exception:
        _REGISTRY = None
    try:
        import gama_memory as _GMEM
    except Exception:
        _GMEM = None
    try:
        import gama_verify as _GVERIFY
    except Exception:
        _GVERIFY = None
    try:
        import gama_governor as _GOV
    except Exception:
        _GOV = None
    try:
        import gama_perception as _GPERC
    except Exception:
        _GPERC = None
    try:
        import gama_subagent as _GSUB
    except Exception:
        _GSUB = None
    try:
        import gama_selfheal as _SELFHEAL
    except Exception:
        _SELFHEAL = None
    try:
        import gama_introspect as _GI
    except Exception:
        try:
            import sys as _sys, traceback as _tb
            _sys.stderr.write("INTROSPECT_IMPORT_ERR: %s\n" % _tb.format_exc()[:600])
        except Exception:
            pass
        _GI = None
    _GHCF = None
    _GCONS = None
    if not h._external_profile():
        try:
            import gama_hcflow as _GHCF
        except Exception:
            _GHCF = None
        try:
            import gama_consensus as _GCONS
        except Exception:
            _GCONS = None
    h._CTX = _CTX
    h._CRITIC = _CRITIC
    h._AUTOCAP = _AUTOCAP
    h._TRAG = _TRAG
    h._REGISTRY = _REGISTRY
    h._GMEM = _GMEM
    h._GVERIFY = _GVERIFY
    h._GOV = _GOV
    h._GPERC = _GPERC
    h._GSUB = _GSUB
    h._SELFHEAL = _SELFHEAL
    h._GI = _GI
    h._GHCF = _GHCF
    h._GCONS = _GCONS
    try:
        h.log("MODULES_V1 ctx=%s critic=%s autocap=%s trag=%s" % (_CTX is not None, _CRITIC is not None, _AUTOCAP is not None, _TRAG is not None))
    except Exception:
        pass
