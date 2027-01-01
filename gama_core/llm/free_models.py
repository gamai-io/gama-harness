"""Extracted from gama_harness (_free_models) into gama_core.llm.free_models; live harness context resolved at call time."""


def _free_models(harness):
    """FREE_MODELS_V1 (2026-11-11): allowed free OpenRouter models.
    Source: openrouter_free.json (models[].id) + providers.json (models with ':free')."""
    h = harness
    PROVIDERS = h.PROVIDERS
    WORKDIR = h.WORKDIR
    _FREE_MODELS = h._FREE_MODELS
    _FREE_MODELS_LOCK = h._FREE_MODELS_LOCK
    json = h.json
    log = h.log
    os = h.os
    if _FREE_MODELS[0] is not None:
        return _FREE_MODELS[0]
    with _FREE_MODELS_LOCK:
        if _FREE_MODELS[0] is not None:
            return _FREE_MODELS[0]
        ids = set()
        try:
            fp = os.path.join(WORKDIR, "openrouter_free.json")
            if os.path.exists(fp):
                with open(fp, encoding="utf-8") as f:
                    j = json.load(f) or {}
                for m in (j.get("models") or []):
                    mid = str((m or {}).get("id") or "").strip()
                    if mid:
                        ids.add(mid.lower())
        except Exception as e:
            log("FREE_MODELS_V1: openrouter_free.json greska: %s" % str(e)[:120], "warn")
        for p in PROVIDERS:
            mid = str(p.get("model") or "").strip()
            if mid and (mid.lower().endswith(":free") or mid.lower().endswith("/free")):
                ids.add(mid.lower())
        _FREE_MODELS[0] = ids
        return ids

