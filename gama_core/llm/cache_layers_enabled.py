"""Extracted from gama_harness (_cache_layers_enabled) into gama_core.llm.cache_layers_enabled; live harness context resolved at call time."""


def _cache_layers_enabled(harness, nocache=False, opts_active=False, plan_req=False, text=None):
    h = harness
    _external_profile = h._external_profile
    if _external_profile():
        return False  # PUBLIC_LLM_ONLY_V1: no repeat/cache layer in public chat
    if nocache:
        return False
    if opts_active or plan_req:
        return False
    return True

