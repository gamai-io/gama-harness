"""Extracted from gama_harness (_rate_allow) into gama_core.security.rate_allow; live harness context resolved at call time."""


def _rate_allow(harness, tok):
    h = harness
    _RATE_HITS = h._RATE_HITS
    _RATE_LOCK = h._RATE_LOCK
    _RATE_PER_MIN = h._RATE_PER_MIN
    hashlib = h.hashlib
    time = h.time
    try:
        _now = time.time()
        _k = hashlib.sha256(str(tok or "anon").encode("utf-8", "replace")).hexdigest()[:24]  # RATE_KEY_HASH_V1
        with _RATE_LOCK:
            _q = _RATE_HITS.get(_k) or []
            _q = [t for t in _q if _now - t < 60.0]
            if len(_q) >= _RATE_PER_MIN:
                _RATE_HITS[_k] = _q
                return False
            _q.append(_now)
            _RATE_HITS[_k] = _q
            if len(_RATE_HITS) > 4000:  # RATE_HITS_CAP_V1: sprijeci rast mape proizvoljnim tokenima
                _old = sorted(_RATE_HITS.items(), key=lambda kv: kv[1][-1] if kv[1] else 0)[:1000]
                for _ok, _ in _old:
                    _RATE_HITS.pop(_ok, None)
        return True
    except Exception:
        return True

