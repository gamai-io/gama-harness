"""Extracted from gama_harness (_recall_snippets) into gama_core.memory.recall_snippets; live harness context resolved at call time."""


def _recall_snippets(harness, hits, n=2):
    """RECALL_SYNTH_V1 fallback: top-N raw hits WITH SOURCE (no fabrication)."""
    _h = harness
    _out = []
    for h in hits[:n]:
        _ref = str(h.get("ref") or "?")
        _tx = str(h.get("text") or h.get("content") or "").replace("\n", " ").strip()[:260]
        if _tx:
            _out.append("- %s\n  %s" % (_ref, _tx))
    return "\n".join(_out)

