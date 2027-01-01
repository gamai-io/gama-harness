"""Extracted from gama_harness (_subagent_hist_load) into gama_core.sessions.subagent_hist_load; live harness context resolved at call time."""


def _subagent_hist_load(harness):
    h = harness
    _SUBAGENT_HIST = h._SUBAGENT_HIST
    _SUBAGENT_HIST_FILE = h._SUBAGENT_HIST_FILE
    _SUBAGENT_HIST_LOADED = h._SUBAGENT_HIST_LOADED
    _SUBAGENT_HIST_LOCK = h._SUBAGENT_HIST_LOCK
    json = h.json
    os = h.os
    if _SUBAGENT_HIST_LOADED[0]:
        return _SUBAGENT_HIST
    with _SUBAGENT_HIST_LOCK:
        if _SUBAGENT_HIST_LOADED[0]:
            return _SUBAGENT_HIST
        try:
            if os.path.isfile(_SUBAGENT_HIST_FILE):
                with open(_SUBAGENT_HIST_FILE, "r", encoding="utf-8", errors="replace") as _f:
                    _d = json.load(_f)
                if isinstance(_d, dict):
                    _SUBAGENT_HIST.update(_d)
        except Exception:
            pass
        _SUBAGENT_HIST_LOADED[0] = True
        return _SUBAGENT_HIST

