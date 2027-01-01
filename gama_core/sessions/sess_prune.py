"""Extracted from gama_harness (_sess_prune) into gama_core.sessions.sess_prune; live harness context resolved at call time."""


def _sess_prune(harness, maxn=None):
    """SESS_PRUNE_V1: cap number of sessions (default GAMA_MAX_SESSIONS=2000) by last ts."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _SESS_DELETED = h._SESS_DELETED
    os = h.os
    try:
        _mn = int(maxn if maxn is not None else (os.environ.get("GAMA_MAX_SESSIONS") or 2000))
    except Exception:
        _mn = 2000
    if _mn <= 0:
        return 0
    try:
        with SESSIONS_LOCK:
            if len(SESSIONS) <= _mn:
                return 0

            # SESS_PRUNE_ORDER_V1: cuvaj NAJJNOVIJE po redoslijedu umetanja
            # (ts=0 for new sessions must not reject them)
            _order = list(SESSIONS.keys())
            _drop = _order[:max(0, len(_order) - _mn)]
            for _k in _drop:
                SESSIONS.pop(_k, None)
                SESS_META.pop(_k, None)
                try:
                    _SESS_DELETED.add(str(_k))  # SESS_PRUNE_TOMBSTONE_V1: don't merge back from disk
                except Exception:
                    pass
            return len(_drop)
    except Exception:
        return 0

