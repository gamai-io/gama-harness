"""Extracted from gama_harness (_subagent_spend_add) into gama_core.sessions.subagent_spend_add; live harness context resolved at call time."""


def _subagent_spend_add(harness, usage):
    h = harness
    _SUBAGENT_SPEND = h._SUBAGENT_SPEND
    _SUBAGENT_SPEND_LOCK = h._SUBAGENT_SPEND_LOCK
    try:
        _u = usage if isinstance(usage, dict) else {}
        with _SUBAGENT_SPEND_LOCK:
            _SUBAGENT_SPEND["calls"] += 1
            _SUBAGENT_SPEND["prompt_tokens"] += int(_u.get("prompt_tokens") or 0)
            _SUBAGENT_SPEND["completion_tokens"] += int(_u.get("completion_tokens") or 0)
            _SUBAGENT_SPEND["cache_hit_tokens"] += int(_u.get("cache_hit_tokens") or 0)
            _c = float(_u.get("cost_usd") or 0.0)
            _SUBAGENT_SPEND["cost_usd"] = round(float(_SUBAGENT_SPEND["cost_usd"]) + _c, 8)
            if _c > float(_SUBAGENT_SPEND.get("top_cost_usd") or 0.0):
                _SUBAGENT_SPEND["top_cost_usd"] = round(_c, 8)
    except Exception:
        pass

