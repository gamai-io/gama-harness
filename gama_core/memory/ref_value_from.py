"""Extracted from gama_harness (_ref_value_from) into gama_core.memory.ref_value_from; live harness context resolved at call time."""


def _ref_value_from(harness, t):
    """Extract the ref VALUE from the text (e.g. 'that it is ref TEST-9' -> 'TEST-9').
    Requires a whole word (ref/referentni...) and a value that CONTAINS A DIGIT
    (prevents false 'refused'->'used', 'Ref'->echo, 'reference'->'erence')."""
    h = harness
    _REF_ASSIGN_RE = h._REF_ASSIGN_RE
    _REF_BAD_VALS = h._REF_BAD_VALS
    _re = h._re
    try:
        for m in _REF_ASSIGN_RE.finditer(str(t or "")):
            v = (m.group(1) or "").strip(" .,;:!?*`\"'")
            if not v:
                continue
            if v.lower() in _REF_BAD_VALS:
                continue
            if not _re.search(r"\d", v):
                continue
            return v
    except Exception:
        pass
    return None

