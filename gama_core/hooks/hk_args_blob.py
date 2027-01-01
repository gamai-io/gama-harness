"""Extracted from gama_harness (_hk_args_blob) into gama_core.hooks.hk_args_blob; live harness context resolved at call time."""


def _hk_args_blob(harness, args, limit=2000):
    """Maskiran JSON args za hook payload (tajne uklonjene, kratko)."""
    h = harness
    _redact_secrets = h._redact_secrets
    json = h.json
    try:
        return _redact_secrets(json.dumps(args if isinstance(args, (dict, list)) else {},
                                          ensure_ascii=False, default=str)[:limit])
    except Exception:
        return ""

