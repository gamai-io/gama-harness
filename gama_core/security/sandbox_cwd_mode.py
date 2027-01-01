"""Extracted from gama_harness (_sandbox_cwd_mode) into gama_core.security.sandbox_cwd_mode; live harness context resolved at call time."""


def _sandbox_cwd_mode(harness, cwd):
    """Return (realpath, rw) or (None, err). /tmp = sandbox tmpfs (rw inside sandbox, no host /tmp)."""
    h = harness
    _SANDBOX_CWD_ROOTS = h._SANDBOX_CWD_ROOTS
    _fs_deny_name = h._fs_deny_name
    os = h.os
    try:
        _r = os.path.realpath(str(cwd or ""))
    except Exception:
        return None, "cwd se ne moze razrijesiti"
    if not _r or not os.path.isdir(_r):
        return None, "cwd ne postoji: %s" % str(cwd)
    if _r == "/tmp":
        return _r, False
    for _root in _SANDBOX_CWD_ROOTS:
        _rr = os.path.realpath(_root)
        if _r == _rr or _r.startswith(_rr.rstrip("/") + "/"):
            if _fs_deny_name(_r):
                return None, "cwd je osjetljiva putanja: %s" % _r
            return _r, True
    # CORE_CORRECTNESS_V5 / D3_COMPUTE_RO_V1 (2026-10-23): host /tmp working folders outside
    # the allowlist are bound READ-ONLY — enough for computing over a host file, without
    if _r.startswith("/tmp/"):
        if _fs_deny_name(_r):
            return None, "cwd je osjetljiva putanja: %s" % _r
        return _r, False
    return None, "cwd nije dozvoljen (dozvoljeni: %s; /tmp/* read-only)" % ", ".join(_SANDBOX_CWD_ROOTS)

