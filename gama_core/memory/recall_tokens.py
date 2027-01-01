"""Extracted from gama_harness (_recall_tokens) into gama_core.memory.recall_tokens; live harness context resolved at call time."""


def _recall_tokens(harness, text):
    h = harness
    _RECALL_STOP = h._RECALL_STOP
    _folda = h._folda
    _re = h._re
    _recall_strip = h._recall_strip
    try:
        _f = _folda(_recall_strip(text).lower())
        return [w for w in _re.findall(r"[a-z0-9][a-z0-9\-]{2,}", _f)
                if w not in _RECALL_STOP and (any(c.isdigit() for c in w) or len(w) >= 6)]
    except Exception:
        return []

