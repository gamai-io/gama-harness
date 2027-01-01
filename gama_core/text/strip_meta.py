"""Extracted from gama_harness (_strip_meta) into gama_core.text.strip_meta; live harness context resolved at call time."""


def _strip_meta(harness, s):
    """STRIP_META_V1: ukloni model-razmisljanje (engleski 'Let me...', 'Now I have...') iz finalnog odgovora."""
    h = harness
    _META_RE = h._META_RE
    try:
        t = str(s or "")
        if not t:
            return t
        lines = [ln for ln in t.split("\n") if not _META_RE.match(ln.strip())]
        out = "\n".join(lines).strip()
        if not out:
            return "Nisam stigao do odgovora — reci konkretnije ili ponovi zahtjev."
        return out
    except Exception:
        return s

