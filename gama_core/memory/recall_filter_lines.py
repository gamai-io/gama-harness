"""Extracted from gama_harness (_recall_filter_lines) into gama_core.memory.recall_filter_lines; live harness context resolved at call time."""


def _recall_filter_lines(harness, q, blob):
    """Keep only lines that actually share a content token with the question (no brain noise)."""
    h = harness
    _folda = h._folda
    _recall_tokens = h._recall_tokens
    try:
        _toks = _recall_tokens(q)
        if not _toks or not blob:
            return ""
        _keep = []
        for _ln in str(blob).splitlines():
            _lf = _folda(_ln.lower())
            if any(w[:6] in _lf for w in _toks):
                _keep.append(_ln)
        return "\n".join(_keep[:4])
    except Exception:
        return ""

