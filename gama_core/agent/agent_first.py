"""Extracted from gama_harness (_agent_first) into gama_core.agent.agent_first; live harness context resolved at call time."""


def _agent_first(harness):
    """AGENT_FIRST_V1 (2026-11-16): like opencode — model + tools for EVERYTHING, no regex shortcuts."""
    h = harness
    os = h.os
    try:
        return str(os.environ.get("GAMA_AGENT_FIRST", "1")).strip().lower() in ("1", "true", "on", "yes")
    except Exception:
        return True

