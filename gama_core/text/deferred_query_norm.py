"""Extracted from gama_harness (_deferred_query_norm) into gama_core.text.deferred_query_norm; live harness context resolved at call time."""


def _deferred_query_norm(harness, q):
    """Lazy search: convert a tool name with underscores into words (sql_query -> sql query)."""
    h = harness
    _s = str(q or "").strip()
    if _s and " " not in _s and "_" in _s:
        _s = _s.replace("_", " ")
    return _s

