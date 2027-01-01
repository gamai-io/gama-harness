"""Extracted from gama_harness (_oc_session) into gama_core.runtime.oc_session; live harness context resolved at call time."""


def _oc_session(harness, sid):
    h = harness
    _OC_BASE = h._OC_BASE
    _OC_LOCK = h._OC_LOCK
    _OC_SESS = h._OC_SESS
    requests = h.requests
    sid = str(sid or "default")
    with _OC_LOCK:
        oid = _OC_SESS.get(sid)
    if oid:
        return oid
    r = requests.post(_OC_BASE + "/session", json={"title": "gamacode " + sid}, timeout=30)
    j = r.json() or {}
    oid = j.get("id")
    if not oid:
        raise RuntimeError("oc session: %s" % str(j)[:150])
    with _OC_LOCK:
        _OC_SESS[sid] = oid
    return oid

