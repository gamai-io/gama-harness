"""Extracted from gama_harness (_turn_route) into gama_core.agent.turn_route; live harness context resolved at call time."""


def _turn_route(harness, text):
    h = harness
    try:
        import gama_turn as _GT
        return _GT.classify(str(text or ""))
    except Exception:
        return {"arity": "compound", "intents": [], "owner": None, "allow_fastpath": False, "reason": "router_unavailable"}

