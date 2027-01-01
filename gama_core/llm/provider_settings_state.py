"""Extracted from gama_harness (_provider_settings_state) into gama_core.llm.provider_settings_state; live harness context resolved at call time."""


def _provider_settings_state(harness):
    h = harness
    CONFIG = h.CONFIG
    PROVIDERS = h.PROVIDERS
    _PROVIDER_PRESETS = h._PROVIDER_PRESETS
    _llm_configured = h._llm_configured
    _llm_key_ok = h._llm_key_ok
    _provider_public = h._provider_public
    os = h.os
    provs = [p for p in (PROVIDERS or []) if isinstance(p, dict)]
    env_key = ""
    for _e in ("HARNESS_LLM_KEY", "GAMA_LLM_KEY", "DEEPSEEK_API_KEY", "OPENAI_API_KEY",
               "OPENROUTER_API_KEY", "DEEPINFRA_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY",
               "ANTHROPIC_API_KEY", "XAI_API_KEY", "GROQ_API_KEY", "MISTRAL_API_KEY",
               "TOGETHER_API_KEY", "CEREBRAS_API_KEY", "FIREWORKS_API_KEY", "PERPLEXITY_API_KEY",
               "MOONSHOT_API_KEY", "DASHSCOPE_API_KEY", "ZAI_API_KEY", "ZHIPU_API_KEY"):
        if _llm_key_ok(os.environ.get(_e)):
            env_key = _e
            break
    return {
        "ok": True,
        "configured": bool(_llm_configured()),
        "providers": [_provider_public(p, i == 0) for i, p in enumerate(provs)],
        "active": _provider_public(provs[0], True) if provs else None,
        "env": {"key_set": bool(env_key), "key_env": env_key,
                "base": str(CONFIG.get("llm_base") or ""),
                "model": str(CONFIG.get("model") or "")},
        "presets": _PROVIDER_PRESETS,
    }

