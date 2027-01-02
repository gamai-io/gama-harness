"""Extracted from gama_harness (gama_models_stream); live harness context resolved at call time."""
from gama_core.llm.cache_telemetry import optional_cache_fields
from gama_core.llm.context_overflow import is_overflow, recover
from gama_core.llm import route_trace as _route_trace


def models_map_stream_once_impl(harness, rm, model, messages, tools=None, tool_choice=None, timeout=65,
                            on_content=None, on_reason=None, temperature=None, seed=None):
    """MODEL_OVERRIDE_MAP_V2: one STREAM call to the exact selected model/provider.
    Returns same shape as llm_chat_stream, with model = ACTUAL model sent to provider."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _collapse_system_messages = h._collapse_system_messages
    _cost_usd_for = h._cost_usd_for
    _cur_sid_now = h._cur_sid_now
    _fix_mojibake = h._fix_mojibake
    _llm_apply_effort = h._llm_apply_effort
    _llm_apply_opts = h._llm_apply_opts
    _llm_post_stream = h._llm_post_stream
    _local_tools_compact = h._local_tools_compact
    _prompt_cache_apply = h._prompt_cache_apply
    _provider_name_or_base_is_local = h._provider_name_or_base_is_local
    _reason_from_payload = h._reason_from_payload
    _steer_pending = h._steer_pending
    _stop_flagged = h._stop_flagged
    _stop_gen_get = h._stop_gen_get
    _stream_json_fallback = h._stream_json_fallback
    _trim_messages_for_local = h._trim_messages_for_local
    _usage_add = h._usage_add
    emit_event = h.emit_event
    json = h.json
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    if not isinstance(rm, dict) or not rm.get("base"):
        return None
    try:
        timeout = min(float(timeout or 65), float(os.environ.get("GAMA_LLM_MAX_TIMEOUT", "300")))
    except Exception:
        timeout = 45
    try:
        _hd_env_m = str(os.environ.get("GAMA_LLM_HARD_DEADLINE", "") or "").strip()
        if _hd_env_m:
            _hd_vm = float(_hd_env_m)
            if _hd_vm > 0:
                timeout = min(timeout, _hd_vm)
    except Exception:
        pass
    _DLm = time.time() + float(timeout)
    _actual = str(rm.get("model") or "")
    _prov = str(rm.get("provider") or "")
    _base_m = str(rm.get("base") or "").rstrip("/")
    url = _base_m + "/chat/completions"
    _loc_m = _provider_name_or_base_is_local(_base_m, _prov, _actual)
    # CACHE_PREFIX_STABLE_V1: stable provider-cache prefix on models_map stream path too.
    try:
        _cpr_m = getattr(harness, "_cache_prefix_reorder", None)
        if callable(_cpr_m):
            messages = _cpr_m(messages)
        else:
            from gama_core.parsers.cache_prefix_reorder import cache_prefix_reorder as _cpr_mc
            messages = _cpr_mc(harness, messages)
    except Exception:
        pass
    _sm_eff, _sm_col = _collapse_system_messages(messages, base=_base_m, name=_prov, model=_actual)
    _tl_m = _local_tools_compact(tools) if (_loc_m and tools) else tools
    if _loc_m:
        _sm_eff = _trim_messages_for_local(_sm_eff, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
    body = {"model": _actual, "messages": _sm_eff, "stream": True}
    if not _loc_m:
        body["stream_options"] = {"include_usage": True}
    try:
        _llm_apply_opts(body, temperature, seed, default_temp=0.2)
        _llm_apply_effort(body, _base_m, _actual)
    except Exception:
        pass
    if _loc_m:
        try:
            body["max_tokens"] = min(int(body.get("max_tokens") or 1024), int(os.environ.get("GAMA_LOCAL_MAX_TOKENS", "1024")))
        except Exception:
            body["max_tokens"] = 1024
    if _tl_m:
        body["tools"] = _tl_m
        body["tool_choice"] = tool_choice or "auto"
    try:
        _lc_clr2 = getattr(h, "_LLM_CTX", None)
        if _lc_clr2 is not None and hasattr(_lc_clr2, "tl_cache_key"):
            _lc_clr2.tl_cache_key = ""
    except Exception:
        pass
    body = _prompt_cache_apply(body, _base_m, _actual, _sm_eff, _tl_m)
    try:
        _pck_m = body.get("prompt_cache_key") if isinstance(body, dict) else None
        if _pck_m:
            _lc_m = getattr(harness, "_LLM_CTX", None)
            if _lc_m is not None:
                _lc_m.tl_cache_key = str(_pck_m)
    except Exception:
        pass
    headers = {"Content-Type": "application/json"}
    if rm.get("key"):
        headers["Authorization"] = "Bearer " + str(rm.get("key"))
    if "opencode.ai" in str(url or "").lower() or "opencode.ai" in str(rm.get("base") or "").lower():
        headers["x-opencode-session"] = str(_cur_sid_now() or "gama-harness")[:64] or "gama-harness"
    _ovf_max_m = 0
    try:
        if str(os.environ.get("GAMA_OVERFLOW_RETRY", "1")).strip().lower() not in ("0", "false", "off", "no"):
            _ovf_max_m = max(0, int(os.environ.get("GAMA_OVERFLOW_RETRIES", "2") or 2))
    except Exception:
        _ovf_max_m = 2
    _ovf_att_m = 0
    _rt_prev_m = [None]
    _rt_lbl_m = _prov or _base_m or "provider"
    def _rt_post_m(url, body, headers, to, stage):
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
            _route_trace.record_attempt(provider=_rt_lbl_m, model=_actual, ok=False,
                                        status=_st_e, reason=str(_pe),
                                        latency_ms=int((time.time() - _t_att) * 1000),
                                        fallback_from=_rt_prev_m[0], stage=stage)
            _rt_prev_m[0] = _rt_lbl_m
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
        _route_trace.record_attempt(provider=_rt_lbl_m, model=_actual, ok=(_code_r < 400),
                                    status=_code_r, reason=_rsn_r,
                                    latency_ms=int((time.time() - _t_att) * 1000),
                                    fallback_from=_rt_prev_m[0], stage=stage)
        _rt_prev_m[0] = _rt_lbl_m
        try:
            setattr(_resp, "_gama_rt_recorded", True)
        except Exception:
            pass
        return _resp
    _first_m = True
    while True:
        if not _first_m:
            _rem_m = _DLm - time.time()
            if _rem_m <= 0.1:
                _route_trace.record_attempt(provider=_prov, model=_actual, ok=False,
                                            status=None, reason="deadline", latency_ms=0,
                                            stage="models_map_stream")
                return {"ok": False, "err": "models_map: deadline (%ss) presjecen" % timeout,
                        "model": _actual, "provider": _prov, "requested": model}
            _tmo_m = max(0.05, min(float(timeout), _rem_m))
        else:
            if _DLm - time.time() <= 0.05:
                _route_trace.record_attempt(provider=_prov, model=_actual, ok=False,
                                            status=None, reason="deadline", latency_ms=0,
                                            stage="models_map_stream")
                return {"ok": False, "err": "models_map: deadline (%ss) presjecen" % timeout,
                        "model": _actual, "provider": _prov, "requested": model}
            _tmo_m = float(timeout)
            _first_m = False
        try:
            r = _rt_post_m(url, body, headers, (max(0.05, min(10.0, _tmo_m)), _tmo_m),
                           "models_map_stream" if not _ovf_att_m else "overflow")
        except Exception as _e:
            return {"ok": False, "err": "models_map: %s" % str(_e)[:160], "model": _actual,
                    "provider": _prov, "requested": model}
        _code = int(getattr(r, "status_code", 200) or 200)
        _txt = ""
        if _code >= 400:
            try:
                _txt = str(getattr(r, "text", "") or "")[:500]
            except Exception:
                pass
            if _ovf_att_m < _ovf_max_m and is_overflow(_txt, _code):
                try:
                    r.close()
                except Exception:
                    pass
                _nm_m, _oi_m = recover(messages, model=_actual, level=_ovf_att_m + 1)
                if _oi_m.get("changed"):
                    messages = _nm_m
                    _ovf_att_m += 1
                    try:
                        log("CONTEXT_OVERFLOW_RETRY_V1 level=%s chars=%s->%s" % (
                            _oi_m.get("level"), _oi_m.get("chars_before"),
                            _oi_m.get("chars_after")), "warn")
                    except Exception:
                        pass
                    _sm_eff, _sm_col = _collapse_system_messages(
                        messages, base=_base_m, name=_prov, model=_actual)
                    if _loc_m:
                        _sm_eff = _trim_messages_for_local(
                            _sm_eff, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
                    body = dict(body)
                    body["messages"] = _sm_eff
                    body = _prompt_cache_apply(body, _base_m, _actual, _sm_eff, _tl_m)
                    try:
                        _pck_m2 = body.get("prompt_cache_key") if isinstance(body, dict) else None
                        if _pck_m2:
                            _lc_m2 = getattr(harness, "_LLM_CTX", None)
                            if _lc_m2 is not None:
                                _lc_m2.tl_cache_key = str(_pck_m2)
                    except Exception:
                        pass
                    continue
        break
    if _code >= 400:
        if _loc_m:
            _low_m = (str(_code) + " " + _txt).lower()
            if any(k in _low_m for k in ("context", "token", "too long", "maximum", "exceed", "n_ctx",
                                         "tools", "tool", "function", "stream_options", "template",
                                         "jinja", "system message", "internal server", "bad request",
                                         "400", "500", "413", "501")):
                try:
                    try:
                        r.close()
                    except Exception:
                        pass
                    _bb = dict(body)
                    for _k2 in ("tools", "tool_choice", "stream_options"):
                        _bb.pop(_k2, None)
                    _bb["messages"] = _trim_messages_for_local(
                        _collapse_system_messages(messages, base=_base_m, name=_prov, model=_actual)[0],
                        max_chars=int(os.environ.get("GAMA_LOCAL_RETRY_CHARS", "5000")))
                    _bb["max_tokens"] = min(int(_bb.get("max_tokens") or 512),
                                            int(os.environ.get("GAMA_LOCAL_RETRY_MAX_TOKENS", "512")))
                    _lc_rem_m = _DLm - time.time()
                    if _lc_rem_m <= 0.1:
                        raise TimeoutError("deadline (%ss) presjecen" % timeout)
                    _lc_to_m = max(0.05, min(float(timeout), _lc_rem_m))
                    _r2 = _rt_post_m(url, _bb, headers, (max(0.05, min(10.0, _lc_to_m)), _lc_to_m), "local_compact")
                    _c2 = int(getattr(_r2, "status_code", 200) or 200)
                    if _c2 < 400:
                        r = _r2
                        _code = _c2
                        log("LOCAL_COMPACT_RETRY_V1(models_map stream): %s ok without tools/trimmed context" % str(_actual)[:50])
                    else:
                        try:
                            _txt = str(getattr(_r2, "text", "") or "")[:300]
                        except Exception:
                            pass
                        r = _r2
                        _code = _c2
                except Exception:
                    pass
        if _code >= 400:
            return {"ok": False, "err": "models_map HTTP %s: %s" % (_code, _txt[:300]),
                    "http_status": _code, "model": _actual, "provider": _prov, "requested": model}
    _nsm = _stream_json_fallback(r, _actual, _prov, on_content, on_reason)
    if _nsm is not None:
        return _nsm
    content, reason, tcs, usage = "", "", {}, {}
    _finish = [""]  # FINISH_REASON_CAPTURE_V1
    _sg0_m = 0
    _psm_ev = [0]
    try:
        _sg0_m = _stop_gen_get(_CUR_SID_V.get())
    except Exception:
        _sg0_m = 0
    try:
        for ln in r.iter_lines(decode_unicode=True):
            try:
                _sid_m = _CUR_SID_V.get()
                if _sid_m:
                    if (stop_requested(_sid_m) or _stop_flagged(_sid_m)
                            or _stop_gen_get(_sid_m) != _sg0_m):
                        try:
                            r.close()
                        except Exception:
                            pass
                        return {"ok": False, "stopped": True, "err": "stopped",
                                "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)},
                                "via": _actual, "model": _actual, "provider": _prov, "requested": model}
                    if _steer_pending(_sid_m):
                        try:
                            r.close()
                        except Exception:
                            pass
                        return {"ok": False, "steer_interrupt": True, "err": "steer",
                                "message": {"content": _fix_mojibake(content), "reasoning_content": _fix_mojibake(reason)},
                                "via": _actual, "model": _actual, "provider": _prov, "requested": model}
            except Exception:
                pass
            if not ln or not ln.startswith("data: "):
                continue
            s = ln[6:]
            if s.strip() == "[DONE]":
                break
            try:
                j = json.loads(s)
            except Exception:
                continue
            if isinstance(j, dict) and j.get("error"):
                try:
                    _route_trace.mark_last_failure("stream error: %s" % str(j.get("error"))[:120])
                except Exception:
                    pass
                return {"ok": False, "err": "models_map stream: %s" % str(j.get("error"))[:160],
                        "model": _actual, "provider": _prov, "requested": model}
            try:
                if j.get("usage"):
                    usage = j.get("usage") or {}
                    _usage_add(j, model=_actual)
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
            _ct = dl.get("content")
            if _ct:
                _ct = _fix_mojibake(_ct)
                content += _ct
                if not _psm_ev[0]:
                    _psm_ev[0] = 1
                    try:
                        emit_event({"type": "provider_stream", "model": _actual, "provider": _prov})
                    except Exception:
                        pass
                if on_content:
                    try:
                        on_content(_ct)
                    except Exception:
                        pass
            for tcd in (dl.get("tool_calls") or []):
                i = int(tcd.get("index", 0) or 0)
                slot = tcs.setdefault(i, {"id": "", "type": "function",
                                          "function": {"name": "", "arguments": ""}})
                if tcd.get("id"):
                    slot["id"] = tcd["id"]
                fn = tcd.get("function") or {}
                if fn.get("name"):
                    slot["function"]["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["function"]["arguments"] += fn["arguments"]
                    try:
                        _pgc1 = len(slot["function"]["arguments"])
                        _pgl1 = slot.get("_pg_t")
                        if _pgc1 <= 64 or _pgl1 is None or (time.time() - float(_pgl1)) >= 0.4:
                            slot["_pg_t"] = time.time()
                            emit_event({"type": "tool_progress", "name": slot["function"]["name"],
                                        "chars": _pgc1})
                    except Exception:
                        pass
    except Exception as _e:
        try:
            _route_trace.mark_last_failure("stream read: %s" % str(_e)[:120])
        except Exception:
            pass
        return {"ok": False, "err": "models_map stream: %s" % str(_e)[:160], "model": _actual,
                "provider": _prov, "requested": model}
    if not content and not tcs:
        try:
            _route_trace.mark_last_failure("empty stream")
        except Exception:
            pass
        return {"ok": False, "err": "models_map: empty stream (%s)" % _actual,
                "model": _actual, "provider": _prov, "requested": model}
    msg = {"content": _fix_mojibake(content)}
    if reason:
        msg["reasoning_content"] = _fix_mojibake(reason)
    if tcs:
        msg["tool_calls"] = [tcs[k] for k in sorted(tcs.keys())]
    _u = usage or {}
    _pt = int(_u.get("prompt_tokens") or 0)
    _ct = int(_u.get("completion_tokens") or 0)
    _cost = 0.0
    try:
        _cost = float(_cost_usd_for(_actual, _pt, _ct)[0] or 0.0)
    except Exception:
        pass
    _usage_out = {"prompt_tokens": _pt, "completion_tokens": _ct, "cost_usd": _cost}
    try:
        _u_opt = optional_cache_fields(_u)
        if _u_opt:
            _usage_out.update(_u_opt)
    except Exception:
        pass
    return {"ok": True, "message": msg, "via": _actual, "model": _actual,
            "provider": _prov, "requested": model,
            "finish_reason": (_finish[0] if "_finish" in dir() else ""),
            "usage": _usage_out}


def models_map_stream_once(harness, rm, model, messages, tools=None, tool_choice=None, timeout=65,
                            on_content=None, on_reason=None, temperature=None, seed=None):
    _route_trace.begin_request()
    try:
        return models_map_stream_once_impl(harness, rm, model, messages, tools=tools,
                                           tool_choice=tool_choice, timeout=timeout,
                                           on_content=on_content, on_reason=on_reason,
                                           temperature=temperature, seed=seed)
    finally:
        _route_trace.end_request(harness)
