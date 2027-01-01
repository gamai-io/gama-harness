"""Extracted from gama_harness (_typo_fix) into gama_core.text.typo_fix; live harness context resolved at call time."""


def _typo_fix(harness, text):
    """HUMAN_TYPO_V1: normalize common typos only for intent recognition."""
    h = harness
    _TYPO_MAP = h._TYPO_MAP
    _re = h._re
    try:
        _t = str(text or "")
        for _pat, _rep in _TYPO_MAP:
            _t = _re.sub(_pat, _rep, _t, flags=_re.I)
        return _t
    except Exception:
        return str(text or "")

