"""Extracted from gama_harness (_model_health_cache_set) into gama_core.llm.model_health_cache_set; live harness context resolved at call time."""


def _model_health_cache_set(harness, mid, status, last_ms=None, err=""):
    h = harness
    _MODEL_HEALTH_CACHE = h._MODEL_HEALTH_CACHE
    _MODEL_HEALTH_LOCK = h._MODEL_HEALTH_LOCK
    time = h.time
    try:
        with _MODEL_HEALTH_LOCK:
            _MODEL_HEALTH_CACHE[str(mid)] = {
                "status": str(status or "unknown"),
                "last_ms": (int(last_ms) if last_ms is not None else None),
                "err": str(err or "")[:160],
                "t": time.time()}
            if len(_MODEL_HEALTH_CACHE) > 2000:
                for _k in sorted(_MODEL_HEALTH_CACHE,
                                 key=lambda k: float(_MODEL_HEALTH_CACHE[k].get("t") or 0))[:500]:
                    _MODEL_HEALTH_CACHE.pop(_k, None)
    except Exception:
        pass

