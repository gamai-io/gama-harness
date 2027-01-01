"""Extracted from gama_harness (_stop_register_sid) into gama_core.runtime.stop_register_sid; live harness context resolved at call time."""


def _stop_register_sid(harness, sid, token):
    """Remember which client holds the sid -> /stop without sid can stop ONLY that client."""
    h = harness
    _STOP_SID_CLIENT = h._STOP_SID_CLIENT
    _STOP_SID_CLIENT_LOCK = h._STOP_SID_CLIENT_LOCK
    _STOP_SID_CLIENT_MAX = h._STOP_SID_CLIENT_MAX
    _stop_client_key = h._stop_client_key
    _k = _stop_client_key(token)
    if not sid or not _k:
        return
    with _STOP_SID_CLIENT_LOCK:
        _STOP_SID_CLIENT[str(sid)] = _k
        while len(_STOP_SID_CLIENT) > _STOP_SID_CLIENT_MAX:
            try:
                _STOP_SID_CLIENT.pop(next(iter(_STOP_SID_CLIENT)))
            except Exception:
                break

