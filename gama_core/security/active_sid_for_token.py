"""Extracted from gama_harness (_active_sid_for_token) into gama_core.security.active_sid_for_token; live harness context resolved at call time."""


def _active_sid_for_token(harness, token):
    """STOP_NO_SID_V1 (2026-11-11): find the sid this client holds (most recent)."""
    h = harness
    _STOP_SID_CLIENT = h._STOP_SID_CLIENT
    _STOP_SID_CLIENT_LOCK = h._STOP_SID_CLIENT_LOCK
    _stop_client_key = h._stop_client_key
    _k = _stop_client_key(token)
    if not _k:
        return ""
    with _STOP_SID_CLIENT_LOCK:
        items = list(_STOP_SID_CLIENT.items())
    for _sid, _ck in reversed(items):
        if _ck == _k:
            return str(_sid)
    return ""

