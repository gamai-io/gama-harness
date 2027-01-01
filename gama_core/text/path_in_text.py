"""Extracted from gama_harness (_path_in_text) into gama_core.text.path_in_text; live harness context resolved at call time."""


def _path_in_text(harness, text, path):
    h = harness
    _norm_text = h._norm_text
    os = h.os
    try:
        _t = _norm_text(text)
        _p = str(path or "").strip()
        if not _t or not _p:
            return False
        if _p.lower() in _t:
            return True
        _b = os.path.basename(_p).lower()
        return bool(_b and _b in _t)
    except Exception:
        return False

