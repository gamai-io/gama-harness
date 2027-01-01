"""Extracted from gama_harness (_vision_sanitize) into gama_core.media.vision_sanitize; live harness context resolved at call time."""


def _vision_sanitize(harness, t):
    """VISION_SANITIZE_V1: bbox/tool JSON -> ljudski opis (label), nikad sirovi JSON."""
    h = harness
    _re = h._re
    try:
        s = str(t or "")
        if _re.match(r"^\s*[\[{]", s) or "bbox" in s:
            m = _re.search(r'"label"\s*:\s*"([^"]{2,200})"', s)
            return ("Na ekranu: " + m.group(1)) if m else "Na slici je element interfejsa."
        return s
    except Exception:
        return str(t or "")

