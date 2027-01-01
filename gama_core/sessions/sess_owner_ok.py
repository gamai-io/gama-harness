"""Extracted from gama_harness (_sess_owner_ok) into gama_core.sessions.sess_owner_ok; live harness context resolved at call time."""


def _sess_owner_ok(harness, sid, token):
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    _hmac_eq = h._hmac_eq
    _sid_owner_hash = h._sid_owner_hash
    _h = _sid_owner_hash(token, sid)
    with SESS_OWNERS_LOCK:
        _cur = SESS_OWNERS.get(str(sid))
    if not isinstance(_cur, dict) or not _cur.get("h"):
        return None
    return bool(_h) and _hmac_eq(str(_cur.get("h")), str(_h))

