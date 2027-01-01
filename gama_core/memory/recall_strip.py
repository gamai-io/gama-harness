"""Extracted from gama_harness (_recall_strip) into gama_core.memory.recall_strip; live harness context resolved at call time."""


def _recall_strip(harness, text):
    """Remove the instruction prefix ("without tools and without writes:", "only from memory ...") before classification."""
    h = harness
    _re = h._re
    try:
        _q = str(text or "").strip()
        _q = _re.sub(r"(?i)^\s*(?:bez\s+(?:ikakvih?\s+)?alata(?:\s+i\s+bez\s+upisa)?|"
                     r"bez\s+upisa|samo\s+iz\s+sje[cć]anja[^:\n]*|iz\s+sje[cć]anja[^:\n]*)\s*[:,\-]?\s*",
                     "", _q)
        return _q.strip()
    except Exception:
        return str(text or "")

