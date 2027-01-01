"""Extracted from gama_harness (_llm_configured) into gama_core.llm.llm_configured; live harness context resolved at call time."""


def _llm_configured(harness, providers=None):
    """True if there is at least one usable LLM key (env + providers.json)."""
    h = harness
    CONFIG = h.CONFIG
    PROVIDERS = h.PROVIDERS
    _LLM_KEY_ENVS = h._LLM_KEY_ENVS
    _llm_key_ok = h._llm_key_ok
    _prov_off = h._prov_off
    _resolve_provider_key = h._resolve_provider_key
    os = h.os
    for _e in _LLM_KEY_ENVS:
        try:
            if _llm_key_ok(os.environ.get(_e)):
                return True
        except Exception:
            pass
    _provs = providers if providers is not None else (PROVIDERS or [])
    try:
        for _p in _provs:
            if not isinstance(_p, dict) or _prov_off(_p):
                continue
            if _llm_key_ok(_resolve_provider_key(_p.get("key"))):
                return True
    except Exception:
        pass
    try:
        for _p in (CONFIG.get("llm") or []):
            if isinstance(_p, dict) and _llm_key_ok(_resolve_provider_key(_p.get("key"))):
                return True
    except Exception:
        pass
    return False

