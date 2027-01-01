"""Extracted from gama_harness (_approval_record) into gama_core.security.approval_record; live harness context resolved at call time."""


def _approval_record(harness, tool, args, sid, rule=""):
    h = harness
    _APPROVALS_LOCK = h._APPROVALS_LOCK
    _approvals_enabled = h._approvals_enabled
    _approvals_hash = h._approvals_hash
    _approvals_prune = h._approvals_prune
    _approvals_public = h._approvals_public
    _approvals_read = h._approvals_read
    _approvals_ttl = h._approvals_ttl
    _approvals_write = h._approvals_write
    os = h.os
    time = h.time
    if not _approvals_enabled() or not str(sid or ""):
        return None
    _sid = str(sid)[:200]
    _h = _approvals_hash(tool, args)
    _now = int(time.time())
    with _APPROVALS_LOCK:
        _d = _approvals_prune(_approvals_read(), _now)
        for _it in (_d.get("items") or {}).values():
            if (isinstance(_it, dict) and _it.get("tool") == str(tool)
                    and _it.get("args_hash") == _h and _it.get("sid") == _sid
                    and not _it.get("used") and int(_it.get("expires") or 0) > _now):
                return _approvals_public(_it)
        _id = "ap-" + os.urandom(8).hex()
        while _id in (_d.get("items") or {}):
            _id = "ap-" + os.urandom(8).hex()
        _it = {"id": _id, "tool": str(tool), "args_hash": _h, "sid": _sid,
               "rule": str(rule or ""), "ts": _now, "expires": _now + _approvals_ttl(),
               "approved": False, "approved_ts": None, "used": False, "used_ts": None}
        _d["items"][_id] = _it
        _approvals_write(_d)
        return _approvals_public(_it)

