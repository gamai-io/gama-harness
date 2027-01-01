"""Extracted from gama_harness (_llm_phase) into gama_core.llm.llm_phase; live harness context resolved at call time."""


def _llm_phase(harness, messages):
    """TOKEN_PHASE_V1: ingress (first call) / loop (after tool result) / chat."""
    h = harness
    try:
        msgs = list(messages or [])
        roles = [str((m or {}).get("role") or "") for m in msgs if isinstance(m, dict)]
        if "tool" in roles or "function" in roles:
            return "loop"
        if len(roles) <= 2:
            return "ingress"
        return "chat"
    except Exception:
        return "?"

