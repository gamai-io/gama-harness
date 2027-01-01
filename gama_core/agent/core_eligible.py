"""Extracted from gama_harness (_core_eligible) into gama_core.agent.core_eligible; live harness context resolved at call time."""


def _core_eligible(harness, text):
    """Ordinary query (no specific tool-intent) -> CORE schemas for the first call."""
    h = harness
    _CORE_EXCLUDE_RE = h._CORE_EXCLUDE_RE
    t = str(text or "")
    if not t.strip():
        return False
    return not bool(_CORE_EXCLUDE_RE.search(t))

