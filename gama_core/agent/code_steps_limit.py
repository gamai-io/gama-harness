"""Extracted from gama_harness (_code_steps_limit) into gama_core.agent.code_steps_limit; live harness context resolved at call time."""


def _code_steps_limit(harness, max_steps, cap_now=40):
    """CODE_STEPS_LIMIT_V1: respect explicit small max_steps; lift default to cap only."""
    h = harness
    try:
        n = int(max_steps or 0)
    except Exception:
        n = 0
    if n and n < 16:
        return n
    try:
        cap = int(cap_now or 40)
    except Exception:
        cap = 40
    return min(max(n or 40, 40), cap)

