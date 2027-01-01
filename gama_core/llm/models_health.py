"""Extracted from gama_harness (_models_health) into gama_core.llm.models_health; live harness context resolved at call time."""


def _models_health(harness, limit=30, probe=False):
    """Health for top N models from /models/rich; without probe uses cache only."""
    h = harness
    _model_health_cache_get = h._model_health_cache_get
    _model_health_probe_batch = h._model_health_probe_batch
    _model_health_ttl = h._model_health_ttl
    _models_rich = h._models_rich
    time = h.time
    _t0 = time.time()
    try:
        _limit = int(limit if limit is not None else 30)
    except Exception:
        _limit = 30
    _limit = max(1, min(_limit, 200))
    try:
        _rich = _models_rich()
    except Exception:
        _rich = {"ok": False, "models": [], "err": "models/rich is unavailable"}
    _items = list((_rich.get("models") or [])[:_limit])
    _probed = 0
    if probe:
        _probed = _model_health_probe_batch(_items)
    _out = []
    for _m in _items:
        _mid = str(_m.get("id") or "")
        _e = _model_health_cache_get(_mid)
        if _e:
            _out.append({"id": _mid, "provider": _m.get("provider"),
                         "status": str(_e.get("status") or "unknown"),
                         "last_ms": _e.get("last_ms"),
                         "err": str(_e.get("err") or ""),
                         "checked_at": int(_e.get("t") or 0)})
        else:
            _out.append({"id": _mid, "provider": _m.get("provider"),
                         "status": "unknown", "last_ms": None, "err": "",
                         "checked_at": 0})
    return {"ok": True, "count": len(_out), "limit": _limit,
            "probe": bool(probe), "probed": int(_probed),
            "ttl": int(_model_health_ttl()), "catalog_ok": _rich.get("ok"),
            "models": _out, "ms": int((time.time() - _t0) * 1000)}

