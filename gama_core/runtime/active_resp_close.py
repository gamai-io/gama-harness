"""Extracted from gama_harness (_active_resp_close) into gama_core.runtime.active_resp_close; live harness context resolved at call time."""


def _active_resp_close(harness, sid):
    h = harness
    _ACTIVE_HTTP_LOCK = h._ACTIVE_HTTP_LOCK
    _ACTIVE_HTTP_RESP = h._ACTIVE_HTTP_RESP
    try:
        with _ACTIVE_HTTP_LOCK:
            r = _ACTIVE_HTTP_RESP.pop(str(sid), None)
        if r is not None:
            try:
                r.close()
            except Exception:
                pass
    except Exception:
        pass

