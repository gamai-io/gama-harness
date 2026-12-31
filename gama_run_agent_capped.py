"""Extracted from gama_harness (gama_run_agent_capped); live harness context resolved at call time."""


def run_agent_capped(harness, text, sid, max_steps=12, timeout=45.0, label="retry", model=None):
    """AGENT_CAPPED_V1 (2026-12-02): run_agent has no timeout; CLAIM_RETRY called it directly
    and that caused the 77-133 s tail in the bench (no LLM call in that period). Now:
    hard deadline, and on overrun mark the deadline so the worker thread stops at the next step.
    MODEL_INHERIT_V1 (2026-12-26): nested continuation/repair runs inherit the per-request model
    and sid ContextVars (threading.Thread does NOT inherit ContextVars -> CODE_MODEL_V1 picked
    GAMA_CODE_MODEL/opencode-go -> 402 -> cascade to deepseek-flash = model_mixed + 2x cost)."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _deadline_mark = h._deadline_mark
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _req_model_get = h._req_model_get
    _req_model_set = h._req_model_set
    _set_cur_sid = h._set_cur_sid
    log = h.log
    run_agent = h.run_agent
    threading = h.threading
    try:  # P0_NESTED_BUDGET_V1: najvise jedan nested agent run po turnu
        import gama_p0 as _P0n
        if not _P0n.allow_nested(label):
            log("P0_NESTED_BUDGET_V1: skip %s (budzet potrosen)" % str(label)[:24], "warn")
            return None
    except Exception:
        pass
    _mdl = None
    try:
        _mdl = (model or _model_override_get() or _req_model_get() or "").strip() or None
    except Exception:
        _mdl = None
    _box = {}

    def _w():
        try:
            if sid:
                try:
                    _CUR_SID_V.set(str(sid))
                except Exception:
                    pass
                try:
                    _set_cur_sid(str(sid))
                except Exception:
                    pass
            try:
                _model_override_set(_mdl)
            except Exception:
                pass
            try:
                _req_model_set(_mdl or "")
            except Exception:
                pass
            _box["r"] = run_agent(text, sid=sid, max_steps=max_steps, model=_mdl)
        except Exception as _e:
            _box["e"] = str(_e)[:160]
    _th = threading.Thread(target=_w, daemon=True, name="agent-%s" % str(label)[:12])
    _th.start()
    _th.join(float(timeout))
    if _th.is_alive():
        try:
            _deadline_mark(sid)
        except Exception:
            pass
        log("AGENT_CAPPED_V1 %s: prekoraceno %.0fs -> zadrzavam prethodni odgovor" % (label, float(timeout)), "warn")
        return None
    if _box.get("e"):
        log("AGENT_CAPPED_V1 %s greska: %s" % (label, _box["e"]), "warn")
    return _box.get("r")


