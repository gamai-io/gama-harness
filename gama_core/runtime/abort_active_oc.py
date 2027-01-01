"""Extracted from gama_harness (abort_active_oc) into gama_core.runtime.abort_active_oc; live harness context resolved at call time."""


def abort_active_oc(harness, sid=None):
    """Abort active opencode-server request; when sid is given only that session's request."""
    h = harness
    _OC_ACTIVE = h._OC_ACTIVE
    _OC_ACTIVE_BY_SID = h._OC_ACTIVE_BY_SID
    _OC_ACTIVE_LOCK = h._OC_ACTIVE_LOCK
    _OC_BASE = h._OC_BASE
    requests = h.requests
    try:
        oid = None
        if sid is not None:
            with _OC_ACTIVE_LOCK:
                oid = _OC_ACTIVE_BY_SID.get(str(sid or ""))
            if not oid:
                return False
        else:
            oid = _OC_ACTIVE[0]
        if not oid:
            return False
        try:
            requests.post(_OC_BASE + "/session/%s/abort" % oid, timeout=5)
        except Exception:
            pass
        return True
    except Exception:
        return False

