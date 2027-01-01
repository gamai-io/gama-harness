"""Extracted from gama_harness (_voice_lat_add) into gama_core.media.voice_lat_add; live harness context resolved at call time."""


def _voice_lat_add(harness, kind, ms, ok=True):
    h = harness
    _VOICE_LAT = h._VOICE_LAT
    try:
        import threading as _th
        if h._VOICE_LAT_LOCK is None:
            h._VOICE_LAT_LOCK = _th.Lock()
        with h._VOICE_LAT_LOCK:
            _q = _VOICE_LAT.setdefault(kind, [])
            _q.append((float(ms), bool(ok)))
            if len(_q) > 400:
                del _q[:len(_q) - 300]
    except Exception:
        pass
