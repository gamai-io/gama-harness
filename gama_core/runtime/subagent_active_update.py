"""Extracted from gama_harness (_subagent_active_update) into gama_core.runtime.subagent_active_update; live harness context resolved at call time."""


def _subagent_active_update(harness, sub_sid, **kw):
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    try:
        with _ACTIVE_SUBS_LOCK:
            if sub_sid in _ACTIVE_SUBS:
                _ACTIVE_SUBS[sub_sid].update(kw)
    except Exception:
        pass
