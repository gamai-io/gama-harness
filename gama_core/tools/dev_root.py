"""Extracted from gama_harness (_dev_root) into gama_core.tools.dev_root; live harness context resolved at call time."""


def _dev_root(harness, p, create=False):
    """NATIVE_TOOLS_7_V1: realpath if under workspace, /tmp/bench_native, workspace (+work), otherwise None."""
    h = harness
    _DEV_ROOTS = h._DEV_ROOTS
    _dev_real = h._dev_real
    _external_profile = h._external_profile
    _fs_ok = h._fs_ok
    os = h.os
    _r = _dev_real(p)
    if not _r:
        return None
    if _external_profile():
        return _fs_ok(_r, create=create)
    for _root in _DEV_ROOTS:
        _rr = _dev_real(_root)
        if _r == _rr or _r.startswith(_rr.rstrip("/") + "/"):
            if create:
                try:
                    os.makedirs(_rr, exist_ok=True)
                except Exception:
                    pass
            return _r
    return None

