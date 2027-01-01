"""Extracted from gama_harness (_intent_llm_call) into gama_core.agent.intent_llm_call; live harness context resolved at call time."""


def _intent_llm_call(harness, prompt):
    """LLM_JSON_INTENT_V1: short LLM call for intent classification (only when flag is ON)."""
    h = harness
    llm_chat = h.llm_chat
    os = h.os
    try:
        _r = llm_chat([{"role": "user", "content": str(prompt or "")}], tools=None,
                      timeout=float(os.environ.get("GAMA_INTENT_LLM_S", "20") or 20))
        _m = (_r or {}).get("message") or {}
        return _m.get("content") or ""
    except Exception:
        return ""

