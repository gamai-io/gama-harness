"""Extracted from gama_harness (_is_memory_write_intent) into gama_core.agent.is_memory_write_intent; live harness context resolved at call time."""


def _is_memory_write_intent(harness, text):
    """MEM_WRITE_BEATS_RECALL_V1: 'remember ...' is a WRITE, not a question; must not go into the recall branch."""
    h = harness
    _MEM_WRITE_RE = h._MEM_WRITE_RE
    try:
        return bool(_MEM_WRITE_RE.match(str(text or "")))
    except Exception:
        return False

