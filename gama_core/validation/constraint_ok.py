"""Extracted from gama_harness (_constraint_ok) into gama_core.validation.constraint_ok; live harness context resolved at call time."""


def _constraint_ok(harness, say, c):
    h = harness
    _re = h._re
    _strip_count_annotation = h._strip_count_annotation
    s = str(say or "")
    if c.get("n"):
        s_chk = _strip_count_annotation(s, c.get("n"))
        # CONSTRAINT_COUNT_DIAK_V1 (2026-11-27): ASCII regex broke words with diacritics
        ws = _re.findall(r"\S+", s_chk)  # same counting as in the prose path (CONSTRAINT_COUNT_ALIGN_V1)
        if len(ws) != int(c["n"]):
            return False
    else:
        ws = _re.findall(r"\S+", s)
    if c.get("letter") and str(c["letter"]).lower() in s.lower():
        return False
    if c.get("include") and str(c["include"]).lower() not in s.lower():
        return False
    return True

