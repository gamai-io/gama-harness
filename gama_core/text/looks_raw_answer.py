"""Extracted from gama_harness (_looks_raw_answer) into gama_core.text.looks_raw_answer; live harness context resolved at call time."""


def _looks_raw_answer(harness, s):
    h = harness
    _MOTOR_RAW_RE = h._MOTOR_RAW_RE
    s = str(s or "").strip()
    if not s or len(s) > 700:
        return False
    if s.count('\n') >= 1 and s.count('. ') == 0:
        return True
    if _MOTOR_RAW_RE.match(s):
        return True
    if '\t' in s:
        return True
    return False

