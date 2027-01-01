"""Extracted from gama_harness (_repeat_lookup_gated) into gama_core.validation.repeat_lookup_gated; live harness context resolved at call time."""


def _repeat_lookup_gated(harness, text, sid, nocache=False, opts_active=False, plan_req=False, policy=None):
    h = harness
    _cache_layers_enabled = h._cache_layers_enabled
    _repeat_bypass = h._repeat_bypass
    _repeat_lookup = h._repeat_lookup
    try:
        if not _cache_layers_enabled(nocache, opts_active, plan_req, text):
            return None
        if _repeat_bypass(text):
            return None
        return _repeat_lookup(text, sid, policy=policy)
    except Exception:
        return None

