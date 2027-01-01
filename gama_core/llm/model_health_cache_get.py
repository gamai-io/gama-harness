"""Extracted from gama_harness (_model_health_cache_get) into gama_core.llm.model_health_cache_get; live harness context resolved at call time."""


def _model_health_cache_get(harness, mid):
    h = harness
    _MODEL_HEALTH_CACHE = h._MODEL_HEALTH_CACHE
    _MODEL_HEALTH_LOCK = h._MODEL_HEALTH_LOCK
    _model_health_ttl = h._model_health_ttl
    time = h.time
    try:
        with _MODEL_HEALTH_LOCK:
            _e = _MODEL_HEALTH_CACHE.get(str(mid))
            _e = dict(_e) if isinstance(_e, dict) else None
        if not _e:
            return None
        _ttl = _model_health_ttl()
        if _ttl > 0 and (time.time() - float(_e.get("t") or 0)) >= _ttl:
            return None
        return _e
    except Exception:
        return None

