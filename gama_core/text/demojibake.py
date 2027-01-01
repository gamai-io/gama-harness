"""Extracted from gama_harness (_demojibake) into gama_core.text.demojibake; live harness context resolved at call time."""


def _demojibake(harness, s):
    h = harness
    _MOJI_FIX = h._MOJI_FIX
    try:
        t = str(s or "")
        for a, b in _MOJI_FIX.items():
            if a in t:
                t = t.replace(a, b)
        return t
    except Exception:
        return s

