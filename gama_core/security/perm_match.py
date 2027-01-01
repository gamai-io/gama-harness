"""Extracted from gama_harness (_perm_match) into gama_core.security.perm_match; live harness context resolved at call time."""


def _perm_match(harness, pattern, tool, text):
    """Exact match (glob without wildcard) or fnmatch glob over command/path."""
    h = harness
    fnmatch = h.fnmatch
    try:
        _p = str(pattern or "").strip()
        if ":" not in _p:
            return False
        _pt, _pg = _p.split(":", 1)
        if _pt.strip().lower() != str(tool or "").strip().lower():
            return False
        _pg = _pg.strip()
        _tx = str(text or "")
        if not _pg or not _tx:
            return False
        if not any(c in _pg for c in "*?["):
            return _tx == _pg
        return bool(fnmatch.fnmatchcase(_tx, _pg))
    except Exception:
        return False

