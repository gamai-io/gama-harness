"""Extracted from gama_harness (_approve_sid_on) into gama_core.security.approve_sid_on; live harness context resolved at call time."""


def _approve_sid_on(harness, sid):
    """APPROVE_MODE_V1: whether diff-approve is enabled for this session (UI sends approve_edits=true)."""
    h = harness
    _APPROVE_LOCK = h._APPROVE_LOCK
    _APPROVE_SIDS = h._APPROVE_SIDS
    _agent_mode = h._agent_mode
    _owner_active = h._owner_active
    _owner_token_ok = h._owner_token_ok
    os = h.os
    time = h.time
    try:
        try:
            if _owner_token_ok() or _owner_active(str(sid or "")):
                return False
        except Exception:
            pass
        if str(os.environ.get("GAMA_APPROVE_EDITS", "0")).lower() in ("1", "true", "on", "yes"):
            return True
        if _agent_mode(sid) == "manual":
            return True
        if _agent_mode(sid) in ("acceptedits", "bypass", "auto"):
            return False
        with _APPROVE_LOCK:
            _t = _APPROVE_SIDS.get(str(sid or ""))
        return bool(_t and (time.time() - _t) < 3600)
    except Exception:
        return False

