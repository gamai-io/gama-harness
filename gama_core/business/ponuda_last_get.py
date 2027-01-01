"""Extracted from gama_harness (_ponuda_last_get) into gama_core.business.ponuda_last_get; live harness context resolved at call time."""


def _ponuda_last_get(harness, sid):
    h = harness
    WORKDIR = h.WORKDIR
    _PONUDA_LAST = h._PONUDA_LAST
    _PONUDA_LAST_LOCK = h._PONUDA_LAST_LOCK
    json = h.json
    os = h.os
    _sid = str(sid or "")
    if not _sid:
        return None
    try:
        with _PONUDA_LAST_LOCK:
            rec = _PONUDA_LAST.get(_sid)
        if rec:
            return rec
        with open(os.path.join(WORKDIR, "_ponuda_last.json"), encoding="utf-8") as _f:
            d = json.load(_f) or {}
        rec = d.get(_sid)
        if rec:
            with _PONUDA_LAST_LOCK:
                _PONUDA_LAST[_sid] = rec
        return rec
    except Exception:
        return None

