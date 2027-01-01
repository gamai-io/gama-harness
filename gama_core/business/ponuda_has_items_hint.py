"""Extracted from gama_harness (_ponuda_has_items_hint) into gama_core.business.ponuda_has_items_hint; live harness context resolved at call time."""


def _ponuda_has_items_hint(harness, text):
    """PONUDA_ITEMS_HINT_V1: prepoznaj da tekst nosi sifru/model (XHD211, 17G183, XHD211:2, 795)."""
    h = harness
    _folda = h._folda
    _re = h._re
    try:
        t = _folda(str(text or "").lower())
        if _re.search(r"\b[0-9a-z]{3,14}\s*[:x]\s*\d+", t):
            return True
        if _re.search(r"\b\d{4,7}\b", t):
            return True
        if _re.search(r"\b[A-Za-z]{1,6}\d{2,}[A-Za-z0-9]*\b", t):
            return True  # XHD211 / 17G183 / GX21
        if _re.search(r"\b(ultra\s*max|ultramax|magnum|reactor|titan|graco|gx)\s*[-\s]*\d{2,4}[a-z]?\b", t):
            return True
    except Exception:
        pass
    return False

