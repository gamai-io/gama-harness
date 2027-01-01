"""Extracted from gama_harness (_review_answer_guard) into gama_core.validation.review_answer_guard; live harness context resolved at call time."""


def _review_answer_guard(harness, _o, block):
    """REVIEW_NO_FALSE_PASS_V1: if findings say 'not verified', the answer must not claim pass/clean."""
    h = harness
    _re = h._re
    if "nije provjereno" in str(block or "") and _re.search(
            r"(?i)\b(pass|sve je (u redu|ok)|nema (problema|gre[sš]aka|nalaza)|clean)\b", str(_o or "")):
        return ""
    return _o

