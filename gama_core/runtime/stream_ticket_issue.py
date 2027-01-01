"""Extracted from gama_harness (_stream_ticket_issue) into gama_core.runtime.stream_ticket_issue; live harness context resolved at call time."""


def _stream_ticket_issue(harness, sid="", ttl=None, token=""):
    """Create a one-time stream ticket bound to sid and owner (not logged, not persisted)."""
    h = harness
    _STREAM_TICKETS = h._STREAM_TICKETS
    _STREAM_TICKETS_LOCK = h._STREAM_TICKETS_LOCK
    _stream_ticket_ttl = h._stream_ticket_ttl
    time = h.time
    import secrets as _secrets
    _ttl = _stream_ticket_ttl() if ttl is None else max(1, int(ttl))
    _tk = _secrets.token_urlsafe(24)
    _now = time.time()
    with _STREAM_TICKETS_LOCK:
        # pocisti istekle da mapa ne raste
        try:
            for _k in [k for k, v in _STREAM_TICKETS.items()
                       if float((v or {}).get("exp") or 0) <= _now]:
                _STREAM_TICKETS.pop(_k, None)
        except Exception:
            pass
        _STREAM_TICKETS[_tk] = {"exp": _now + _ttl, "sid": str(sid or "")[:200],
                                "tok": str(token or "")[:300]}
    return {"ticket": _tk, "expires_in": _ttl, "sid": str(sid or "")[:200]}

