"""Extracted from gama_harness (_external_sanitize) into gama_core.security.external_sanitize; live harness context resolved at call time."""


def _external_sanitize(harness, s):
    """EXTERNAL_MODE_V1 net: never leak internal infrastructure/business identifiers in public output."""
    h = harness
    EXTERNAL = h.EXTERNAL
    _EXT_LEAK_STRICT_RE = h._EXT_LEAK_STRICT_RE
    _REFUSE_MARKERS = h._REFUSE_MARKERS
    _REPLACE_MARKERS = h._REPLACE_MARKERS
    _product_desktop = h._product_desktop
    _re = h._re
    if not EXTERNAL or not s:
        return s
    try:
        out = str(s)
        low = out.lower()
        if _EXT_LEAK_STRICT_RE.search(out):
            return "I don't have that information."
        if _product_desktop():
            return out  # DESKTOP_NO_NUKE_V1: local desktop answers may mention localhost/127.0.0.1/local paths/hostnames
        ip = bool(_re.search(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", low))
        hits = sum(1 for m in _REFUSE_MARKERS if m in low)
        hostlike = ("DESKTOP-" in out.upper()) or ("WIN-K" in out.upper())
        if ip or hostlike or hits >= 2:
            return "I don't have that information."
        for m in _REPLACE_MARKERS:
            out = _re.sub(_re.escape(m), "local environment", out, flags=_re.I)
        return out
    except Exception:
        return s

