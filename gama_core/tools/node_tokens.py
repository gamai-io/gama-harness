"""Extracted from gama_harness (_node_tokens) into gama_core.tools.node_tokens; live harness context resolved at call time."""


def _node_tokens(harness, text):
    """ROUTER_PRECISION_V1: return only 'host-like' tokens from 'on/in/via X'.
    Never a file/function name (test_calc, foo.py, /tmp/x.py) or a generic word."""
    h = harness
    _HOST_PREP_RE = h._HOST_PREP_RE
    _HOST_STOPWORDS = h._HOST_STOPWORDS
    _folda = h._folda
    _re = h._re
    try:
        t = str(text or "")
        if not t.strip():
            return []
        out = []
        for m in _HOST_PREP_RE.finditer(t):
            raw = m.group(1)
            tok = _folda(raw.lower())
            if not tok or tok in _HOST_STOPWORDS:
                continue
            if _re.search(r"[_./\\]", raw):
                continue
            if not _re.fullmatch(r"[a-z][a-z0-9\-]{1,30}", tok):
                continue
            if tok not in out:
                out.append(tok)
        return out
    except Exception:
        return []

