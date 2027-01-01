"""Extracted from gama_harness (_strip_count_annotation) into gama_core.text.strip_count_annotation; live harness context resolved at call time."""


def _strip_count_annotation(harness, say, n=None):
    """Strip trailing meta count annotations like "(20 riječi)" / "20 words" that models append."""
    h = harness
    _re = h._re
    s = str(say or "")
    _n = str(int(n)) if n else r"\d+"
    s2 = _re.sub(r"(?is)\s*[\[\]\(\)]?\s*(?:tacno\s+|tačno\s+|exactly\s+)?" + _n + r"\s+(?:rijeci|riječi|reci|reči|words?)\s*[\[\]\(\)]?\s*[.!]?\s*$", "", s).strip()
    return s2 if s2 else s

