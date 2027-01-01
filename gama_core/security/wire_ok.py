"""Extracted from gama_harness (_wire_ok) into gama_core.security.wire_ok; live harness context resolved at call time."""


def _wire_ok(harness, path, must_dir=False):
    """Allowed roots for repo/patch (realpath; no /proc /sys /dev)."""
    h = harness
    _REVIEW_ROOTS = h._REVIEW_ROOTS
    os = h.os
    try:
        _p = os.path.realpath(os.path.expanduser(str(path or "").strip()))
    except Exception:
        return None
    if not _p or not os.path.exists(_p):
        return None
    if must_dir and not os.path.isdir(_p):
        return None
    for _r in _REVIEW_ROOTS:
        _rr = os.path.realpath(_r)
        if _p == _rr or _p.startswith(_rr.rstrip("/") + "/"):
            return _p
    return None

