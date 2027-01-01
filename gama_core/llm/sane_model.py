"""Extracted from gama_harness (_sane_model) into gama_core.llm.sane_model; live harness context resolved at call time."""


def _sane_model(harness, mid):
    """MODEL_ID_SANE_V1 (SPLIT faza 2): logika u gama_model_ids.sane_model."""
    h = harness
    PROVIDERS = h.PROVIDERS
    try:
        from gama_model_ids import sane_model as _sm
        return _sm(mid, has_providers=bool(PROVIDERS))
    except Exception:
        _m = str(mid or "")
        return _m.split("/", 1)[1] if ((not PROVIDERS) and "/" in _m) else _m

