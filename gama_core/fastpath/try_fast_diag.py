"""Extracted from gama_harness (try_fast_diag) into gama_core.fastpath.try_fast_diag; live harness context resolved at call time."""


def try_fast_diag(harness, text):
    """SHORT_DIAG_V1: 'not working' -> ask what exactly (without scanning the whole system)."""
    h = harness
    _diag_phrase = h._diag_phrase
    if not _diag_phrase(text):
        return None
    return {"ok": True,
            "say": "What exactly isn't working — the harness, a tool, a node, the network, or something else?"
                   "Reci konkretno (npr. 'provjeri disk', 'gama who', 'testiraj <X>') pa provjerim.",
            "engine": "clarify", "fastpath": "diag_clarify", "steps": 0, "trajectory": []}

