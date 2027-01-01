"""Extracted from gama_harness (_rules_block) into gama_core.agent.rules_block; live harness context resolved at call time."""


def _rules_block(harness):
    """RULES_V1 blok za system prompt (code/general profil)."""
    h = harness
    _rules_load = h._rules_load
    try:
        t = (_rules_load() or {}).get("text") or ""
    except Exception:
        return ""
    if not t.strip():
        return ""
    return ("RULES_V1 (user→project→team; OBAVEZNO — pravila iz fajlova, ne mijenjaj im smisao):\n" + t)

