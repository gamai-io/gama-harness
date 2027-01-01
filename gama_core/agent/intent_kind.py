"""Extracted from gama_harness (_intent_kind) into gama_core.agent.intent_kind; live harness context resolved at call time."""


def _intent_kind(harness, sid=None):
    h = harness
    _intent_get = h._intent_get
    try:
        _p = _intent_get(sid)
        return str((_p or {}).get("kind") or "")
    except Exception:
        return ""

