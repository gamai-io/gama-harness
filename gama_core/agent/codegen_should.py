"""Extracted from gama_harness (_codegen_should) into gama_core.agent.codegen_should; live harness context resolved at call time."""


def _codegen_should(harness, text):
    h = harness
    _CODEGEN_RE = h._CODEGEN_RE
    _is_multistep = h._is_multistep
    _plan_is_complex = h._plan_is_complex
    _re = h._re
    try:
        t = str(text or "").strip()
        if not _CODEGEN_RE.search(t) or len(t) > 180:
            return False
        if _re.search(r"(?i)(pokreni|izvrsi|izvrši|primjer|primjeru|testiraj|provjeri)", t) and _re.search(r"(?i)\b(funkcij\w*|skript\w*|algorit\w*)\b", t):
            return True
        if _re.search(r"(?i)(projekat|repo\b|postojec|postoje[cć]|fajl|file\b|utils|u\s+kodu|integri|refaktor|testiraj|debug|popravi|izmijeni|dodaj\s+u)", t):
            return False
        if _plan_is_complex(t):
            return False
        if _is_multistep(t) and not _re.search(r"(?i)(pokreni|izvrsi|izvrši|testiraj|primjer|primjeru|provjeri)", t):
            return False
        return True
    except Exception:
        return False

