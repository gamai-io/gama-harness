"""Extracted from gama_harness (_reg_bbox) into gama_core.media.reg_bbox; live harness context resolved at call time."""


def _reg_bbox(harness, t):
    h = harness
    try:
        _t = str(t or "").strip().lower()
        return _t.startswith(("{", "[")) or ("bbox" in _t) or ("\"x\":" in _t and "\"y\":" in _t)
    except Exception:
        return False

