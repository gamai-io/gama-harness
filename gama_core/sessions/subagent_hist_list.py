"""Extracted from gama_harness (_subagent_hist_list) into gama_core.sessions.subagent_hist_list; live harness context resolved at call time."""


def _subagent_hist_list(harness, parent_sid=None, limit=60):
    h = harness
    _SUBAGENT_HIST_LOCK = h._SUBAGENT_HIST_LOCK
    _subagent_hist_load = h._subagent_hist_load
    try:
        with _SUBAGENT_HIST_LOCK:
            _h = _subagent_hist_load()
            _vals = [dict(v) for v in _h.values() if isinstance(v, dict)]
        if parent_sid:
            _vals = [x for x in _vals if str(x.get("parent_sid") or "") == str(parent_sid)]
        _vals.sort(key=lambda x: float(x.get("ts") or 0), reverse=True)
        return _vals[:max(1, int(limit or 60))]
    except Exception:
        return []

