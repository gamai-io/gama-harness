"""Extracted from gama_harness (_voice_lat_summary) into gama_core.media.voice_lat_summary; live harness context resolved at call time."""


def _voice_lat_summary(harness, kind):
    h = harness
    _VOICE_LAT = h._VOICE_LAT
    try:
        _q = [x for x in _VOICE_LAT.get(kind, []) if x[1]]
        if not _q:
            return {"count": 0, "p50": None, "p95": None, "avg": None}
        _v = sorted(x[0] for x in _q)
        def _p(pct):
            _i = min(len(_v) - 1, max(0, int(round((pct / 100.0) * (len(_v) - 1)))))
            return round(_v[_i], 1)
        return {"count": len(_v), "p50": _p(50), "p95": _p(95), "avg": round(sum(_v) / len(_v), 1),
                "max": round(_v[-1], 1)}
    except Exception:
        return {"count": 0}

