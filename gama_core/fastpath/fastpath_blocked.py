"""Extracted from gama_harness (_fastpath_blocked) into gama_core.fastpath.fastpath_blocked; live harness context resolved at call time."""


def _fastpath_blocked(harness, text, internal=True):
    """Guard: web-compound OR multi-task (and internally when internal=True) -> NO fastpath (agent loop).
    internal=True for research (public web -> RULE #1); internal=False for crew (the persona is LOCAL, not a leak)."""
    h = harness
    _FASTPATH_ACTION_RE = h._FASTPATH_ACTION_RE
    _FASTPATH_COMPOUND_RE = h._FASTPATH_COMPOUND_RE
    _FASTPATH_CONJ_RE = h._FASTPATH_CONJ_RE
    _FASTPATH_INTERNAL_RE = h._FASTPATH_INTERNAL_RE
    _folda = h._folda
    t = _folda(str(text or "").lower())
    if not t:
        return True
    if internal and _FASTPATH_INTERNAL_RE.search(t):   # PRAVILO #1: nase interne stvari NE na javni web
        return True
    if _FASTPATH_COMPOUND_RE.search(t):
        return True
    if _FASTPATH_CONJ_RE.search(t) and _FASTPATH_ACTION_RE.search(t):
        return True
    return False

