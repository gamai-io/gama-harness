"""Extracted from gama_harness (_sess_owners_backfill) into gama_core.sessions.sess_owners_backfill; live harness context resolved at call time."""


def _sess_owners_backfill(harness):
    """Legacy migration: bind existing sessions without an owner to the current token."""
    h = harness
    CONFIG = h.CONFIG
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_OWNERS = h.SESS_OWNERS
    SESS_OWNERS_LOCK = h.SESS_OWNERS_LOCK
    _sess_owners_save = h._sess_owners_save
    _sid_owner_hash = h._sid_owner_hash
    log = h.log
    time = h.time
    try:
        _tok = str(CONFIG.get("token") or "")
        if not _tok:
            return
        with SESSIONS_LOCK:
            _sids = list(SESSIONS.keys())
        _n = 0
        with SESS_OWNERS_LOCK:
            for _s in _sids:
                if str(_s) not in SESS_OWNERS:
                    SESS_OWNERS[str(_s)] = {"h": _sid_owner_hash(_tok, _s), "ts": int(time.time()), "backfill": True}
                    _n += 1
        if _n:
            _sess_owners_save()
            log("EP07_OWNER_BACKFILL_V1: %d sesija vezano na trenutni token" % _n)
    except Exception:
        pass

