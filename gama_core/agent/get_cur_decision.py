"""Extracted from gama_harness (_get_cur_decision) into gama_core.agent.get_cur_decision; live harness context resolved at call time."""


def _get_cur_decision(harness):
    """Return DecisionEnvelope: ContextVar -> SID map -> last (fresh <=120s)."""
    h = harness
    _CUR_DECISION_BY_SID = h._CUR_DECISION_BY_SID
    _CUR_DECISION_LAST = h._CUR_DECISION_LAST
    _CUR_DECISION_V = h._CUR_DECISION_V
    _CUR_SID_V = h._CUR_SID_V
    time = h.time
    try:
        _d = _CUR_DECISION_V.get()
        if isinstance(_d, dict):
            return _d
        _s = str(_CUR_SID_V.get() or "")
        if _s and _s in _CUR_DECISION_BY_SID:
            _dd, _ts = _CUR_DECISION_BY_SID[_s]
            if (time.time() - _ts) < 120:
                return _dd
        _ld, _lts = _CUR_DECISION_LAST[0], _CUR_DECISION_LAST[1]
        _lsid = _CUR_DECISION_LAST[2] if len(_CUR_DECISION_LAST) > 2 else ""
        if isinstance(_ld, dict) and (time.time() - _lts) < 120 and (not _s or _lsid == _s):
            return _ld
        return {}
    except Exception:
        return {}

