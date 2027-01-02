"""Extracted from gama_harness (gama_llm_chat_stream); live harness context resolved at call time."""


def llm_chat_stream(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, on_content=None, on_reason=None, temperature=None, seed=None):
    """MODEL_FALLBACK_V1 (2026-11-12): same as llm_chat wrapper, for stream.
    Retry only if nothing was emitted (so text isn't duplicated)."""
    h = harness
    if temperature is None:  # BATCH 184: ambient agent temperature fallback
        try:
            from gama_core.agent.agent_profile import effective_temperature as _effective_temperature
            temperature = _effective_temperature()
        except Exception:
            pass
    _llm_chat_stream_core = h._llm_chat_stream_core
    _model_canonical = h._model_canonical
    _model_fail_reason = h._model_fail_reason
    _model_fallback_mark = h._model_fallback_mark
    _model_fallback_state = h._model_fallback_state
    _model_fallback_target = h._model_fallback_target
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _model_should_fallback = h._model_should_fallback
    log = h.log
    _ovr = None
    try:
        _ovr = _model_override_get()
    except Exception:
        pass
    _eff = str(model or _ovr or "")
    _st = _model_fallback_state()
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
    _emitted = {"n": 0}

    def _oc(x):
        _emitted["n"] += 1
        if on_content:
            try:
                on_content(x)
            except Exception:
                pass

    def _orr(x):
        if on_reason:
            try:
                on_reason(x)
            except Exception:
                pass

    _res = _llm_chat_stream_core(messages, tools=tools, tool_choice=tool_choice,
                                 model=_use_model, timeout=timeout, on_content=_oc,
                                 on_reason=_orr, temperature=temperature, seed=seed)
    if isinstance(_res, dict) and (_res.get("steer_interrupt") or _res.get("stopped")):
        return _res
    try:
        if _annotate and isinstance(_res, dict) and _res.get("ok"):
            _res.setdefault("fallback_from", _annotate)
            _res["model"] = _res.get("model") or _res.get("via") or _use_model
            return _res
        if _model_should_fallback(_res, _eff, _ovr):
            if _emitted["n"]:
                log("MODEL_FALLBACK_SKIP: djelimican stream (%d delta) -> bez duplog retry" % _emitted["n"])
                return _res
            _fb = _model_fallback_target()
            log("MODEL_FALLBACK: %s -> %s (%s)" % (
                _eff[:80], _fb, _model_fail_reason(_res)[:120]))
            _r2 = _llm_chat_stream_core(messages, tools=tools, tool_choice=tool_choice,
                                        model=_fb, timeout=timeout, on_content=_oc,
                                        on_reason=_orr, temperature=temperature, seed=seed)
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


