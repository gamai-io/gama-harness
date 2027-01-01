"""Extracted from gama_harness (_model_health_state) into gama_core.llm.model_health_state; live harness context resolved at call time."""


def _model_health_state(harness, mid):
    """true=ok, false=error, null=unknown (za /models/rich 'healthy')."""
    h = harness
    _model_health_cache_get = h._model_health_cache_get
    _e = _model_health_cache_get(mid)
    if not _e:
        return None
    _st = str(_e.get("status") or "unknown")
    return True if _st == "ok" else (False if _st == "error" else None)

