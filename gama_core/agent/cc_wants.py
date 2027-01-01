"""Extracted from gama_harness (_cc_wants) into gama_core.agent.cc_wants; live harness context resolved at call time."""


def _cc_wants(harness, text):
    h = harness
    _CC_DICT_RE = h._CC_DICT_RE
    _CC_ITER_RE = h._CC_ITER_RE
    _CC_KEEP_SIG_RE = h._CC_KEEP_SIG_RE
    _CC_LIST_RE = h._CC_LIST_RE
    _CC_NO_HINTS_RE = h._CC_NO_HINTS_RE
    _CC_REC_RE = h._CC_REC_RE
    _re = h._re
    _t = str(text or "")
    _w = set()
    if _CC_LIST_RE.search(_t):
        _w.add("list comprehension")
    if _CC_DICT_RE.search(_t):
        _w.add("dict comprehension")
    if _CC_KEEP_SIG_RE.search(_t):
        _w.add("sacuvaj potpis")
    if _CC_NO_HINTS_RE.search(_t):
        _w.add("bez type hints")
    # CC_CODE_CONTEXT_V1 (CMP3 M05): "rekurzivno spajanje JSON objekata" is data merging, not a recursive function requirement.
    _code_ctx = bool(_re.search(r"(?i)(\bfunkcij\w*|\bfunction\w*|\bkod\b|\bcode\b|\bprogram\w*|\balgoritam\w*|\bskript\w*|\bscript\w*|\bdef\b|\bclass\b|\bimplement(?:iraj|irati|irana|irano|aciju|acije)\b)", _t))
    if _code_ctx and _CC_ITER_RE.search(_t):
        _w.add("iterativno")
    if _code_ctx and _CC_REC_RE.search(_t) and not _re.search(r'\bne\s+rekurzivn\w*', _t, _re.I):
        _w.add("rekurzivno")
    return _w

