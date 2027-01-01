"""Extracted from gama_harness (_req_begin) into gama_core.runtime.req_begin; live harness context resolved at call time."""


def _req_begin(harness, method, path):
    h = harness
    _REQ_ACTIVE = h._REQ_ACTIVE
    _REQ_LOCK = h._REQ_LOCK
    _REQ_SEQ = h._REQ_SEQ
    threading = h.threading
    time = h.time
    try:
        with _REQ_LOCK:
            _REQ_SEQ[0] = int(_REQ_SEQ[0]) + 1
            _rid = _REQ_SEQ[0]
            _REQ_ACTIVE[_rid] = {"tid": threading.get_ident(),
                                 "method": str(method or ""),
                                 "path": str(path or "").split("?", 1)[0][:300],
                                 "start_ts": time.time()}
        return _rid
    except Exception:
        return None

