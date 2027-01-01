"""Extracted from gama_harness (_provider_public) into gama_core.llm.provider_public; live harness context resolved at call time."""


def _provider_public(harness, p, active=False):
    h = harness
    _llm_key_ok = h._llm_key_ok
    _resolve_provider_key = h._resolve_provider_key
    k = _resolve_provider_key(p.get("key"))
    _api_pub = str(p.get("api") or "").strip().lower()
    if _api_pub not in ("anthropic", "gemini", "openai"):
        _api_pub = str(p.get("kind") or "").strip().lower()
        if _api_pub not in ("anthropic", "gemini", "openai"):
            _api_pub = ""
    return {
        "name": str(p.get("name") or "provider"),
        "base": str(p.get("base") or ""),
        "model": str(p.get("model") or ""),
        "tier": str(p.get("tier") or "main"),
        "enabled": p.get("enabled", True) is not False,
        "key_set": bool(_llm_key_ok(k)),
        "active": bool(active),
        "api": _api_pub,
    }

