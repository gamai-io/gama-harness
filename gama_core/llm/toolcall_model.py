"""Extracted from gama_harness (_toolcall_model) into gama_core.llm.toolcall_model; live harness context resolved at call time."""


def _toolcall_model(harness, req_model, model=None):
    """TOOLCALL_MODEL_GUARD_V1 (2026-12-05, Brev proof): tool-calling call goes through
    `_models_map_target` which requires "provider/model". If model isn't like that (or can't be
    resolved), it falls back to gateway -> "LLM error: None". Return a model that DEFINITELY works."""
    h = harness
    CONFIG = h.CONFIG
    _external_profile = h._external_profile
    _model_canonical = h._model_canonical
    _sane_model = h._sane_model
    resolve_model = h.resolve_model
    if _external_profile():
        for _m in (str(req_model or ""), str(model or "")):
            if _m:
                try:
                    return str(_sane_model(_m) or _m)
                except Exception:
                    return _m
        try:
            return str(CONFIG.get("model") or _model_canonical() or "")
        except Exception:
            return ""
    for _m in (str(req_model or ""), str(model or "")):
        if not _m:
            continue
        _sane = _sane_model(_m)
        for _cand in (_m, _sane, "deepseek/" + _sane):
            if "/" in _cand and resolve_model(_cand):
                return _cand
    try:
        return str(_model_canonical() or "deepseek/deepseek-flash")
    except Exception:
        return "deepseek/deepseek-flash"

