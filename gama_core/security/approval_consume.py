"""Extracted from gama_harness (_approval_consume) into gama_core.security.approval_consume; live harness context resolved at call time."""


def _approval_consume(harness, tool, args, sid):
    h = harness
    _APPROVALS_LOCK = h._APPROVALS_LOCK
    _approvals_enabled = h._approvals_enabled
    _approvals_hash = h._approvals_hash
    _approvals_prune = h._approvals_prune
    _approvals_read = h._approvals_read
    _approvals_write = h._approvals_write
    time = h.time
    if not _approvals_enabled() or not str(sid or ""):
        return False
    _sid = str(sid)[:200]
    _h = _approvals_hash(tool, args)
    _now = int(time.time())
    with _APPROVALS_LOCK:
        _d = _approvals_prune(_approvals_read(), _now)
        _hit = None
        for _it in (_d.get("items") or {}).values():
            if (isinstance(_it, dict) and _it.get("tool") == str(tool)
                    and _it.get("args_hash") == _h and _it.get("sid") == _sid
                    and _it.get("approved") and not _it.get("used")
                    and int(_it.get("expires") or 0) > _now):
                _hit = _it
                break
        if not _hit:
            return False
        _hit["used"] = True
        _hit["used_ts"] = _now
        _approvals_write(_d)
        return True

