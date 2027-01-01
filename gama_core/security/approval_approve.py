"""Extracted from gama_harness (_approval_approve) into gama_core.security.approval_approve; live harness context resolved at call time."""


def _approval_approve(harness, aid, sid, action="approve"):
    h = harness
    _APPROVALS_LOCK = h._APPROVALS_LOCK
    _approvals_enabled = h._approvals_enabled
    _approvals_prune = h._approvals_prune
    _approvals_read = h._approvals_read
    _approvals_write = h._approvals_write
    _hmac_eq = h._hmac_eq
    time = h.time
    if not _approvals_enabled():
        return {"ok": False, "err": "approval flow je iskljucen (GAMA_APPROVALS_FLOW=0)"}
    _aid = str(aid or "").strip()
    _sid = str(sid or "").strip()[:200]
    if not _aid or not _sid:
        return {"ok": False, "err": "id and sid are required"}
    _act = str(action or "approve").strip().lower()
    _deny = _act in ("deny", "denied", "reject", "rejected")
    if not _deny and _act not in ("approve", "approved", "allow"):
        return {"ok": False, "err": "unknown action: %s" % _act}
    _now = int(time.time())
    with _APPROVALS_LOCK:
        _d = _approvals_prune(_approvals_read(), _now)
        _it = (_d.get("items") or {}).get(_aid)
        if not isinstance(_it, dict):
            return {"ok": False, "err": "unknown or expired approval id"}
        if not _hmac_eq(str(_it.get("sid") or "").encode("utf-8"), _sid.encode("utf-8")):
            return {"ok": False, "err": "sid se ne poklapa"}
        if _it.get("used"):
            return {"ok": False, "err": "approval has already been used"}
        if int(_it.get("expires") or 0) <= _now:
            _d["items"].pop(_aid, None)
            _approvals_write(_d)
            return {"ok": False, "err": "approval je istekao"}
        if _deny:
            _it["approved"] = False
            _it["denied"] = True
            _it["used"] = True
            _it["used_ts"] = _now
            _it["denied_ts"] = _now
            _approvals_write(_d)
            return {"ok": True, "denied": True, "id": _aid, "tool": _it.get("tool"),
                    "expires_s": int(_it["expires"]) - _now}
        _it["approved"] = True
        _it["approved_ts"] = _now
        _approvals_write(_d)
        return {"ok": True, "id": _aid, "tool": _it.get("tool"),
                "expires_s": int(_it["expires"]) - _now}

