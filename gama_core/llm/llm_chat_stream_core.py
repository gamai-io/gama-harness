"""Extracted from gama_harness (_llm_chat_stream_core) into gama_core.llm.llm_chat_stream_core; live harness context resolved at call time."""
from gama_core.llm.cache_telemetry import optional_cache_fields
from gama_core.llm.context_overflow import is_overflow, recover
from gama_core.llm import route_trace as _route_trace


def _llm_chat_stream_core_impl(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, on_content=None, on_reason=None, temperature=None, seed=None):
    """STREAM_LLM_V1: same as llm_chat but with stream=True — deltas go live via callbacks
    (on_content/on_reason), and tool_calls are accumulated from SSE deltas. Returns same shape as llm_chat."""
    h = harness
    DEAD_UNTIL = h.DEAD_UNTIL
    PROV_ALLOWED = h.PROV_ALLOWED
    PROV_FAST = h.PROV_FAST
    _CODE_PROSE_RE = h._CODE_PROSE_RE
    _CUR_SID_V = h._CUR_SID_V
    _FREE_RATE_ERR = h._FREE_RATE_ERR
    _FREE_RETRY_DELAYS = h._FREE_RETRY_DELAYS
    _FREE_SEM_WAIT = h._FREE_SEM_WAIT
    _LAST_LLM_ERR = h._LAST_LLM_ERR
    _LLM_STREAM_CANCEL_TLS = h._LLM_STREAM_CANCEL_TLS
    _PAY_NEED = h._PAY_NEED
    _PINNED_PROV = h._PINNED_PROV
    _SGEN_TLS = h._SGEN_TLS
    _active_resp_clear = h._active_resp_clear
    _active_resp_set = h._active_resp_set
    _budget_precheck = h._budget_precheck
    _collapse_system_messages = h._collapse_system_messages
    _cost_track = h._cost_track
    _cur_sid_now = h._cur_sid_now
    _deadline_hit = h._deadline_hit
    _effective_providers = h._effective_providers
    _emit_stop_event = h._emit_stop_event
    _external_profile = h._external_profile
    _fix_mojibake = h._fix_mojibake
    _free_model_id = h._free_model_id
    _free_sem_acquire = h._free_sem_acquire
    _free_sem_release = h._free_sem_release
    _get_cur_decision = h._get_cur_decision
    _llm_apply_effort = h._llm_apply_effort
    _llm_apply_opts = h._llm_apply_opts
    _llm_post_stream = h._llm_post_stream
    _local_tools_compact = h._local_tools_compact
    _model_override_get = h._model_override_get
    _models_map_stream_once = h._models_map_stream_once
    _models_map_target = h._models_map_target
    _native_usage_openai = h._native_usage_openai
    _payfallback_providers = h._payfallback_providers
    _profile_full = h._profile_full
    _prompt_cache_apply = h._prompt_cache_apply
    _prov_backoff_delay = h._prov_backoff_delay
    _prov_cooldown = h._prov_cooldown
    _prov_dead_remaining = h._prov_dead_remaining
    _prov_dk = h._prov_dk
    _prov_retry_attempts = h._prov_retry_attempts
    _prov_retryable_status = h._prov_retryable_status
    _provider_list = h._provider_list
    _provider_name_or_base_is_local = h._provider_name_or_base_is_local
    _re = h._re
    _reason_from_payload = h._reason_from_payload
    _resolve_provider_key = h._resolve_provider_key
    _retry_after_s = h._retry_after_s
    _steer_pending = h._steer_pending
    _stop_flagged = h._stop_flagged
    _stop_gen_get = h._stop_gen_get
    _stream_json_fallback = h._stream_json_fallback
    _stream_native_json_fallback = h._stream_native_json_fallback
    _trim_messages_for_local = h._trim_messages_for_local
    _turn_reason_clear = h._turn_reason_clear
    _usage_add = h._usage_add
    emit_event = h.emit_event
    json = h.json
    log = h.log
    os = h.os
    requests = h.requests
    stop_requested = h.stop_requested
    time = h.time
    _finish = [""]  # FINISH_REASON_CAPTURE_V2: this stream fn needs its own cell
    try:
        _sg0 = getattr(_SGEN_TLS, "gen", None)
        if _sg0 is None:
            _sg0 = _stop_gen_get(_CUR_SID_V.get())  # STOP_GEN_V1: prekid streama na novu generaciju
    except Exception:
        _sg0 = 0
    if not model:  # MODEL_OVERRIDE_V1 (2026-11-11): per-request override iz /chat
        try:
            model = _model_override_get()
        except Exception:
            pass
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    _rt_start = time.time()
    _rt_hard_cap = None
    try:
        _hd_env = str(os.environ.get("GAMA_LLM_HARD_DEADLINE", "") or "").strip()
        if _hd_env:
            _hd_v = float(_hd_env)
            if _hd_v > 0:
                _rt_hard_cap = _hd_v
    except Exception:
        _rt_hard_cap = None
    try:
        _bpc = _budget_precheck(messages, tools=tools, model=model,
                                sid=(_CUR_SID_V.get() or None))
        if _bpc:
            return _bpc
    except Exception:
        pass
    last = None
    _pay_done = [False]  # PAYFALLBACK_V1
    _provs = _effective_providers(_provider_list("llm"))  # PAY_SWITCH_V1
    if not _external_profile() and not _profile_full():
        _ALLOWED = PROV_ALLOWED
        _pa = [p for p in _provs if str(p.get("name") or "") in _ALLOWED]
        try:  # PAY_SWITCH_V1: uz 402 ne ogranicavaj na mrtvi allowlist
            if (time.time() - float(_PAY_NEED.get("ts") or 0)) < 3600:
                _pa = []
        except Exception:
            pass
        if _pa:
            _provs = _pa
    if tools and not model:
        _provs = [p for p in _provs
                  if str(p.get("tier") or "") != "bulk" and str(p.get("kind") or "") != "no-tools"]
    if tools and not _external_profile() and not _profile_full():
        _fast = [p for p in _provs if str(p.get("name") or "") in PROV_FAST]
        if _fast:
            _provs = _fast
    _free_mid = _free_model_id(model)
    if _PINNED_PROV:
        _free_mid = None
    if _free_mid:
        _of = [p for p in _provs if str(p.get("name") or "").startswith("openrouter")]
        if not _of:
            _of = [p for p in _provider_list("llm") if str(p.get("name") or "").startswith("openrouter")]
        if _of:
            _provs = _of
    if model and not _free_mid:
        _mm = [p for p in _provs if str(p.get("model") or "") == str(model) or any(x in str(p.get("base") or "") for x in (":4000", ":8084"))]  # COMPLEX_MODEL_V1: gateway prvi
        if _mm:
            _provs = _mm + [p for p in _provs if p not in _mm]
    # MODELS_MAP_STREAM_V1 (2026-11-12): override 'provider/model' MUST go to the exact
    # vracao default deepseek-chat).
    if model and not _free_mid and "/" in str(model) \
            and not any(str(p.get("model") or "") == str(model) for p in _provs):
        _rm2 = _models_map_target(str(model))
        if _rm2:
            _dk2 = str(_rm2.get("provider") or "") + "|" + str(_rm2.get("base") or "")[:40]
            if DEAD_UNTIL.get(_dk2, 0) > time.time():  # MODEL_DEAD_SKIP_V1 -> fallback na provajdere (ne blokiraj chat)
                try:
                    log("MODEL_DEAD_SKIP_V1: %s u cooldownu -> fallback na provajdere" % str(model)[:50], "warn")
                except Exception:
                    pass
                _rm2 = None
        if _rm2:
            log("MODELS_MAP_STREAM_V1: %s -> %s (%s)" % (
                str(model)[:80], _rm2.get("model"), str(_rm2.get("base"))[:60]))
            _mm_to = timeout
            if _rt_hard_cap is not None:
                _mm_to = max(0.05, min(float(timeout or 65), _rt_hard_cap))
            _mmr = _models_map_stream_once(
                _rm2, str(model), messages, tools=tools, tool_choice=tool_choice,
                timeout=_mm_to, on_content=on_content, on_reason=on_reason,
                temperature=temperature, seed=seed)
            _mm_transient = False
            if isinstance(_mmr, dict) and not _mmr.get("ok"):
                _emsg2 = str(_mmr.get("err") or _mmr.get("error") or "")
                _mm_transient = bool(_re.search(
                    r"(?i)(401|402|403|404|429|5\d\d|payment required|unauthorized|not found|timeout|timed out|"
                    r"ssl|eof|remotedisconnected|max retries|connection|reset|aborted|proxy|network|unreachable|broken pipe)",
                    _emsg2))
                if _mm_transient:
                    try:
                        DEAD_UNTIL[_dk2] = time.time() + (30 if _re.search(r"(?i)(ssl|eof|connection|timeout|reset|aborted)", _emsg2) else 120)
                        if _re.search(r"(?i)(402|payment|quota|balance)", _emsg2):
                            _PAY_NEED["ts"] = time.time()
                    except Exception:
                        pass
                    log("MODELS_MAP_FALLBACK_V1: %s pao (%s) -> dalje na provajdere" % (str(model)[:60], _emsg2[:80]), "warn")
                else:
                    return _mmr
            if _mmr is not None and not _mm_transient:
                return _mmr
    # CACHE_PREFIX_STABLE_V1: stable provider-cache prefix on the stream path too.
    try:
        _cpr_fn2 = getattr(harness, "_cache_prefix_reorder", None)
        if callable(_cpr_fn2):
            messages = _cpr_fn2(messages)
        else:
            from gama_core.parsers.cache_prefix_reorder import cache_prefix_reorder as _cpr_core2
            messages = _cpr_core2(harness, messages)
    except Exception:
        pass
    _tmo_llm = float(timeout or 65)
    try:
        _idle_s = float(os.environ.get("GAMA_LLM_IDLE_TIMEOUT", str(max(60.0, min(300.0, _tmo_llm)))) or 180.0)
    except Exception:
        _idle_s = 180.0
    try:
        _max_s = float(os.environ.get("GAMA_LLM_MAX_STREAM_S", "1800") or 1800.0)
    except Exception:
        _max_s = 1800.0
    _dl2_base = max(_tmo_llm, _max_s)
    if _rt_hard_cap is not None:
        _dl2_base = min(_dl2_base, _rt_hard_cap)
    _DL2 = _rt_start + _dl2_base  # STREAM_OVERALL_DEADLINE_V1 + hard-deadline env cap
    _sid_stream = str(_CUR_SID_V.get() or "")
    _rt_prev = [None]
    def _rt_retry_max2():
        for _en in ("GAMA_PROV_RETRIES", "GAMA_LLM_RETRIES"):
            _ev = os.environ.get(_en)
            if _ev is not None and str(_ev).strip() != "":
                try:
                    return max(0, min(3, int(float(_ev))))
                except Exception:
                    pass
        try:
            return max(0, min(3, int(_prov_retry_attempts())))
        except Exception:
            return 1
    def _rt_retry_delay2(_base, _attempt, _left):
        try:
            _d = float(_base or 0.0)
        except Exception:
            _d = 0.0
        try:
            _left_v = max(0.0, float(_left))
        except Exception:
            _left_v = 0.0
        _jit_on = str(os.environ.get("GAMA_LLM_RETRY_JITTER", "1")).strip().lower() not in ("0", "false", "off", "no")
        try:
            _jf = float(os.environ.get("GAMA_LLM_RETRY_JITTER_FACTOR", "0.25") or 0.25)
            _jf = max(0.0, min(1.0, _jf))
        except Exception:
            _jf = 0.25
        if _jit_on and _jf > 0 and _d > 0:
            try:
                _ai = max(0, int(_attempt))
            except Exception:
                _ai = 0
            _frac = 0.08 + 0.92 * min(1.0, float(_ai) / 3.0)
            _d = _d * (1.0 + _jf * _frac)
        return max(0.0, min(_d, _left_v))
    def _rt_sleep2(_sec):
        try:
            _s = max(0.0, float(_sec or 0.0))
        except Exception:
            _s = 0.0
        if str(os.environ.get("GAMA_LLM_RETRY_SLEEP", "1")).strip().lower() in ("0", "false", "off", "no"):
            _s = 0.0
        try:
            time.sleep(_s)
        except Exception:
            pass
    def _rt_post_stream(url, body, headers, to, stage, provider, model):
        _t_att = time.time()
        try:
            _resp = _llm_post_stream(url, body, headers, to)
        except Exception as _pe:
            _st_e = None
            try:
                _st_e = int(getattr(getattr(_pe, "response", None), "status_code", 0) or
                            getattr(_pe, "status_code", 0) or 0) or None
            except Exception:
                _st_e = None
            _route_trace.record_attempt(provider=provider, model=model, ok=False,
                                        status=_st_e, reason=str(_pe),
                                        latency_ms=int((time.time() - _t_att) * 1000),
                                        fallback_from=_rt_prev[0], stage=stage)
            _rt_prev[0] = provider
            try:
                setattr(_pe, "_gama_rt_recorded", True)
            except Exception:
                pass
            raise
        _code_r = int(getattr(_resp, "status_code", 200) or 200)
        _rsn_r = ""
        if _code_r >= 400:
            try:
                _rsn_r = "HTTP %s %s" % (_code_r, str(getattr(_resp, "text", "") or "")[:200])
            except Exception:
                _rsn_r = "HTTP %s" % _code_r
        _route_trace.record_attempt(provider=provider, model=model, ok=(_code_r < 400),
                                    status=_code_r, reason=_rsn_r,
                                    latency_ms=int((time.time() - _t_att) * 1000),
                                    fallback_from=_rt_prev[0], stage=stage)
        _rt_prev[0] = provider
        try:
            setattr(_resp, "_gama_rt_recorded", True)
        except Exception:
            pass
        return _resp
    try:
        import gama_provider_adapters as _PA
    except Exception:
        _PA = None
    for p in _provs:
        if _sid_stream:
            try:
                if stop_requested(_sid_stream) or _stop_flagged(_sid_stream) or _deadline_hit(_sid_stream):
                    return {"ok": False, "stopped": True, "err": "stopped",
                            "message": {"content": "", "reasoning_content": ""}, "via": model or "", "provider": ""}
            except Exception:
                pass
        _pname = str(p.get("name") or "")
        _pmv = str(p.get("model") or "")
        _kind2 = "openai"
        if _PA is not None:
            try:
                _kind2 = _PA.adapter_kind(p)
            except Exception:
                _kind2 = "openai"
        _isgw = any(x in str(p.get("base") or "") for x in (":4000", ":8084"))
        if _free_mid and str(p.get("name") or "").startswith("openrouter"):
            m = _free_mid
        else:
            m = (str(model) if (model and (_pmv == str(model) or _isgw)) else _pmv) or str(model or "") or "deepseek-flash"
        _dk2 = _prov_dk(p, m)
        _is_free_call2 = bool(_free_mid and _pname.startswith("openrouter"))
        _dead_rem2 = _prov_dead_remaining(p, m)
        if _dead_rem2 > 0:  # STREAM_DEAD_SKIP_V1
            if _is_free_call2:
                return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                        "retry_after": int(max(1, _dead_rem2)),
                        "model": _free_mid, "provider": _pname}
            continue
        if _DL2 - time.time() <= 0.1:
            last = "deadline (%ss) presjecen" % timeout
            break
        base = str(p.get("base") or "").rstrip("/")
        key = _resolve_provider_key(p.get("key"))
        if not base:
            continue
        url = base + "/chat/completions"
        _is_local_s = _provider_name_or_base_is_local(base, _pname, m)
        _msgs2_eff, _msgs2_collapsed = _collapse_system_messages(messages, base=base, name=_pname, model=m)
        _tools2_eff = _local_tools_compact(tools) if (_is_local_s and tools) else tools
        if _is_local_s:
            _msgs2_eff = _trim_messages_for_local(_msgs2_eff, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
        body = {"model": m, "messages": _msgs2_eff, "stream": True}
        if not _is_local_s:
            body["stream_options"] = {"include_usage": True}
        # STREAM_OUTPUT_BUDGET_V1 (2026-11-15): same budget as non-stream path.
        try:
            import gama_token_budget as _TBs
            _envs = _get_cur_decision()
            _bs = _TBs.budget_for(str((_envs or {}).get("tier") or ""),
                                  "kod" if tools else "chat")
            body["max_tokens"] = int(_bs.get("max_tokens") or os.environ.get("GAMA_MAX_TOKENS_OUT", "4096"))
            try:
                _px = " ".join(str(_m.get("content") or "") for _m in (messages or [])[-2:] if isinstance(_m, dict))
                _p_hit = bool(_CODE_PROSE_RE.search(_px)) or bool(_re.search(r"(?i)(\d{2,}\s*(rijeci|rije[cč]i|words))", _px))
                if _p_hit:
                    body["max_tokens"] = max(int(body["max_tokens"]), int(os.environ.get("GAMA_PROSE_MAX_TOKENS", "8000")))
                    body.pop("stop", None)
            except Exception:
                pass
            # STREAM_FULL_MAXTOK_V2 (QBank): tool/full-profile calls must NOT be capped at
            # _TIER_BUDGET/_ENGINE_BUDGET 256-2048 tokens in the STREAMING path (non-stream path
            # already did this). Capped reasoning/tool args caused finish_reason=length + empty
            # tool args -> invalid_args. Use GAMA_FULL_MAX_TOKENS (default 8192, live 32768).
            try:
                if tools or _profile_full():
                    body["max_tokens"] = max(int(body.get("max_tokens") or 0),
                                             int(os.environ.get("GAMA_FULL_MAX_TOKENS", "8192")))
                    body.pop("stop", None)
            except Exception:
                pass
        except Exception:
            pass
        if _is_local_s:
            try:
                body["max_tokens"] = min(int(body.get("max_tokens") or 1024), int(os.environ.get("GAMA_LOCAL_MAX_TOKENS", "1024")))
            except Exception:
                body["max_tokens"] = 1024
        _llm_apply_opts(body, temperature, seed, default_temp=0.2)  # LLM_OPTS_V1
        _llm_apply_effort(body, base, m)
        if _tools2_eff:
            body["tools"] = _tools2_eff
            body["tool_choice"] = tool_choice or "auto"
        try:
            _lc_clr1 = getattr(harness, "_LLM_CTX", None)
            if _lc_clr1 is not None and hasattr(_lc_clr1, "tl_cache_key"):
                _lc_clr1.tl_cache_key = ""
        except Exception:
            pass
        body = _prompt_cache_apply(body, base, m, _msgs2_eff, _tools2_eff)
        try:
            _pck_ctx2 = body.get("prompt_cache_key") if isinstance(body, dict) else None
            if _pck_ctx2:
                _lc_ctx2 = getattr(harness, "_LLM_CTX", None)
                if _lc_ctx2 is not None:
                    _lc_ctx2.tl_cache_key = str(_pck_ctx2)
        except Exception:
            pass
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        if "opencode.ai" in str(base or "").lower():
            headers["x-opencode-session"] = str(_cur_sid_now() or "gama-harness")[:64] or "gama-harness"
        _ovf_max_s = 0
        try:
            if str(os.environ.get("GAMA_OVERFLOW_RETRY", "1")).strip().lower() not in ("0", "false", "off", "no"):
                _ovf_max_s = max(0, int(os.environ.get("GAMA_OVERFLOW_RETRIES", "2") or 2))
        except Exception:
            _ovf_max_s = 2
        _ovf_att_s = 0
        def _ovf_rebuild_s(_new_msgs):
            _me, _mc = _collapse_system_messages(_new_msgs, base=base, name=_pname, model=m)
            if _is_local_s:
                _me = _trim_messages_for_local(_me, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
            _bd = dict(body)
            _bd["messages"] = _me
            _bd = _prompt_cache_apply(_bd, base, m, _me, _tools2_eff)
            _ur = url
            _hd = headers
            if _kind2 != "openai" and _PA is not None:
                try:
                    _ur, _bd, _hd = _PA.build_request(
                        _kind2, base, m, _me, _tools2_eff,
                        (tool_choice or "auto") if _tools2_eff else None,
                        max_tokens=_bd.get("max_tokens"),
                        temperature=_bd.get("temperature"),
                        key=key, stream=True)
                except Exception:
                    pass
            return _me, _ur, _bd, _hd
        if _kind2 != "openai" and _PA is not None:
            try:
                url, body, headers = _PA.build_request(
                    _kind2, base, m, _msgs2_eff, _tools2_eff,
                    (tool_choice or "auto") if _tools2_eff else None,
                    max_tokens=body.get("max_tokens"),
                    temperature=body.get("temperature"),
                    key=key, stream=True)
            except Exception as _ae2:
                last = "native adapter build (%s): %s" % (m, str(_ae2)[:100])
                continue
        _free_held = False
        _rt_prov_lbl = _pname or base or "provider"
        r = None
        try:
            if _is_free_call2:  # FREE_STABILITY_V1: 1 paralelan free stream + retry na 429/503
                if not _free_sem_acquire(_FREE_SEM_WAIT):
                    return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                            "retry_after": 60, "model": m, "provider": p.get("name")}
                _free_held = True
            _att = 0
            _paid_att2 = 0
            _rtm_s2 = _rt_retry_max2()
            _read_to = max(float(timeout or 60), float(_idle_s) + 15.0, 180.0)
            while True:
                _rem_s = _DL2 - time.time()
                if _rem_s <= 0.05:
                    last = "deadline (%ss) presjecen" % timeout
                    r = None
                    break
                _read_eff = max(0.05, min(_read_to, _rem_s))
                _conn_eff = max(0.05, min(10.0, _rem_s))
                _stage_s = "stream" if (_att == 0 and _paid_att2 == 0 and _ovf_att_s == 0) else "retry"
                r = _rt_post_stream(url, body, headers, (_conn_eff, _read_eff), _stage_s,
                                    _rt_prov_lbl, m)
                _code = int(getattr(r, "status_code", 200) or 200)
                if _code >= 400 and _ovf_att_s < _ovf_max_s:
                    try:
                        _txt_s = str(getattr(r, "text", "") or "")
                    except Exception:
                        _txt_s = ""
                    if is_overflow(_txt_s, _code):
                        try:
                            r.close()
                        except Exception:
                            pass
                        _nm_s, _oi_s = recover(messages, model=m, level=_ovf_att_s + 1)
                        if _oi_s.get("changed"):
                            messages = _nm_s
                            _ovf_att_s += 1
                            try:
                                log("CONTEXT_OVERFLOW_RETRY_V1 level=%s chars=%s->%s" % (
                                    _oi_s.get("level"), _oi_s.get("chars_before"),
                                    _oi_s.get("chars_after")), "warn")
                            except Exception:
                                pass
                            _msgs2_eff, url, body, headers = _ovf_rebuild_s(messages)
                            try:
                                _pck_s = body.get("prompt_cache_key") if isinstance(body, dict) else None
                                if _pck_s:
                                    _lc_s = getattr(harness, "_LLM_CTX", None)
                                    if _lc_s is not None:
                                        _lc_s.tl_cache_key = str(_pck_s)
                            except Exception:
                                pass
                            continue
                if _is_free_call2 and _code in (429, 503) and _att < len(_FREE_RETRY_DELAYS):
                    _ra_sf = _retry_after_s(r, None)
                    try:
                        r.close()
                    except Exception:
                        pass
                    _d_sf = float(_FREE_RETRY_DELAYS[_att])
                    try:
                        _cap_sf = float(os.environ.get("GAMA_FREE_RETRY_MAX_SLEEP", "5") or 5)
                    except Exception:
                        _cap_sf = 5.0
                    if _ra_sf is not None:
                        if float(_ra_sf) > _cap_sf:
                            break
                        _d_sf = max(_d_sf, float(_ra_sf))
                    _left_sf = _DL2 - time.time() - 0.1
                    if _left_sf <= 0.1:
                        last = "deadline (%ss) presjecen" % timeout
                        r = None
                        break
                    _slp_sf = max(0.05, _rt_retry_delay2(_d_sf, _att, _left_sf))
                    try:
                        log("FREE_RETRY_V1: stream %s HTTP %s -> retry %.1fs attempt=%d/%d" % (
                            str(url)[:70], _code, _slp_sf, _att + 1,
                            max(1, len(_FREE_RETRY_DELAYS))))
                    except Exception:
                        pass
                    _rt_sleep2(_slp_sf)
                    _att += 1
                    continue
                if ((not _is_free_call2) and _prov_retryable_status(_code)
                        and _paid_att2 < _rtm_s2):
                    _dly2 = _prov_backoff_delay(r, _paid_att2)
                    _left2 = _DL2 - time.time() - 0.1
                    if _left2 > 0.1:
                        try:
                            r.close()
                        except Exception:
                            pass
                        _slp2 = max(0.05, _rt_retry_delay2(_dly2, _paid_att2, _left2))
                        try:
                            log("PROV_RETRY_V1: stream %s HTTP %s -> retry %.2fs attempt=%d/%d" % (
                                str(url)[:70], _code, _slp2, _paid_att2 + 1,
                                max(1, _rtm_s2)), "warn")
                        except Exception:
                            pass
                        _rt_sleep2(_slp2)
                        _paid_att2 += 1
                        continue
                break
            if r is None:
                last = last or ("deadline (%ss) presjecen" % timeout)
                continue
            try:
                _active_resp_set(_sid_stream, r)
            except Exception:
                pass
            if _is_free_call2:
                try:
                    r.encoding = "utf-8"  # FREE_STABILITY_V1: sprijeci latin-1 mojibake u SSE
                except Exception:
                    pass
            if int(getattr(r, "status_code", 200)) >= 400:
                _ed = ""
                try:
                    _et = str(getattr(r, "text", "") or "")[:1200]
                    try:
                        _ej = json.loads(_et)
                        _ed = str(((_ej.get("error") or {}).get("message") if isinstance(_ej.get("error"), dict) else _ej.get("error")) or _ej.get("message") or "")
                    except Exception:
                        _ed = _et
                except Exception:
                    _ed = ""
                _ed = " ".join(_ed.split())[:180]
                if _is_local_s:
                    _low_e = (str(getattr(r, "status_code", 0)) + " " + _ed).lower()
                    if any(k in _low_e for k in ("context", "token", "too long", "maximum", "exceed", "n_ctx",
                                                 "tools", "tool", "function", "stream_options", "template",
                                                 "jinja", "system message", "internal server", "bad request",
                                                 "400", "500", "413", "501")):
                        try:
                            try:
                                r.close()
                            except Exception:
                                pass
                            _b2 = dict(body)
                            for _k2 in ("tools", "tool_choice", "stream_options"):
                                _b2.pop(_k2, None)
                            _b2["messages"] = _trim_messages_for_local(
                                _collapse_system_messages(messages, base=base, name=_pname, model=m)[0],
                                max_chars=int(os.environ.get("GAMA_LOCAL_RETRY_CHARS", "5000")))
                            _b2["max_tokens"] = min(int(_b2.get("max_tokens") or 512),
                                                    int(os.environ.get("GAMA_LOCAL_RETRY_MAX_TOKENS", "512")))
                            _lc_rem = _DL2 - time.time()
                            if _lc_rem <= 0.1:
                                raise TimeoutError("deadline (%ss) presjecen" % timeout)
                            _lc_to = max(0.05, min(float(timeout or 60), _lc_rem))
                            _r2 = _rt_post_stream(url, _b2, headers, (max(0.05, min(10.0, _lc_rem)), _lc_to),
                                                  "local_compact", _rt_prov_lbl, m)
                            if int(getattr(_r2, "status_code", 200) or 200) < 400:
                                r = _r2
                                log("LOCAL_COMPACT_RETRY_V1(stream): %s ok without tools/trimmed context" % str(m)[:50])
                            else:
                                try:
                                    _ed = ("retry: " + str(getattr(_r2, "text", "") or ""))[:180].replace("\n", " ")
                                except Exception:
                                    pass
                                try:
                                    r.close()
                                except Exception:
                                    pass
                                r = _r2
                        except Exception:
                            pass
                if int(getattr(r, "status_code", 200)) >= 400:
                    _prov_cooldown(_dk2, resp=r)  # STREAM_DEAD_MARK_V2: Retry-After cap 120 / 5xx / 401-404
                    last = "HTTP %s (%s)%s" % (r.status_code, m, (": " + _ed) if _ed else "")
                    try:
                        _LAST_LLM_ERR["ts"] = time.time(); _LAST_LLM_ERR["msg"] = last
                    except Exception:
                        pass
                    if int(getattr(r, "status_code", 0)) == 402 and not _pay_done[0]:
                        _alt2 = _payfallback_providers(_provs)
                        if _alt2:
                            _pay_done[0] = True
                            _provs.extend(_alt2)
                            log("PAYFALLBACK_V1(stream): 402 -> %s" % ",".join(str(x.get("name")) for x in _alt2), "warn")
                            continue
                    if _is_free_call2:
                        _ra_z = _retry_after_s(r, None)
                        _ra_zs = 60.0 if _ra_z is None else float(_ra_z)
                        DEAD_UNTIL[_dk2] = time.time() + max(0.0, _ra_zs)
                        return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                                "retry_after": int(max(1.0, _ra_zs)),
                                "model": m, "provider": p.get("name")}
                    continue
            if _kind2 != "openai" and _PA is not None:
                _nsc = _stream_native_json_fallback(r, _kind2, m, _pname, on_content, on_reason)
            else:
                _nsc = _stream_json_fallback(r, m, _pname, on_content, on_reason)
            if _nsc is not None:
                _nsc["requested"] = model
                return _nsc
            content, reason, tcs = "", "", {}
            _dl_hit = False
            _uerr = None
            _stream_usage = {}
            _ps_ev = [0]
            _sp_nat = None
            _nat_done = False
            _last_rx = time.time()
            for ln in r.iter_lines(decode_unicode=True):
                _now_rx = time.time()
                _idle_hit = (_now_rx - _last_rx) > _idle_s
                if ln and str(ln).strip():
                    _last_rx = _now_rx
                _over_hit = bool(_DL2 and _now_rx > _DL2)
                if _idle_hit or _over_hit:
                    _dl_hit = True
                    try:
                        r.close()
                    except Exception:
                        pass
                    last = ("stream %s timeout (idle=%.0fs max=%.0fs, %s)" %
                            ("idle" if _idle_hit else "overall", _idle_s, _max_s, m))
                    try:
                        log("STREAM_%s_TIMEOUT_V1: prekid poslije %.1fs via=%s (content=%d tcs=%d idle=%.0f)" % (
                            "IDLE" if _idle_hit else "OVERALL", _now_rx - _last_rx if _idle_hit else _now_rx, m,
                            len(content), len(tcs), _idle_s))
                    except Exception:
                        pass
                    break
                if _kind2 != "openai" and _PA is not None:
                    if _sp_nat is None:
                        _sp_nat = _PA.StreamParser(_kind2)
                    for _ev in _sp_nat.feed(str(ln) if ln else ""):
                        if not isinstance(_ev, tuple) or not _ev:
                            continue
                        _et = _ev[0]
                        if _et == "content":
                            _ct = _fix_mojibake(str(_ev[1] or ""))
                            if _ct:
                                content += _ct
                                if not _ps_ev[0]:
                                    _ps_ev[0] = 1
                                    try:
                                        emit_event({"type": "provider_stream", "model": m, "provider": _pname})
                                    except Exception:
                                        pass
                                if on_content:
                                    try:
                                        on_content(_ct)
                                    except Exception:
                                        pass
                        elif _et == "reason":
                            _rc = _fix_mojibake(str(_ev[1] or ""))
                            if _rc:
                                reason += _rc
                                if on_reason:
                                    try:
                                        on_reason(_rc)
                                    except Exception:
                                        pass
                        elif _et == "tool":
                            try:
                                i = int(_ev[1] or 0)
                            except Exception:
                                i = 0
                            _cid_n = str(_ev[2] or "") if len(_ev) > 2 else ""
                            _nm_n = str(_ev[3] or "") if len(_ev) > 3 else ""
                            _ad_n = str(_ev[4] or "") if len(_ev) > 4 else ""
                            slot = tcs.setdefault(i, {"id": "", "type": "function",
                                                      "function": {"name": "", "arguments": ""}})
                            if _cid_n:
                                slot["id"] = _cid_n
                            if _nm_n:
                                slot["function"]["name"] = _nm_n
                            if _ad_n:
                                slot["function"]["arguments"] += _ad_n
                                try:
                                    _pgc2 = len(slot["function"]["arguments"])
                                    _pgl2 = slot.get("_pg_t")
                                    if _pgc2 <= 64 or _pgl2 is None or (time.time() - float(_pgl2)) >= 0.4:
                                        slot["_pg_t"] = time.time()
                                        emit_event({"type": "tool_progress", "name": slot["function"]["name"],
                                                    "chars": _pgc2})
                                except Exception:
                                    pass
                        elif _et == "usage":
                            _nu2 = _native_usage_openai(_ev[1])
                            if _nu2:
                                _stream_usage = _nu2
                                try:
                                    _usage_add({"usage": _nu2, "model": m}, model=m)
                                except Exception:
                                    pass
                        elif _et == "finish":
                            try:
                                if len(_ev) > 1 and _ev[1]:
                                    _finish[0] = str(_ev[1])
                            except Exception:
                                pass
                        elif _et == "error":
                            _uerr = str(_ev[1] if len(_ev) > 1 else "stream error")
                            break
                        elif _et == "done":
                            _nat_done = True
                    if _uerr or _nat_done:
                        break
                    continue
                if not ln or not ln.startswith("data: "):
                    continue
                s = ln[6:]
                if s.strip() == "[DONE]":
                    break
                try:
                    j = json.loads(s)
                except Exception:
                    continue
                if isinstance(j, dict) and j.get("error"):  # FREE_STABILITY_V1: engine_error u SSE
                    _uerr = j.get("error")
                    break
                try:
                    if j.get("usage"):
                        _stream_usage = j.get("usage") or {}
                        _usage_add(j, model=m)
                except Exception:
                    pass
                ch = (j.get("choices") or [{}])[0]
                dl = ch.get("delta") or {}
                # FINISH_REASON_CAPTURE_V1 (2026-12-06, dokaz ABC: provider salje "length" a harness
                # rejects it -> a truncated response looks like a clean finish).
                try:
                    _fr = ch.get("finish_reason")
                    if _fr:
                        _finish[0] = str(_fr)
                except Exception:
                    pass
                _rc = _reason_from_payload(dl)
                if _rc:
                    _rc = _fix_mojibake(_rc)
                    reason += _rc
                    if on_reason:
                        try:
                            on_reason(_rc)
                        except Exception:
                            pass
                try:
                    _ce_v1 = getattr(_LLM_STREAM_CANCEL_TLS, "ev", None)
                    if _ce_v1 is not None and _ce_v1.is_set():
                        try: r.close()
                        except Exception: pass
                        return {"ok": False, "stopped": True, "err": "client_disconnect",
                                "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)},
                                "via": m, "provider": p.get("name")}
                except Exception:
                    pass
                try:
                    _sg_cur = _CUR_SID_V.get()
                    if _sg_cur and _steer_pending(_sg_cur):  # STEER_STREAM_V1: steer has priority over stop
                        try: r.close()
                        except Exception: pass
                        return {"ok": False, "steer_interrupt": True, "err": "steer",
                                "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)},
                                "via": m, "provider": p.get("name")}
                    if (stop_requested(_sg_cur) or _stop_flagged(_sg_cur)
                            or _stop_gen_get(_sg_cur) != _sg0):
                        try: r.close()
                        except Exception: pass
                        _emit_stop_event(_CUR_SID_V.get())
                        return {"ok": False, "stopped": True, "err": "stopped", "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)}, "via": m, "provider": p.get("name")}
                    if _sg_cur and _deadline_hit(_sg_cur):
                        try: r.close()
                        except Exception: pass
                        return {"ok": False, "timeout": True, "stopped": True, "err": "deadline",
                                "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)}, "via": m, "provider": p.get("name")}
                except Exception:
                    pass
                _ct = dl.get("content")
                if _ct:
                    _ct = _fix_mojibake(_ct)
                    content += _ct
                    if not _ps_ev[0]:
                        _ps_ev[0] = 1
                        try:
                            emit_event({"type": "provider_stream", "model": m, "provider": _pname})
                        except Exception:
                            pass
                    if on_content:
                        try:
                            on_content(_ct)
                        except Exception:
                            pass
                for tcd in (dl.get("tool_calls") or []):
                    i = int(tcd.get("index", 0) or 0)
                    slot = tcs.setdefault(i, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    if tcd.get("id"):
                        slot["id"] = tcd["id"]
                    fn = tcd.get("function") or {}
                    if fn.get("name"):
                        slot["function"]["name"] += fn["name"]
                    if fn.get("arguments"):
                        slot["function"]["arguments"] += fn["arguments"]
                        try:
                            _pgc2 = len(slot["function"]["arguments"])
                            _pgl2 = slot.get("_pg_t")
                            if _pgc2 <= 64 or _pgl2 is None or (time.time() - float(_pgl2)) >= 0.4:
                                slot["_pg_t"] = time.time()
                                emit_event({"type": "tool_progress", "name": slot["function"]["name"],
                                            "chars": _pgc2})
                        except Exception:
                            pass
            def _stream_partial_reset():
                try:
                    if content or reason or tcs or _ps_ev[0]:
                        _sg_r = str(_CUR_SID_V.get() or "")
                        emit_event({"type": "gama_reset"})
                        if _sg_r:
                            try: _turn_reason_clear(_sg_r)
                            except Exception: pass
                except Exception:
                    pass
            if _uerr:
                try:
                    _route_trace.mark_last_failure("stream error: %s" % str(_uerr)[:100])
                except Exception:
                    pass
                if _is_free_call2:
                    DEAD_UNTIL[_dk2] = time.time() + 60
                    return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                            "retry_after": 60, "model": m, "provider": p.get("name")}
                last = "stream error (%s): %s" % (m, str(_uerr)[:120])
                _stream_partial_reset()
                continue
            if _dl_hit:
                try:
                    _route_trace.mark_last_failure("stream timeout")
                except Exception:
                    pass
                _stream_partial_reset()
                continue
            if not content and not tcs:
                try:
                    _route_trace.mark_last_failure("empty stream")
                except Exception:
                    pass
                last = "prazan stream (%s)" % m
                _stream_partial_reset()
                continue
            msg = {"content": _fix_mojibake(content)}
            if reason:
                msg["reasoning_content"] = _fix_mojibake(reason)
            if tcs:
                msg["tool_calls"] = [tcs[k] for k in sorted(tcs.keys())]
            DEAD_UNTIL.pop(_dk2, None)
            _res = {"ok": True, "message": msg, "via": m, "provider": p.get("name"),
                    "finish_reason": (_finish[0] if "_finish" in dir() else "")}
            try:
                if not _res.get("usage") and isinstance(_stream_usage, dict):
                    _su_res = dict(_stream_usage)
                    try:
                        _su_opt = optional_cache_fields(_stream_usage)
                        if _su_opt:
                            _su_res.update(_su_opt)
                    except Exception:
                        pass
                    _res["usage"] = _su_res
                _cost_track(_res, m)
            except Exception:
                pass
            if _free_mid:
                _u = _stream_usage or {}
                _fu2 = {"prompt_tokens": int(_u.get("prompt_tokens") or 0),
                        "completion_tokens": int(_u.get("completion_tokens") or 0),
                        "cost_usd": 0.0}
                try:
                    _fu2_opt = optional_cache_fields(_u)
                    if _fu2_opt:
                        _fu2.update(_fu2_opt)
                except Exception:
                    pass
                _res.update({"model": m, "free": True, "usage": _fu2})
            return _res
        except Exception as e:
            try:
                _rt_seen2 = bool(getattr(e, "_gama_rt_recorded", False))
                if not _rt_seen2:
                    _er_s = getattr(e, "response", None)
                    if _er_s is not None:
                        _rt_seen2 = bool(getattr(_er_s, "_gama_rt_recorded", False))
                if not _rt_seen2:
                    _st_x = None
                    try:
                        _st_x = int(getattr(getattr(e, "response", None), "status_code", 0) or
                                    getattr(e, "status_code", 0) or 0) or None
                    except Exception:
                        _st_x = None
                    _route_trace.record_attempt(provider=_rt_prov_lbl, model=m, ok=False,
                                                status=_st_x, reason=str(e),
                                                latency_ms=0, fallback_from=_rt_prev[0],
                                                stage="stream_exc")
                    _rt_prev[0] = _rt_prov_lbl
            except Exception:
                pass
            _prov_cooldown(_dk2, exc=e)  # STREAM_DEAD_MARK_V2: timeout/5xx -> cooldown
            last = "%s: %s" % (m, str(e)[:120])
            try:
                _LAST_LLM_ERR["ts"] = time.time(); _LAST_LLM_ERR["msg"] = last
            except Exception:
                pass
            if _re.search(r"(?i)(402|payment required|insufficient|quota|balance)", str(e)) and not _pay_done[0]:
                _alt3 = _payfallback_providers(_provs)
                if _alt3:
                    _pay_done[0] = True
                    _provs.extend(_alt3)
                    log("PAYFALLBACK_V1(stream exc): 402 -> %s" % ",".join(str(x.get("name")) for x in _alt3), "warn")
                    continue
            try:
                if content or reason or tcs:
                    emit_event({"type": "gama_reset"})
                    _sg_r2 = str(_CUR_SID_V.get() or "")
                    if _sg_r2:
                        _turn_reason_clear(_sg_r2)
            except Exception:
                pass
            continue
        finally:
            try:
                _active_resp_clear(_sid_stream, locals().get("r"))
            except Exception:
                pass
            if _free_held:
                _free_sem_release()
    if not last:
        try:
            if time.time() - float(_LAST_LLM_ERR.get("ts") or 0) < 300:
                last = str(_LAST_LLM_ERR.get("msg") or "")
        except Exception:
            pass
    return {"ok": False, "err": "LLM stream error: %s" % (last or "no provider available")}


def _llm_chat_stream_core(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, on_content=None, on_reason=None, temperature=None, seed=None):
    _route_trace.begin_request()
    try:
        return _llm_chat_stream_core_impl(harness, messages, tools=tools, tool_choice=tool_choice,
                                          model=model, timeout=timeout, on_content=on_content,
                                          on_reason=on_reason, temperature=temperature, seed=seed)
    finally:
        _route_trace.end_request(harness)
