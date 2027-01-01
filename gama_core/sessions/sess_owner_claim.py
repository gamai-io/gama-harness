"""Extracted from gama_harness (_sess_owner_claim) into gama_core.sessions.sess_owner_claim; live harness context resolved at call time."""


def _sess_owner_claim(harness, sid, token):
    h = harness
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    _sess_owners_save = h._sess_owners_save
    _sid_owner_hash = h._sid_owner_hash
    log = h.log
    threading = h.threading
    time = h.time
    _h = _sid_owner_hash(token, sid)
    if not sid or not _h:
        return _h
    _need = False
    with SESS_OWNERS_LOCK:
        if str(sid) not in SESS_OWNERS:
            SESS_OWNERS[str(sid)] = {"h": _h, "ts": int(time.time())}
            _need = True
    if _need:
        try:  # OWNER_CLAIM_ASYNC_V1: save does not block the first request of a new session (~0.7 s)
            threading.Thread(target=_sess_owners_save, daemon=True, name="owner-save").start()
        except Exception:
            _sess_owners_save()
        log("EP07_OWNER_CLAIM_V1 sid=%s" % str(sid)[:60])
    return _h

