"""Extracted from gama_harness (_sister_kind) into gama_core.agent.sister_kind; live harness context resolved at call time."""


def _sister_kind(harness, text):
    """Deterministic selection of 'kind' from the text (no LLM) — SISTER_KIND_V1."""
    h = harness
    _SISTER_KIND_RE = h._SISTER_KIND_RE
    t = str(text or "")
    for k, rx in _SISTER_KIND_RE:
        if rx.search(t):
            return k
    return ""

