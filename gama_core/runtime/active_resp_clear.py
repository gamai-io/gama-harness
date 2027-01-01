"""Extracted from gama_harness (_active_resp_clear) into gama_core.runtime.active_resp_clear; live harness context resolved at call time."""


def _active_resp_clear(harness, sid, r=None):
    h = harness
    _ACTIVE_HTTP_LOCK = h._ACTIVE_HTTP_LOCK
    _ACTIVE_HTTP_RESP = h._ACTIVE_HTTP_RESP
    try:
        with _ACTIVE_HTTP_LOCK:
            if r is None or _ACTIVE_HTTP_RESP.get(str(sid)) is r:
                _ACTIVE_HTTP_RESP.pop(str(sid), None)
    except Exception:
        pass

