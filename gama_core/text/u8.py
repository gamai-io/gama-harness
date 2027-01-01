"""Extracted from gama_harness (_u8) into gama_core.text.u8; live harness context resolved at call time."""


def _u8(harness, s):
    """UTF8_FIX_V1: return valid UTF-8 str; fix cp1250->latin1 artifacts (ð->đ, æ->ć, è->č)."""
    h = harness
    _MOJI_CHARS = h._MOJI_CHARS
    _MOJI_REP = h._MOJI_REP
    try:
        if isinstance(s, bytes):
            s = s.decode("utf-8", "replace")
        t = str(s)
        if any(ch in t for ch in _MOJI_CHARS):
            t = t.translate(_MOJI_REP)
        return t
    except Exception:
        return str(s)

