"""Extracted from gama_harness (_word_target) into gama_core.text.word_target; live harness context resolved at call time."""


def _word_target(harness, t):
    """WORD_TARGET_V1: how many words the user asks for the WHOLE answer (0 = no limit).

    Supports Bosnian (diacritics + ASCII) and English exact counts/ranges (regex audit 2026-12-26).
    Does not catch "max 12 words", "oko 100 riječi", "around 100 words", ranges, nor per-item limits.
    """
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(t or "").lower())
        if _re.search(r"(?i)\b\d{1,4}\s*(?:do|i|to|and|[-\u2013\u2014])\s*\d{1,4}\s*(?:rije[cč]i|reci|words?)\b", t):
            return 0
        if _re.search(r"(?i)(?:\b(?:max|maximum|najvi[sš]e|najvise|najmanje|minimum|at\s+least|at\s+most|up\s+to|"
                      r"no\s+more\s+than|no\s+less\s+than|oko|otprilike|pribli[zž]no|priblizno|cca|cirka|circa|"
                      r"around|about|approximately|roughly|near|skoro|gotovo)\b|~)\s*\d{1,4}\s*(?:rije|reci|word)", t):
            return 0
        if _re.search(r"(?i)\b(?:max|najvi[sš]e|najvise|svaki|svaka|svako|po|each|per)\b\s*\d{1,4}\s*(?:rije|reci|word)", t):
            return 0
        m = _re.search(r"(?i)\b(?:tacno|exactly|precisely)\s+(\d{1,4})\s*(?:rije[cč]i|reci|words?)\b", t)
        if m:
            return int(m.group(1) or 0)
        if _re.search(r"(?i)\bbullets?\b", t):
            return 0
        m2 = _re.search(r"(?i)\b(\d{1,4})\s*(?:rije[cč]i|reci|words?)\b", t)
        return int(m2.group(1) or 0) if m2 else 0
    except Exception:
        return 0

