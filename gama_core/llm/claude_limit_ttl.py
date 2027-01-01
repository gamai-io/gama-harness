"""Extracted from gama_harness (_claude_limit_ttl) into gama_core.llm.claude_limit_ttl; live harness context resolved at call time."""


def _claude_limit_ttl(harness, text):
    """CLAUDE_LIMIT_TTL_V1: if the message says 'resets 5:40am' -> TTL until that time (max 6h),
    otherwise GAMA_CLAUDE_LIMIT_TTL (default 600s)."""
    h = harness
    _re = h._re
    os = h.os
    time = h.time
    try:
        _def = float(os.environ.get("GAMA_CLAUDE_LIMIT_TTL", "600") or 600)
    except Exception:
        _def = 600.0
    try:
        _m = _re.search(r"reset[s]?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)", str(text or ""), _re.I)
        if not _m:
            return max(60.0, min(3600.0, _def))
        _h = int(_m.group(1)) % 12
        if str(_m.group(3)).lower() == "pm":
            _h += 12
        _mi = int(_m.group(2) or 0)
        _now = time.localtime()
        _target = time.mktime((_now.tm_year, _now.tm_mon, _now.tm_mday, _h, _mi, 0, 0, 0, -1))
        if _target <= time.time():
            _target += 86400
        return max(60.0, min(3600.0, _target - time.time() + 30))
    except Exception:
        return max(60.0, min(3600.0, _def))

