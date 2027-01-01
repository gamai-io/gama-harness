"""Extracted from gama_harness (_no_progress_update) into gama_core.validation.no_progress_update; live harness context resolved at call time."""


def _no_progress_update(harness, prev_hash, streak, name, args, result, mutated=False):
    """NO_PROGRESS_STOP_V1 + semantic no-progress.

    Fast path (as before): hash(tool+args+result) or empty result, 2 consecutive.
    Slow path: Jaccard similarity of result words >= GAMA_NO_PROGRESS_SIM (0.85)
    for the same tool, GAMA_NO_PROGRESS_SIM_N consecutive (default 3).
    A result that is ok and carries a new file/diff/lines is not counted (productive work).

    Returns (state, streak, stop). State is _NoProgState (compatible with str).
    """
    _h = harness
    _NoProgState = _h._NoProgState
    _no_progress_empty = _h._no_progress_empty
    _no_progress_env_float = _h._no_progress_env_float
    _no_progress_env_int = _h._no_progress_env_int
    _no_progress_evidence = _h._no_progress_evidence
    _no_progress_hash = _h._no_progress_hash
    _no_progress_jaccard = _h._no_progress_jaccard
    _no_progress_words = _h._no_progress_words
    try:
        h = _no_progress_hash(name, args, result)
        prev = prev_hash if isinstance(prev_hash, _NoProgState) else _NoProgState(h=prev_hash)
        words = _no_progress_words(result)
        evidence = _no_progress_evidence(result)
        sim = _no_progress_jaccard(prev.words, words)
        sim_th = _no_progress_env_float("GAMA_NO_PROGRESS_SIM", 0.85)
        sim_n = _no_progress_env_int("GAMA_NO_PROGRESS_SIM_N", 3)
        same_tool = (prev.tool == name)
        new_evidence = bool(evidence) and not evidence.issubset(prev.evidence)
        productive = bool(isinstance(result, dict) and result.get("ok") and new_evidence)
        if mutated or productive:
            return _NoProgState(h=h, words=words, tool=name, evidence=evidence,
                                sim_streak=1 if words else 0), 0, False
        empty = _no_progress_empty(result)
        hash_hit = bool(empty or h == prev.h)
        _state_tools = ("todo_write", "plan", "memory_write", "checkpoint")
        sim_hit = bool(same_tool and name not in _state_tools and not empty and sim >= sim_th
                       and evidence.issubset(prev.evidence))
        hash_streak = int(streak) + 1 if hash_hit else 0
        sim_streak = (int(prev.sim_streak) + 1) if sim_hit else (1 if words else 0)
        reason = ""
        stop = False
        if hash_streak >= 2:
            stop, reason = True, "hash"
        elif sim_streak >= sim_n:
            stop, reason = True, "sim"
        st = _NoProgState(h=h, words=words, tool=name, evidence=evidence,
                          sim_streak=sim_streak, reason=reason)
        return st, (sim_streak if reason == "sim" else hash_streak), stop
    except Exception:
        return prev_hash, 0, False

