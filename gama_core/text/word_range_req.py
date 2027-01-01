"""Extracted from gama_harness (_word_range_req) into gama_core.text.word_range_req; live harness context resolved at call time."""


def _word_range_req(harness, txt):
    """'u 180-260 rijeci' -> (180,260)."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(txt or "").lower())
        m = _re.search(r"\b(\d{2,4})\s*(?:[-\u2013\u2014]|do|to|and|i)\s*(\d{2,4})\s*(?:rijeci|rijec|words?)\b", t)
        if not m:
            m = _re.search(r"\b(?:izmedju|between)\s+(\d{2,4})\s*(?:i|and)\s*(\d{2,4})\s*(?:rijeci|words?)\b", t)
        if not m:
            return None
        a, b = int(m.group(1)), int(m.group(2))
        if a < 20 or b <= a or b > 5000:
            return None
        return (a, b)
    except Exception:
        return None

