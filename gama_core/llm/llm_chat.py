"""Extracted from gama_harness (llm_chat) into gama_core.llm.llm_chat; live harness context resolved at call time."""


def llm_chat(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, temperature=None, seed=None):
    """MODEL_FALLBACK_V1 (2026-11-12): override model koji padne na timeout/403/429/5xx
    -> JEDAN retry na default (deepseek-flash). 400/validacija/safety se NE retry-uje."""
    h = harness
    if temperature is None:  # BATCH 184: ambient agent temperature fallback
        try:
            from gama_core.agent.agent_profile import effective_temperature as _effective_temperature
            temperature = _effective_temperature()
        except Exception:
            pass
    _cost_track = h._cost_track
    _llm_chat_core = h._llm_chat_core
    _model_canonical = h._model_canonical
    _model_fail_reason = h._model_fail_reason
    _model_fallback_mark = h._model_fallback_mark
    _model_fallback_state = h._model_fallback_state
    _model_fallback_target = h._model_fallback_target
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _model_should_fallback = h._model_should_fallback
    _req_model_get = h._req_model_get
    log = h.log
    _ovr = None
    try:
        _ovr = _model_override_get()
    except Exception:
        pass
    try:
        _ovr = str(_ovr or "") or _req_model_get() or None
    except Exception:
        pass
    try:
        _ovr = str(_ovr or "") or _req_model_get() or None
    except Exception:
        pass
    _eff = str(model or _ovr or "")
    _st = _model_fallback_state()
    # MODEL_OVERRIDE_WINS_V1: per-request model takes precedence over internal (explain/code) model
    _use_model = str(_ovr or model or "")
    if not _use_model:
        try:
            _use_model = str(_model_canonical() or "")
        except Exception:
            _use_model = ""
    _annotate = None
    if _st and _eff and _eff == str(_st.get("from") or ""):
        _use_model = _st.get("to") or _model_fallback_target()
        _annotate = str(_st.get("from"))
    _res = _llm_chat_core(messages, tools=tools, tool_choice=tool_choice, model=_use_model,
                          timeout=timeout, temperature=temperature, seed=seed)
    _cost_track(_res, _use_model)
    try:
        if _annotate and isinstance(_res, dict) and _res.get("ok"):
            _res.setdefault("fallback_from", _annotate)
            _res["model"] = _res.get("model") or _res.get("via") or _use_model
            return _res
        if _model_should_fallback(_res, _eff, _ovr):
            _fb = _model_fallback_target()
            log("MODEL_FALLBACK: %s -> %s (%s)" % (
                _eff[:80], _fb, _model_fail_reason(_res)[:120]))
            _r2 = _llm_chat_core(messages, tools=tools, tool_choice=tool_choice, model=_fb,
                                 timeout=timeout, temperature=temperature, seed=seed)
            if isinstance(_r2, dict) and _r2.get("ok"):
                _r2["fallback_from"] = _eff
                _r2["model"] = _r2.get("model") or _r2.get("via") or _fb
                try:
                    _model_override_set(_fb)
                    _model_fallback_mark(_eff, _r2.get("model"))
                except Exception:
                    pass
                log("MODEL_FALLBACK: ok via=%s" % str(_r2.get("via") or _fb)[:80])
                return _r2
            log("MODEL_FALLBACK_FAIL: %s -> %s (%s)" % (
                _eff[:80], _fb, _model_fail_reason(_r2)[:120]))
            return _res
    except Exception:
        pass
    return _res

