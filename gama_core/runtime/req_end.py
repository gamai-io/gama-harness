"""Extracted from gama_harness (_req_end) into gama_core.runtime.req_end; live harness context resolved at call time."""


def _req_end(harness, rid):
    h = harness
    _REQ_ACTIVE = h._REQ_ACTIVE
    _REQ_LOCK = h._REQ_LOCK
    log = h.log
    time = h.time
    try:
        _rec = None
        with _REQ_LOCK:
            _rec = _REQ_ACTIVE.pop(rid, None)
        if _rec:
            try:
                _ms = int((time.time() - float(_rec.get("start_ts") or 0)) * 1000)
            except Exception:
                _ms = -1
            if _ms > 5000:
                log("SLOW_REQ %s %s %dms" % (_rec.get("method") or "?",
                                             _rec.get("path") or "?", _ms))
    except Exception:
        pass

