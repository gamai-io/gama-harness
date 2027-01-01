"""Extracted from gama_harness (_core_needs_tools) into gama_core.agent.core_needs_tools; live harness context resolved at call time."""


def _core_needs_tools(harness, text, say=""):
    """Text/response asks for an action or a check -> full set of schemas."""
    h = harness
    _CORE_CLAIM_RE = h._CORE_CLAIM_RE
    _CORE_NEED_RE = h._CORE_NEED_RE
    _re = h._re
    t = str(text or "")
    s = str(say or "")
    if _CORE_NEED_RE.search(t):
        return True
    if _CORE_CLAIM_RE.search(s):
        return True
    if _re.search(r"(/tmp/|workspace/|[A-Za-z]:\\|\.txt\b|\.py\b|\.json\b|\.docx\b|\.xlsx\b)", t):
        return True
    return False

