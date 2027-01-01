"""Extracted from gama_harness (_model_health_provider) into gama_core.llm.model_health_provider; live harness context resolved at call time."""


def _model_health_provider(harness, name, mid):
    """provider -> {base,key,tier} for /models probe; None if no base."""
    h = harness
    PROVIDERS = h.PROVIDERS
    _models_map = h._models_map
    _resolve_provider_key = h._resolve_provider_key
    _nm = str(name or "")
    try:
        for _p in PROVIDERS:
            if str(_p.get("name") or "") == _nm:
                return {"base": str(_p.get("base") or "").rstrip("/"),
                        "key": _resolve_provider_key(_p.get("key")),
                        "tier": str(_p.get("tier") or "")}
    except Exception:
        pass
    try:
        _mm = _models_map().get(_nm)
        if _mm and _mm.get("base"):
            return {"base": str(_mm.get("base") or "").rstrip("/"),
                    "key": _resolve_provider_key(_mm.get("key")), "tier": ""}
    except Exception:
        pass
    return None

