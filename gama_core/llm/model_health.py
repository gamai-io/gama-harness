"""Extracted from gama_harness (_model_health) into gama_core.llm.model_health; live harness context resolved at call time."""


def _model_health(harness):
    h = harness
    MODEL_ALIASES = h.MODEL_ALIASES
    _model_canonical = h._model_canonical
    _model_state = h._model_state
    _canon = _model_canonical()
    _st = _model_state()
    _actual = str(_st.get("actual") or "") or _canon
    return {"model": _canon,
            "model_actual": _actual,
            "model_alias": bool(_actual and _actual != _canon),
            "model_alias_map": dict(MODEL_ALIASES),
            "model_calls": int(_st.get("calls") or 0),
            "model_ts": (int(_st.get("ts") or 0) or None)}

