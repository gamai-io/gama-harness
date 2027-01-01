"""Extracted from gama_harness (_progressive_level) into gama_core.agent.progressive_level; live harness context resolved at call time."""


def _progressive_level(harness, env):
    """Return 0/1/2 according to tier+confidence; None when there is no envelope (fail-open)."""
    h = harness
    try:
        if not isinstance(env, dict) or not env:
            return None
        _tier = str(env.get("tier") or "").strip().upper()
        if not _tier:
            return None
        _c = env.get("confidence")
        if _c is None:
            return None
        _c = float(_c)
        if _tier == "READ" and _c >= 0.85:
            return 0
        if _tier in ("DRAFT", "SEND", "IRREVERSIBLE"):
            return 2
        if _c < 0.60:
            return 2
        return 1
    except Exception:
        return None

