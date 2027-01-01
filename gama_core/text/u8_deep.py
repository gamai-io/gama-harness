"""Extracted from gama_harness (_u8_deep) into gama_core.text.u8_deep; live harness context resolved at call time."""


def _u8_deep(harness, o, depth=0):
    """UTF8_FIX_V1: rekurzivno ocisti stringove u list/dict (za make_doc spec)."""
    h = harness
    _u8 = h._u8
    _u8_deep = h._u8_deep
    if depth > 6:
        return o
    try:
        if isinstance(o, str):
            return _u8(o)
        if isinstance(o, list):
            return [_u8_deep(x, depth + 1) for x in o]
        if isinstance(o, tuple):
            return tuple(_u8_deep(x, depth + 1) for x in o)
        if isinstance(o, dict):
            return {k: _u8_deep(v, depth + 1) for k, v in o.items()}
        return o
    except Exception:
        return o

