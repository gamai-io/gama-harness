"""Extracted from gama_harness (_perm_session_approve) into gama_core.security.perm_session_approve; live harness context resolved at call time."""


def _perm_session_approve(harness, sid, tool, text, args=None):
    """SESSION_APPROVAL: 'allow for session' - sid+tool+target; TTL 24 h; non-destructive tools only."""
    h = harness
    _PERM_LOCK = h._PERM_LOCK
    _PERM_SESS = h._PERM_SESS
    _re = h._re
    log = h.log
    time = h.time
    try:
        _t = str(tool or "").lower()
        if not _t or _t in ("shell", "run", "bash", "exec", "gamashell", "super_sh"):
            _cmd = str(text or "")
            if _re.search(r"(?i)\brm\s+(-[a-z]*r|-rf|--recursive)\b.*\s(/\*?|~)(\s|$)|mkfs|dd\s+.*of=/dev",
                          _cmd):
                return False
        _pg = str(text or "").strip()
        if not _pg:
            return False
        with _PERM_LOCK:
            _PERM_SESS[(str(sid or ""), _t, _pg)] = time.time()
        log("PERMISSIONS_ALLOW_V1: session approve %s:%s" % (_t, _pg[:80]))
        return True
    except Exception:
        return False

