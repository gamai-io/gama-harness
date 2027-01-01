"""Extracted from gama_harness (_sc_norm) into gama_core.sessions.sc_norm; live harness context resolved at call time."""


def _sc_norm(harness, text):
    h = harness
    _SC_NORM_TYPO = h._SC_NORM_TYPO
    _folda = h._folda
    _re = h._re
    try:
        _t = str(text or "").strip().lower()
    except Exception:
        return ""
    try:
        _t = _folda(_t)
    except Exception:
        pass
    try:
        for _p, _r in _SC_NORM_TYPO:
            _t = _re.sub(_p, _r, _t, flags=_re.I)
    except Exception:
        pass
    return _re.sub(r"\s+", " ", _t).strip()

