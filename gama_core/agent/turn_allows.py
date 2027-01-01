"""Extracted from gama_harness (_turn_allows) into gama_core.agent.turn_allows; live harness context resolved at call time."""


def _turn_allows(harness, kind, text):
    h = harness
    try:
        import gama_turn as _GT
        return bool(_GT.allows(kind, str(text or "")))
    except Exception:
        return False

