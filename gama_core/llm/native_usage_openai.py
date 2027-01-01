"""Extracted from gama_harness (_native_usage_openai) into gama_core.llm.native_usage_openai; live harness context resolved at call time."""


def _native_usage_openai(harness, u):
    """Normalize Anthropic/Gemini usage dicts into OpenAI prompt/completion fields."""
    h = harness
    if not isinstance(u, dict):
        return {}
    try:
        if "prompt_tokens" in u or "completion_tokens" in u:
            out = dict(u)
            out["prompt_tokens"] = int(u.get("prompt_tokens") or 0)
            out["completion_tokens"] = int(u.get("completion_tokens") or 0)
            return out
        pt = u.get("input_tokens")
        ct = u.get("output_tokens")
        if pt is None and "promptTokenCount" in u:
            pt = u.get("promptTokenCount")
        if ct is None and "candidatesTokenCount" in u:
            ct = u.get("candidatesTokenCount")
        out = {"prompt_tokens": int(pt or 0), "completion_tokens": int(ct or 0)}
        for _k in ("cache_read_input_tokens", "cache_creation_input_tokens"):
            if u.get(_k):
                out[_k] = int(u.get(_k) or 0)
        return out
    except Exception:
        return {}

