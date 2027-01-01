"""Extracted from gama_harness (_tool_lat_add) into gama_core.runtime.tool_lat_add; live harness context resolved at call time."""


def _tool_lat_add(harness, name, sec, ok=True, timeout=False):
    h = harness
    _TOOL_LAT = h._TOOL_LAT
    _TOOL_LAT_LOCK = h._TOOL_LAT_LOCK
    _TOOL_SLOW_EVENTS = h._TOOL_SLOW_EVENTS
    _TOOL_SLOW_S = h._TOOL_SLOW_S
    time = h.time
    try:
        _n = str(name or "?")
        with _TOOL_LAT_LOCK:
            _e = _TOOL_LAT.setdefault(_n, {"n": 0, "sum": 0.0, "max": 0.0, "slow": 0,
                                           "timeouts": 0, "err": 0, "last": 0.0})
            _e["n"] += 1
            _e["sum"] += float(sec)
            _e["max"] = max(float(_e["max"]), float(sec))
            _e["last"] = round(float(sec), 3)
            if not ok:
                _e["err"] += 1
            if timeout:
                _e["timeouts"] += 1
            if float(sec) >= _TOOL_SLOW_S:
                _e["slow"] += 1
                _TOOL_SLOW_EVENTS.append({"tool": _n, "ms": int(float(sec) * 1000), "ts": int(time.time())})
                del _TOOL_SLOW_EVENTS[:-20]
    except Exception:
        pass

