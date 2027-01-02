"""Extracted from gama_harness (gama_prompt_cache_apply); live harness context resolved at call time."""


def prompt_cache_apply(harness, body, base, model, messages=None, tools=None):
    """PROMPT_CACHE_V1: add stable prompt_cache_key / optional Anthropic cache_control on allowlisted hosts."""
    h = harness
    _provider_name_or_base_is_local = h._provider_name_or_base_is_local
    os = h.os
    try:
        if not isinstance(body, dict):
            return body
        try:
            _pck0 = body.get("prompt_cache_key")
            if _pck0:
                _lc0 = getattr(h, "_LLM_CTX", None)
                if _lc0 is not None:
                    _lc0.tl_cache_key = str(_pck0)
        except Exception:
            pass
        if str(os.environ.get("GAMA_PROMPT_CACHE", "1")).strip().lower() in ("0", "false", "off", "no"):
            return body
        _u = str(base or "").strip()
        if _u and "://" not in _u:
            _u = "https://" + _u
        try:
            from urllib.parse import urlparse as _up
            _host = (_up(_u).hostname or "").lower()
        except Exception:
            _host = ""
        if not _host or _host in ("127.0.0.1", "localhost", "::1"):
            return body
        _is_local = False
        try:
            _is_local = bool(_provider_name_or_base_is_local(_u, _host, model))
        except Exception:
            _is_local = False
        if _is_local:
            return body
        _allow = {"api.openai.com", "opencode.ai"}
        try:
            for _h in str(os.environ.get("GAMA_PROMPT_CACHE_HOSTS", "") or "").split(","):
                if _h.strip():
                    _allow.add(_h.strip().lower())
        except Exception:
            pass
        _force = str(os.environ.get("GAMA_PROMPT_CACHE_KEY", "") or "").strip().lower() in ("1", "true", "on", "yes")
        _key = ""
        try:
            import gama_compaction as _CMPC
            _key = _CMPC.prompt_cache_key(model=model, messages=(messages if messages is not None else body.get("messages")), tools=(tools if tools is not None else body.get("tools")))
        except Exception:
            _key = ""
        if _key and (_force or _host in _allow):
            body.setdefault("prompt_cache_key", _key)
        # CACHE_TELEMETRY_KEY_V1: expose the prompt_cache_key to token_ledger via thread-local.
        try:
            _pck = body.get("prompt_cache_key")
            if _pck:
                _lc = getattr(h, "_LLM_CTX", None)
                if _lc is not None:
                    _lc.tl_cache_key = str(_pck)
        except Exception:
            pass
        # Anthropic-style cache_control is opt-in only (changes content shape to blocks).
        if str(os.environ.get("GAMA_ANTHROPIC_CACHE_CONTROL", "0")).strip().lower() in ("1", "true", "on", "yes"):
            _ml = str(model or "").lower()
            if ("anthropic" in _host or ("openrouter" in _host and "claude" in _ml) or ("claude" in _ml and _force)):
                try:
                    _msgs = body.get("messages")
                    if isinstance(_msgs, list):
                        _cp = [dict(x) if isinstance(x, dict) else x for x in _msgs]
                        for _mi in range(len(_cp) - 1, -1, -1):
                            _mm = _cp[_mi]
                            if isinstance(_mm, dict) and _mm.get("role") == "system" and isinstance(_mm.get("content"), str) and _mm.get("content"):
                                _mm["content"] = [{"type": "text", "text": _mm["content"],
                                                   "cache_control": {"type": "ephemeral"}}]
                                body["messages"] = _cp
                                break
                except Exception:
                    pass
        return body
    except Exception:
        return body


