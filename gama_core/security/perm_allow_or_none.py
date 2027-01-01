"""Extracted from gama_harness (_perm_allow_or_none) into gama_core.security.perm_allow_or_none; live harness context resolved at call time."""


def _perm_allow_or_none(harness, name, args):
    """Quick check before approval; None if not hit by allow-list."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _perm_check = h._perm_check
    log = h.log
    try:
        _sid = str(_CUR_SID_V.get() or "")
        _hit, _pat = _perm_check(_sid, name, args)
        if _hit:
            log("PERMISSIONS_ALLOW_V1: matched %s" % _pat)
            return {"ok": True, "allowed": True, "permission": _pat,
                    "note": "PERMISSIONS_ALLOW_V1: executed without prompting (allow-list)"}
    except Exception:
        pass
    return None

