"""Extracted from gama_harness (_model_actual_set) into gama_core.runtime.model_actual_set; live harness context resolved at call time."""


def _model_actual_set(harness, model):
    h = harness
    _MODEL_STATE = h._MODEL_STATE
    _MODEL_STATE_LOCK = h._MODEL_STATE_LOCK
    time = h.time
    _m = str(model or "").strip()
    if not _m:
        return
    try:
        with _MODEL_STATE_LOCK:
            _MODEL_STATE["actual"] = _m
            _MODEL_STATE["ts"] = time.time()
            _MODEL_STATE["calls"] = int(_MODEL_STATE.get("calls") or 0) + 1
    except Exception:
        pass

