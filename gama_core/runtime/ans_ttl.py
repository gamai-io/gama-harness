"""Extracted from gama_harness (_ans_ttl) into gama_core.runtime.ans_ttl; live harness context resolved at call time."""


def _ans_ttl(harness, t):
    """0 = ne kesiraj; 900 = procedura; 120 = cinjenica."""
    h = harness
    _ANS_FRESH = h._ANS_FRESH
    _ANS_PROC = h._ANS_PROC
    _folda = h._folda
    tl = _folda(str(t or "").lower())
    try:
        # SHORT_NO_CACHE_V1 (2026-10-21): kratki nastavci ("g", "ok", "da", "ne", "nastavi") zavise od
        if len(str(t or "").strip()) < 12:
            return 0
        if any(w in tl for w in _ANS_FRESH):
            return 0
        if any(w in tl for w in _ANS_PROC):
            return 900
    except Exception:
        pass
    return 120

