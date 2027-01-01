"""Extracted from gama_harness (_perm_candidates) into gama_core.security.perm_candidates; live harness context resolved at call time."""


def _perm_candidates(harness, tool, args):
    """All target forms for matching: full command, first word + glob, realpath path."""
    h = harness
    _perm_target = h._perm_target
    os = h.os
    _out = []
    _tx = _perm_target(tool, args)
    if not _tx:
        return _out
    _out.append(_tx)
    if str(tool or "").lower() in ("shell", "run", "bash", "exec", "gamashell", "super_sh"):
        _tok = _tx.strip().split()
        if _tok:
            _out.append(_tok[0])
    else:
        try:
            _out.append(os.path.realpath(_tx))
        except Exception:
            pass
    return list(dict.fromkeys(x for x in _out if x))

