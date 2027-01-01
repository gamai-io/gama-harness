"""Extracted from gama_harness (_stream_ticket_consume) into gama_core.runtime.stream_ticket_consume; live harness context resolved at call time."""


def _stream_ticket_consume(harness, ticket, sid="", token=""):
    """Return ticket's sid if valid (and then permanently consume it), otherwise None.
    STREAM_TICKET_BIND_V1: a ticket without sid must not be bound to someone else's sid from the query.
    N-03: ticket is consumed even on wrong sid (existing security test
    test_consume_wrong_sid_rejected_and_burned) to prevent replay/probing."""
    h = harness
    _STREAM_TICKETS = h._STREAM_TICKETS
    _STREAM_TICKETS_LOCK = h._STREAM_TICKETS_LOCK
    _hmac_eq = h._hmac_eq
    time = h.time
    _tk = str(ticket or "")
    if not _tk:
        return None
    _now = time.time()
    with _STREAM_TICKETS_LOCK:
        _rec = _STREAM_TICKETS.pop(_tk, None)
    if not isinstance(_rec, dict):
        return None
    try:
        if float(_rec.get("exp") or 0) <= _now:
            return None
    except Exception:
        return None
    _rsid = str(_rec.get("sid") or "")
    _qsid = str(sid or "")
    if _rsid:
        if _qsid and _qsid != _rsid:
            return None
        _qsid = _rsid
    elif _qsid:
        return None
    _rtok = str(_rec.get("tok") or "")
    if _rtok and str(token or ""):
        if not _hmac_eq(_rtok, str(token or "")):
            return None
    return _qsid

