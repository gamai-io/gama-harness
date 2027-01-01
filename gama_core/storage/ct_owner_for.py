"""Extracted from gama_harness (_ct_owner_for) into gama_core.storage.ct_owner_for; live harness context resolved at call time."""


def _ct_owner_for(harness, sid):
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    try:
        with SESS_OWNERS_LOCK:
            _r = SESS_OWNERS.get(str(sid or "")) or {}
        return str(_r.get("h") or "")
    except Exception:
        return ""

