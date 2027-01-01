"""Extracted from gama_harness (_model_health_probe_batch) into gama_core.llm.model_health_probe_batch; live harness context resolved at call time."""


def _model_health_probe_batch(harness, items):
    h = harness
    _model_health_probe_one = h._model_health_probe_one
    _items = [it for it in (items or []) if isinstance(it, dict)]
    if not _items:
        return 0
    try:
        from concurrent.futures import ThreadPoolExecutor as _TPE
        with _TPE(max_workers=min(10, len(_items))) as _ex:
            _done = [x for x in _ex.map(_model_health_probe_one, _items) if x]
        return len(_done)
    except Exception:
        _n = 0
        for _it in _items[:10]:
            if _model_health_probe_one(_it):
                _n += 1
        return _n

