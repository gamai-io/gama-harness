"""Extracted from gama_harness (_subagent_active_set) into gama_core.runtime.subagent_active_set; live harness context resolved at call time."""


def _subagent_active_set(harness, sub_sid, rec):
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    try:
        with _ACTIVE_SUBS_LOCK:
            if len(_ACTIVE_SUBS) > 500:
                for _k in list(_ACTIVE_SUBS)[:250]:
                    if _ACTIVE_SUBS[_k].get("status") != "running":
                        _ACTIVE_SUBS.pop(_k, None)
            _ACTIVE_SUBS[str(sub_sid or "")] = dict(rec)
    except Exception:
        pass

