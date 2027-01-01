"""Extracted from gama_harness (_owner_active) into gama_core.security.owner_active; live harness context resolved at call time."""


def _owner_active(harness, sid=None):
    """OWNER_FS_BYPASS_V1: owner = zero FS restrictions, but ONLY for their own sid.

    OWNER_WINDOW_SID_V1 (2026-12-01): previously a single global 120 s window gave
    full FS access to ALL sessions (any owner call opened it).
    Now: owner token, or its sid, or a per-sid window; the global window only
    if the owner marked it from loopback (worker thread without a sid).
    """
    h = harness
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _OWNER_LAST = h._OWNER_LAST
    _OWNER_SIDS = h._OWNER_SIDS
    _cur_sid_any = h._cur_sid_any
    _is_owner_token = h._is_owner_token
    _owner_token_ok = h._owner_token_ok
    _token_admin_ok = h._token_admin_ok
    time = h.time
    try:
        if _owner_token_ok():
            return True
        _s = str(sid or "")
        if not _s:
            try:
                _s = str(_cur_sid_any() or "")
            except Exception:
                _s = ""
        if _s:
            if _s in _OWNER_SIDS:
                return True
            _d = _OWNER_LAST.get("by_sid") or {}
            if (time.time() - float(_d.get(_s) or 0.0)) < 120.0:
                return True
            return False
        if not (bool(_OWNER_LAST.get("loopback")) and
                (time.time() - float(_OWNER_LAST.get("ts") or 0.0)) < 120.0):
            return False
        # OWNER_LOOPBACK_TOKEN_V1 (security audit 19.12.2026): globalni loopback prozor
        # OWNER_NO_EMPTY_TOKEN_V1: an empty token must NEVER get the global owner window
        try:
            _ct = str(_CUR_TOKEN_V.get() or "")
            if not _ct:
                return False
            return bool(_owner_token_ok(_ct) or _token_admin_ok(_ct) or _is_owner_token(_ct))
        except Exception:
            return False
    except Exception:
        return False

