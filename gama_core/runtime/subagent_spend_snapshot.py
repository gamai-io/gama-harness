"""Extracted from gama_harness (_subagent_spend_snapshot) into gama_core.runtime.subagent_spend_snapshot; live harness context resolved at call time."""


def _subagent_spend_snapshot(harness):
    h = harness
    _SUBAGENT_SPEND = h._SUBAGENT_SPEND
    _SUBAGENT_SPEND_LOCK = h._SUBAGENT_SPEND_LOCK
    with _SUBAGENT_SPEND_LOCK:
        _d = dict(_SUBAGENT_SPEND)
    _pt = int(_d.get("prompt_tokens") or 0)
    _d["tokens"] = _pt + int(_d.get("completion_tokens") or 0)
    _d["cache_hit_rate"] = round(int(_d.get("cache_hit_tokens") or 0) / float(_pt), 4) if _pt > 0 else 0.0
    return _d

