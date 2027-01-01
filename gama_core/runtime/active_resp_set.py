"""Extracted from gama_harness (_active_resp_set) into gama_core.runtime.active_resp_set; live harness context resolved at call time."""


def _active_resp_set(harness, sid, r):
    h = harness
    _ACTIVE_HTTP_LOCK = h._ACTIVE_HTTP_LOCK
    _ACTIVE_HTTP_RESP = h._ACTIVE_HTTP_RESP
    try:
        if sid and r is not None:
            with _ACTIVE_HTTP_LOCK:
                _ACTIVE_HTTP_RESP[str(sid)] = r
    except Exception:
        pass

