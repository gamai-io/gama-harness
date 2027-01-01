"""Extracted from gama_harness (_model_examples) into gama_core.llm.model_examples; live harness context resolved at call time."""


def _model_examples(harness, n=3):
    """MODEL_OVERRIDE_V1: tri primjera ispravnih model id-eva za 400 odgovor."""
    h = harness
    PROVIDERS = h.PROVIDERS
    _MODEL_EXAMPLES_FALLBACK = h._MODEL_EXAMPLES_FALLBACK
    _out = []
    try:
        for _p in (PROVIDERS or []):
            _m = str((_p or {}).get("model") or "").strip() if isinstance(_p, dict) else ""
            if _m and _m not in _out:
                _out.append(_m)
            if len(_out) >= n:
                break
    except Exception:
        _out = []
    for _m in _MODEL_EXAMPLES_FALLBACK:
        if len(_out) >= n:
            break
        if _m not in _out:
            _out.append(_m)
    return _out[:n]

