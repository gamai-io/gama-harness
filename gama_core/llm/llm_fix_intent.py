"""Extracted from gama_harness (_llm_fix_intent) into gama_core.llm.llm_fix_intent; live harness context resolved at call time."""


def _llm_fix_intent(harness, t):
    """Let a fast LLM figure out the intent from the gibberish and return a clean short command (cached)."""
    h = harness
    _LLM_FIX_CACHE = h._LLM_FIX_CACHE
    _re = h._re
    llm_chat = h.llm_chat
    k = _re.sub(r"\s+", " ", str(t).strip().lower())[:80]
    if k in _LLM_FIX_CACHE:
        return _LLM_FIX_CACHE[k]
    try:
        r = llm_chat([{"role": "system", "content": "Correct typos and return ONLY the corrected short command in the SAME language as the input (do not translate; no explanation, no quotes). Example 'skinrsot nodeba' -> 'screenshot nodeba'; English stays English."},
                      {"role": "user", "content": str(t)}], model=None, timeout=12)
        s = ((r.get("message") or {}).get("content") or "").strip().strip('"').strip()
        if s and len(s) <= 100 and s.lower() != k:
            _LLM_FIX_CACHE[k] = s
            try:
                if len(_LLM_FIX_CACHE) > 500:
                    _LLM_FIX_CACHE.clear()
            except Exception:
                pass
            return s
    except Exception:
        pass
    _LLM_FIX_CACHE[k] = t
    return t

