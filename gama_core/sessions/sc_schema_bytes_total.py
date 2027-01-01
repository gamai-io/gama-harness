"""Extracted from gama_harness (_sc_schema_bytes_total) into gama_core.sessions.sc_schema_bytes_total; live harness context resolved at call time."""


def _sc_schema_bytes_total(harness):
    h = harness
    _SC_SCHEMA_BYTES = h._SC_SCHEMA_BYTES
    all_tools = h.all_tools
    json = h.json
    time = h.time
    _now = time.time()
    if (_now - float(_SC_SCHEMA_BYTES.get("ts") or 0.0)) < 60 and _SC_SCHEMA_BYTES.get("val"):
        return int(_SC_SCHEMA_BYTES["val"])
    _tot = 0
    try:
        for _t in all_tools():
            _tot += len(json.dumps(_t, ensure_ascii=False))
    except Exception:
        return int(_SC_SCHEMA_BYTES.get("val") or 0)
    _SC_SCHEMA_BYTES["ts"] = _now
    _SC_SCHEMA_BYTES["val"] = _tot
    return _tot

