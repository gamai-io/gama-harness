"""Extracted from gama_harness (_code_single_wanted) into gama_core.agent.code_single_wanted; live harness context resolved at call time."""


def _code_single_wanted(harness, text):
    h = harness
    _CODE_SINGLE_RE = h._CODE_SINGLE_RE
    _FAST_CODE_HARD_ACT_RE = h._FAST_CODE_HARD_ACT_RE
    t = str(text or "")
    if not t.strip():
        return False
    if _FAST_CODE_HARD_ACT_RE.search(t):
        return False
    return bool(_CODE_SINGLE_RE.search(t))

