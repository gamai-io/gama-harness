"""Extracted from gama_harness (_chat_budget_left) into gama_core.llm.chat_budget_left; live harness context resolved at call time."""


def _chat_budget_left(harness, t0, cap_s):
    """CORE_CORRECTNESS_V5: remaining whole-request budget in seconds."""
    h = harness
    time = h.time
    try:
        return float(cap_s) - (time.time() - float(t0))
    except Exception:
        return 0.0

