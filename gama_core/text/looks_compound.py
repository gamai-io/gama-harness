"""Extracted from gama_harness (_looks_compound) into gama_core.text.looks_compound; live harness context resolved at call time."""


def _looks_compound(harness, text):
    """COMPOUND_TASK_V1: a multi-part task is NEVER solved via fastpath (6 tools in one)."""
    h = harness
    _COMPOUND_VERBS = h._COMPOUND_VERBS
    _folda = h._folda
    _re = h._re
    _t = _folda(str(text or "").lower())
    if not _t:
        return False
    if _re.search(r'\(\s*\d+\s*\)|(^|\s)\d+\s*\)', _t):      # (1) ... 2) ...
        return True
    _v = sum(1 for w in _COMPOUND_VERBS if _re.search(r'\b%s' % _re.escape(_folda(w)), _t))
    if _v >= 2:
        return True
    if _t.count(",") >= 3 or _t.count(";") >= 2:
        return True
    return False

