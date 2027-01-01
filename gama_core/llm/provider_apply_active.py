"""Extracted from gama_harness (_provider_apply_active) into gama_core.llm.provider_apply_active; live harness context resolved at call time."""


def _provider_apply_active(harness, provs):
    h = harness
    CONFIG = h.CONFIG
    _MODELS_RICH_CACHE = h._MODELS_RICH_CACHE
    _resolve_provider_key = h._resolve_provider_key
    h.PROVIDERS = list(provs)
    if provs:
        _a = provs[0]
        CONFIG['model'] = str(_a.get('model') or CONFIG.get('model') or '')
        CONFIG['llm_base'] = str(_a.get('base') or CONFIG.get('llm_base') or '')
        CONFIG['llm_key'] = _resolve_provider_key(_a.get('key'))
        try:
            CONFIG.pop('model_canonical', None)
        except Exception:
            pass
    try:
        if '_MODELS_RICH_CACHE' in vars(harness):
            _MODELS_RICH_CACHE.clear()
    except Exception:
        pass
