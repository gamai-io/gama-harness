"""Extracted from gama_harness (_ct_new_request) into gama_core.storage.ct_new_request; live harness context resolved at call time."""


def _ct_new_request(harness, sid=""):
    """REWIND_V1: new per-turn checkpoint id; all change operations in the request carry request_id."""
    h = harness
    _ct_base = h._ct_base
    _ct_iso = h._ct_iso
    _ct_on = h._ct_on
    _ct_req_set = h._ct_req_set
    json = h.json
    os = h.os
    time = h.time
    if not _ct_on():
        return None
    _rid = "rw_%s_%s" % (time.strftime("%Y%m%d_%H%M%S"), os.urandom(4).hex())
    try:
        _d = os.path.join(_ct_base(), "rewind")
        os.makedirs(_d, exist_ok=True)
        with open(os.path.join(_d, _rid + ".json"), "w", encoding="utf-8") as _f:
            json.dump({"id": _rid, "ts": time.time(), "ts_iso": _ct_iso(), "sid": str(sid or ""),
                       "changes": []}, _f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    _ct_req_set(_rid)
    return _rid

