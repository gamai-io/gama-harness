"""Extracted from gama_harness (_prov_key_hash) into gama_core.llm.prov_key_hash; live harness context resolved at call time."""


def _prov_key_hash(harness, p):
    h = harness
    _resolve_provider_key = h._resolve_provider_key
    try:
        _raw = _resolve_provider_key((p or {}).get("key")) or ""
        import hashlib as _hlp
        return _hlp.sha256(str(_raw).encode("utf-8", "replace")).hexdigest()[:8]
    except Exception:
        return ""

