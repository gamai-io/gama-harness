"""Extracted from gama_harness (_set_cur_decision) into gama_core.agent.set_cur_decision; live harness context resolved at call time."""


def _set_cur_decision(harness, env, sid=None):
    """Postavi aktivni DecisionEnvelope u ContextVar + SID/last fallback (thread-safe)."""
    h = harness
    _CUR_DECISION_BY_SID = h._CUR_DECISION_BY_SID
    _CUR_DECISION_LAST = h._CUR_DECISION_LAST
    _CUR_DECISION_V = h._CUR_DECISION_V
    _CUR_SID_V = h._CUR_SID_V
    time = h.time
    try:
        _CUR_DECISION_V.set(env)
        if not isinstance(env, dict):
            return
        _s = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        _CUR_DECISION_LAST[0] = env
        _CUR_DECISION_LAST[1] = time.time()
        _CUR_DECISION_LAST[2] = _s
        if _s:
            _CUR_DECISION_BY_SID[_s] = (env, time.time())
            if len(_CUR_DECISION_BY_SID) > 500:
                for _k in sorted(_CUR_DECISION_BY_SID, key=lambda k: _CUR_DECISION_BY_SID[k][1])[:200]:
                    _CUR_DECISION_BY_SID.pop(_k, None)
    except Exception:
        pass

