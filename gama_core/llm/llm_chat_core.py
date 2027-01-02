"""Extracted from gama_harness (_llm_chat_core) into gama_core.llm.llm_chat_core; live harness context resolved at call time."""
from gama_core.llm.cache_telemetry import optional_cache_fields
from gama_core.llm.context_overflow import is_overflow, recover
from gama_core.llm import route_trace as _route_trace


def _llm_chat_core_impl(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, temperature=None, seed=None):
    h = harness
    DEAD_UNTIL = h.DEAD_UNTIL
    PROVIDERS = h.PROVIDERS
    PROV_ALLOWED = h.PROV_ALLOWED
    PROV_FAST = h.PROV_FAST
    _CASCADE = h._CASCADE
    _CODE_PROSE_RE = h._CODE_PROSE_RE
    _CUR_SID_V = h._CUR_SID_V
    _EC_STATS = h._EC_STATS
    _EC_STATS_LOCK = h._EC_STATS_LOCK
    _FREE_RATE_ERR = h._FREE_RATE_ERR
    _FREE_SEM_WAIT = h._FREE_SEM_WAIT
    _LAST_LLM_ERR = h._LAST_LLM_ERR
    _PAY_NEED = h._PAY_NEED
    _PINNED_PROV = h._PINNED_PROV
    _budget_precheck = h._budget_precheck
    _collapse_system_messages = h._collapse_system_messages
    _cur_sid_now = h._cur_sid_now
    _effective_providers = h._effective_providers
    _external_profile = h._external_profile
    _fix_msg_encoding = h._fix_msg_encoding
    _free_llm_post = h._free_llm_post
    _free_model_id = h._free_model_id
    _free_sem_acquire = h._free_sem_acquire
    _free_sem_release = h._free_sem_release
    _get_cur_decision = h._get_cur_decision
    _is_bad_answer = h._is_bad_answer
    _llm_apply_effort = h._llm_apply_effort
    _llm_apply_opts = h._llm_apply_opts
    _llm_ctx_set_tl = h._llm_ctx_set_tl
    _llm_phase = h._llm_phase
    _llm_post = h._llm_post
    _local_tools_compact = h._local_tools_compact
    _model_override_get = h._model_override_get
    _native_usage_openai = h._native_usage_openai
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
    _resolve_provider_key = h._resolve_provider_key
    _token_ledger_record = h._token_ledger_record
    _trim_messages_for_local = h._trim_messages_for_local
    _usage_add = h._usage_add
    json = h.json
    log = h.log
    os = h.os
    requests = h.requests
    resolve_model = h.resolve_model
    time = h.time
    try:
        _llm_ctx_set_tl(phase=_llm_phase(messages))
    except Exception:
        pass
    # TOOL_RESULT_DEDUP_V1 (2026-11-15): ponovljeni tool rezultati -> referenca.
    try:
        import gama_tool_paging as _PGd
        messages, _dd = _PGd.dedup_messages(messages)
        if _dd.get("dedup"):
            log("TOOL_DEDUP: %d ponavljanja, ~%d tok ustupljeno" % (_dd["dedup"], _dd.get("tokens_saved_est", 0)))
    except Exception:
        pass
    # EXACT_CACHE_V1 (2026-11-14): identican prompt -> kesiran odgovor, 0 LLM tokena.
    _ec_key = None
    _bc_key = None
    try:
        if (not _external_profile()) and str(os.environ.get("GAMA_EXACT_CACHE", "1")).strip().lower() not in ("0", "false", "off", "no"):
            _t_eff = 0.2 if temperature is None else float(temperature)
            if _t_eff <= 0.2:
                import hashlib as _hl
                import gama_token_budget as _TB
                _blob = json.dumps(messages, ensure_ascii=False, sort_keys=True, default=str)
                _tool_sig = ""
                try:
                    if tools:
                        _tn = sorted(str((t.get("function") or {}).get("name") or "") for t in tools)
                        _tool_sig = _hl.sha256(",".join(_tn).encode("utf-8")).hexdigest()[:16]
                except Exception:
                    _tool_sig = ""
                # CACHE_SID_SCOPE_V1 (2026-11-25): cache must be bound to session — otherwise a response from someone else's
                _sid_ck = str(_CUR_SID_V.get() or "")
                _ec_key = _hl.sha256((_sid_ck + "|" + str(model or "") + "|" + _tool_sig + "|" + _blob).encode("utf-8")).hexdigest()
                try:
                    with _EC_STATS_LOCK:
                        _EC_STATS["lookups"] += 1
                except Exception:
                    pass
                _hit = _TB.get_cached(_ec_key)
                if _hit is None:
                    try:
                        if (not _external_profile()) and str(os.environ.get("GAMA_BYTE_CACHE", "0")).strip().lower() not in ("0", "false", "off", "no"):
                            import gama_byte_cache as _BC
                            _bc_key = _BC.byte_key(messages, tool_sig=_tool_sig)
                            _hit = _BC.alias_get(_bc_key, model=str(model or ""))
                    except Exception:
                        _hit = None
                if _hit is not None:
                    try:
                        with _EC_STATS_LOCK:
                            _EC_STATS["hits"] += 1
                    except Exception:
                        pass
                if _hit is not None:
                    try:
                        _token_ledger_record(sid=str(_CUR_SID_V.get() or ""), engine="exact_cache",
                                             tier="", route="cache", tools_sent=0, schema_bytes=0,
                                             prompt_tokens=0, completion_tokens=0, model=str(model or ""),
                                             shortcircuit=0, cache_hit=1)
                    except Exception:
                        pass
                    return {"ok": True, "message": _hit.get("message") or {},
                            "via": "exact-cache", "model": model or "", "cache_hit": True,
                            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "cost_usd": 0.0}}
    except Exception:
        _ec_key = None


    if not model:  # MODEL_OVERRIDE_V1 (2026-11-11): per-request override iz /chat
        try:
            model = _model_override_get()
        except Exception:
            pass
    # _TOOLS_DISABLE_ENV_V1 (2026-11-03): test/bench mode without tool calls (local vLLM parser workaround).
    _code_mode = False
    try:
        _v = str(os.environ.get("GAMA_TOOLS_DISABLE", "0")).strip().lower()
        _disable = _v in ("1", "true", "on", "yes", "all")
        if _v == "code":
            _last = ""
            for _m in reversed(messages or []):
                if isinstance(_m, dict) and str(_m.get("role")) == "user":
                    _last = str(_m.get("content") or "")
                    break
            _disable = bool(_re.search(r"code\s*mode|napi[sš]i\s+python|python\s+funkcij|funkciju\s+`?pdv|def\s+[a-z_]+\(|return\s+Decimal", _last, _re.I))
            _code_mode = bool(_disable and _v == "code")
        if _disable:
            tools = None
            tool_choice = None
            if _code_mode:
                _sys = ("CODE MODE: Ti si senior Python inzenjer. Vrati ISKLJUCIVO kompletan Python kod "
                        "(importi, funkcija, type hints, Decimal/ROUND_HALF_UP gdje treba) i nista drugo. "
                        "Bez objasnjenja, bez primjera poziva, bez rezultata.")
                messages = [{"role": "system", "content": _sys}] + [m for m in (messages or [])
                            if not (isinstance(m, dict) and str(m.get("role")) == "system")]
    except Exception:
        pass
    if requests is None:
        return {"ok": False, "err": "requests is not installed"}
    # HARD_DEADLINE_V1: one request deadline (default = timeout, optional env cap).
    _rt_t0 = time.time()
    _dl_s = float(timeout or 65)
    try:
        _hd_env = str(os.environ.get("GAMA_LLM_HARD_DEADLINE", "") or "").strip()
        if _hd_env:
            _hd_v = float(_hd_env)
            if _hd_v > 0:
                _dl_s = min(_dl_s, _hd_v) if _dl_s > 0 else _hd_v
    except Exception:
        pass
    if _dl_s <= 0:
        _dl_s = float(timeout or 65)
    _DL = _rt_t0 + _dl_s
    _rt_prev = [None]
    try:
        _bpc = _budget_precheck(messages, tools=tools, model=model,
                                sid=(_CUR_SID_V.get() or None))
        if _bpc:
            return _bpc
    except Exception:
        pass
    # TOKEN_PHASE_V1 (2026-11-15): faza i u stream putu.
    try:
        _llm_ctx_set_tl(phase=_llm_phase(messages))
    except Exception:
        pass
    # TOOL_RESULT_DEDUP_V1 (2026-11-15): i u stream putu.
    try:
        import gama_tool_paging as _PGs
        messages, _ds = _PGs.dedup_messages(messages)
        if _ds.get("dedup"):
            log("TOOL_DEDUP(stream): %d ponavljanja, ~%d tok" % (_ds["dedup"], _ds.get("tokens_saved_est", 0)))
    except Exception:
        pass
    # DEAD_STREAM_CACHE_REMOVED_V1 (2026-12-17, Claude triage2): kopiran STREAM_EXACT_CACHE_V1 blok
    # referenced a nonexistent `on_content` and returned cache without sid scope (cross-session leak risk);
    # the real sid-scoped EXACT_CACHE_V1 is above.
    # CACHE_PREFIX_STABLE_V1: stable provider-cache prefix on the sync path too (no-op without mid system blocks).
    try:
        _cpr_fn = getattr(harness, "_cache_prefix_reorder", None)
        if callable(_cpr_fn):
            messages = _cpr_fn(messages)
        else:
            from gama_core.parsers.cache_prefix_reorder import cache_prefix_reorder as _cpr_core
            messages = _cpr_core(harness, messages)
    except Exception:
        pass
    last = None
    _provs = _provider_list("llm")
    # NO_PROVIDERS_MODEL_V1: node without providers.json (nodec) must accept 'deepseek/<model>'
    try:
        if (not PROVIDERS) and model and "/" in str(model):
            _mid0 = str(model).split("/", 1)[1]
            if _mid0:
                _provs = [dict(p, model=_mid0) for p in _provs]
    except Exception:
        pass
    # NO_PROVIDERS_MODEL_V1: node without providers.json (nodec) must accept 'deepseek/<model>'
    try:
        if (not PROVIDERS) and model and "/" in str(model):
            _mid0 = str(model).split("/", 1)[1]
            if _mid0:
                _provs = [dict(p, model=_mid0) for p in _provs]
    except Exception:
        pass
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
    # MODELS_MAP_V1: proizvoljan 'provider/model' iz opencode configa
    if model and not _free_mid and "/" in str(model) and not any(str(p.get("model") or "") == str(model) for p in _provs):
        _rm = resolve_model(str(model))
        if _rm:
            try:
                _mm_eff, _mm_col = _collapse_system_messages(messages, base=_rm[0], name=str(model or ""), model=_rm[2])
                _body = {"model": _rm[2], "messages": _mm_eff}
                _llm_apply_opts(_body, temperature, seed, default_temp=0.2)  # LLM_OPTS_V1
                _llm_apply_effort(_body, _rm[0], _rm[2])
                if tools:
                    _body["tools"] = tools; _body["tool_choice"] = tool_choice or "auto"
                _h = {"Content-Type": "application/json"}
                if _rm[1]:
                    _h["Authorization"] = "Bearer " + _rm[1]
                if "opencode.ai" in str(_rm[0] or "").lower():
                    _h["x-opencode-session"] = str(_cur_sid_now() or "gama-harness")[:64] or "gama-harness"
                _mm_rem = _DL - time.time()
                _mm_p = str(model).split("/", 1)[0]
                if _mm_rem <= 0.05:
                    _route_trace.record_attempt(provider=_mm_p, model=_rm[2], ok=False,
                                                status=None, reason="deadline",
                                                latency_ms=0, fallback_from=_rt_prev[0],
                                                stage="models_map")
                    _rt_prev[0] = _mm_p
                    raise TimeoutError("deadline timeout (%ss) presjecen" % timeout)
                _mm_tmo = max(0.05, min(float(timeout or 65), _mm_rem))
                _mm_t = time.time()
                try:
                    _r = _llm_post(_rm[0] + "/chat/completions", _body, _h, _mm_tmo)
                except Exception as _mme:
                    _mst = None
                    try:
                        _mst = int(getattr(getattr(_mme, "response", None), "status_code", 0) or
                                   getattr(_mme, "status_code", 0) or 0) or None
                    except Exception:
                        _mst = None
                    _route_trace.record_attempt(provider=_mm_p, model=_rm[2], ok=False,
                                                status=_mst, reason=str(_mme),
                                                latency_ms=int((time.time() - _mm_t) * 1000),
                                                fallback_from=_rt_prev[0], stage="models_map")
                    _rt_prev[0] = _mm_p
                    raise
                _mcode = int(getattr(_r, "status_code", 200) or 200)
                _mrsn = ""
                if _mcode >= 400:
                    try:
                        _mrsn = "HTTP %s %s" % (_mcode, str(getattr(_r, "text", "") or "")[:200])
                    except Exception:
                        _mrsn = "HTTP %s" % _mcode
                _route_trace.record_attempt(provider=_mm_p, model=_rm[2], ok=(_mcode < 400),
                                            status=_mcode, reason=_mrsn,
                                            latency_ms=int((time.time() - _mm_t) * 1000),
                                            fallback_from=_rt_prev[0], stage="models_map")
                _rt_prev[0] = _mm_p
                _r.raise_for_status()
                _rj = _r.json() or {}
                _usage_add(_rj, model=_rm[2])  # USAGE_PER_CALL_V1
                _ch = _rj.get("choices") or []
                if _ch:
                    return {"ok": True, "message": _fix_msg_encoding(_ch[0].get("message") or {}),
                            "via": _rm[2], "model": _rm[2],
                            "provider": str(model).split("/", 1)[0],
                            "requested": str(model)}
                try:
                    _route_trace.mark_last_failure("no choices")
                except Exception:
                    pass
                return {"ok": False, "err": "models_map: no choices (%s)" % _rm[2],
                        "model": _rm[2], "provider": str(model).split("/", 1)[0],
                        "requested": str(model)}
            except Exception as _e:
                log("models_map call greska: %s" % str(_e)[:150], "error")
                # MODEL_OVERRIDE_STRICT_V1: izabrani model se NE zamjenjuje tiho defaultom.
                _paymm = bool(_re.search(r"(?i)(402|payment required|insufficient|quota|balance)", str(_e)))
                _netmm = bool(_re.search(
                    r"(?i)(ssl|eof|remotedisconnected|connection|max retries|timeout|timed out|reset|aborted|proxy|network|broken pipe|5\d\d)",
                    str(_e)))
                if not (_paymm or _netmm):
                    return {"ok": False, "err": "models_map: %s" % str(_e)[:160],
                            "model": _rm[2], "provider": str(model).split("/", 1)[0],
                            "requested": str(model)}
                try:
                    _PAY_NEED["ts"] = time.time()
                except Exception:
                    pass
                log("PAYFALLBACK_V1: models_map %s (%s) -> fallback na provajdere" % (
                    "402" if _paymm else "net", _rm[2][:40]), "warn")
                model = None
                vars(harness)["_PAYFALLBACK_DONE"] = False
    _provs = _effective_providers(_provs)  # PAY_SWITCH_V1
    try:
        import gama_provider_adapters as _PA
    except Exception:
        _PA = None
    _CASCADE["calls"] += 1
    _esc = 0
    # PROVIDER_RETRY_JITTER_V1: deterministic small jitter (env on by default), capped by deadline.
    def _rt_retry_max():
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
    def _rt_retry_delay(_base, _attempt, _left):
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
    def _rt_sleep(_sec):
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
    def _rt_post(url, body, headers, tmo, stage, provider, model):
        _t_att = time.time()
        try:
            _resp = _llm_post(url, body, headers, tmo)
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
    for _pi, p in enumerate(_provs):
        if _pi > 0:
            _esc += 1
        _pname = str(p.get("name") or "")
        _pmv = str(p.get("model") or "")
        _kind = "openai"
        _nat_fin = ""
        _nat_usage = None
        if _PA is not None:
            try:
                _kind = _PA.adapter_kind(p)
            except Exception:
                _kind = "openai"
        _isgw = any(x in str(p.get("base") or "") for x in (":4000", ":8084"))
        if _free_mid and str(p.get("name") or "").startswith("openrouter"):
            m = _free_mid
        else:
            m = (str(model) if (model and (_pmv == str(model) or _isgw)) else _pmv) or str(model or "") or "deepseek-flash"
        _dk = _prov_dk(p, m)
        _is_free_call = bool(_free_mid and _pname.startswith("openrouter"))
        _dead_rem = _prov_dead_remaining(p, m)
        if _dead_rem > 0:  # DEAD_PROV_SKIP_V1 (per key+model, legacy fallback)
            if _is_free_call:
                return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                        "retry_after": int(max(1, _dead_rem)),
                        "model": _free_mid, "provider": _pname}
            continue
        if _DL - time.time() <= 0.1:
            last = "deadline (%ss) presjecen" % timeout
            break
        _reserve = 12 * max(0, len(_provs) - _pi - 1)
        _slice = max(20, int((_DL - time.time()) - _reserve))  # PROV_SLICE_V3: don't divide one request budget into tiny slices
        base = str(p.get("base") or "").rstrip("/")
        key = _resolve_provider_key(p.get("key"))
        if not base:
            continue
        url = base + "/chat/completions"
        _is_local_p = _provider_name_or_base_is_local(base, _pname, m)
        _msgs_eff, _msgs_collapsed = _collapse_system_messages(messages, base=base, name=_pname, model=m)
        _tools_eff = _local_tools_compact(tools) if (_is_local_p and tools) else tools
        if _is_local_p:
            _msgs_eff = _trim_messages_for_local(_msgs_eff, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
        body = {"model": m, "messages": _msgs_eff}
        # OUTPUT_BUDGET_V1 (2026-11-14): ogranici output po tieru/engineu (READ 256, chat 512, kod 2048)
        try:
            import gama_token_budget as _TB
            _eng = "kod" if tools else "chat"
            try:
                _denv = _get_cur_decision()
                _tier = str((_denv or {}).get("tier") or "")
                _eng = str((_denv or {}).get("domain") or _eng)
            except Exception:
                _tier = ""
            _b = _TB.budget_for(_tier, _eng)
            body["max_tokens"] = int(_b.get("max_tokens") or os.environ.get("GAMA_MAX_TOKENS_OUT", "4096"))
            try:
                _px = " ".join(str(_m.get("content") or "") for _m in (messages or [])[-2:] if isinstance(_m, dict))
                _p_hit = bool(_CODE_PROSE_RE.search(_px)) or bool(_re.search(r"(?i)(\d{2,}\s*(rijeci|rije[cč]i|words))", _px))
                if _p_hit:
                    body["max_tokens"] = max(int(body["max_tokens"]), int(os.environ.get("GAMA_PROSE_MAX_TOKENS", "8000")))
                    body.pop("stop", None)
            except Exception:
                pass

            if _b.get("stop"):
                body["stop"] = list(_b["stop"])
            try:
                if tools or _profile_full():
                    body["max_tokens"] = max(int(body.get("max_tokens") or 0), int(os.environ.get("GAMA_FULL_MAX_TOKENS", "8192")))
                    body.pop("stop", None)
            except Exception:
                pass
        except Exception:
            pass
        if _is_local_p:
            try:
                body["max_tokens"] = min(int(body.get("max_tokens") or 1024), int(os.environ.get("GAMA_LOCAL_MAX_TOKENS", "1024")))
            except Exception:
                body["max_tokens"] = 1024
        _llm_apply_opts(body, temperature, seed,
                        default_temp=(0.1 if _tools_eff else 0.2))  # LLM_OPTS_V1 + TEMP_TOOLS_V1 default
        _llm_apply_effort(body, base, m)
        if _tools_eff:
            body["tools"] = _tools_eff
            body["tool_choice"] = tool_choice or "auto"
        try:
            _lc_clr0 = getattr(harness, "_LLM_CTX", None)
            if _lc_clr0 is not None and hasattr(_lc_clr0, "tl_cache_key"):
                _lc_clr0.tl_cache_key = ""
        except Exception:
            pass
        body = _prompt_cache_apply(body, base, m, _msgs_eff, _tools_eff)
        try:
            _pck_ctx = body.get("prompt_cache_key") if isinstance(body, dict) else None
            if _pck_ctx:
                _lc_ctx = getattr(harness, "_LLM_CTX", None)
                if _lc_ctx is not None:
                    _lc_ctx.tl_cache_key = str(_pck_ctx)
        except Exception:
            pass
        headers = {"Content-Type": "application/json"}
        if key and len(str(key)) >= 8 and str(key).strip().lower() not in ("none", "null", "vertex", "gemini", "ollama", "worker"):  # AUTH_SKIP_PLACEHOLDER_V1
            headers["Authorization"] = "Bearer " + key
        if "opencode.ai" in str(base or "").lower():
            headers["x-opencode-session"] = str(_cur_sid_now() or "gama-harness")[:64] or "gama-harness"
        if _kind != "openai" and _PA is not None:
            try:
                url, body, headers = _PA.build_request(
                    _kind, base, m, _msgs_eff, _tools_eff,
                    (tool_choice or "auto") if _tools_eff else None,
                    max_tokens=body.get("max_tokens"),
                    temperature=body.get("temperature"),
                    key=key, stream=False)
            except Exception as _ae:
                last = "native adapter build (%s): %s" % (m, str(_ae)[:100])
                continue
        _rem_main = _DL - time.time()
        if _rem_main <= 0.05:
            last = "deadline (%ss) presjecen" % timeout
            break
        _tmo = max(0.05, min(_slice, _rem_main))
        _ovf_max = 0
        try:
            if str(os.environ.get("GAMA_OVERFLOW_RETRY", "1")).strip().lower() not in ("0", "false", "off", "no"):
                _ovf_max = max(0, int(os.environ.get("GAMA_OVERFLOW_RETRIES", "2") or 2))
        except Exception:
            _ovf_max = 2
        _ovf_att = 0
        def _ovf_rebuild(_new_msgs):
            _me, _mc = _collapse_system_messages(_new_msgs, base=base, name=_pname, model=m)
            if _is_local_p:
                _me = _trim_messages_for_local(_me, max_chars=int(os.environ.get("GAMA_LOCAL_PROMPT_CHARS", "14000")))
            _bd = dict(body)
            _bd["messages"] = _me
            _bd = _prompt_cache_apply(_bd, base, m, _me, _tools_eff)
            _ur = url
            _hd = headers
            if _kind != "openai" and _PA is not None:
                try:
                    _ur, _bd, _hd = _PA.build_request(
                        _kind, base, m, _me, _tools_eff,
                        (tool_choice or "auto") if _tools_eff else None,
                        max_tokens=_bd.get("max_tokens"),
                        temperature=_bd.get("temperature"),
                        key=key, stream=False)
                except Exception:
                    pass
            return _me, _ur, _bd, _hd
        _rt_prov_lbl = _pname or base or "provider"
        try:
            if _is_free_call:  # FREE_STABILITY_V1: semafor + 2 retry na 429/503/engine_error
                if not _free_sem_acquire(_FREE_SEM_WAIT):
                    return {"ok": False, "err": _FREE_RATE_ERR, "free": True,
                            "retry_after": 60, "model": m, "provider": p.get("name")}
                _t_fr = time.time()
                try:
                    try:
                        _fr = _free_llm_post(url, body, headers, _tmo)
                    except Exception as _fe:
                        _st_f = None
                        try:
                            _st_f = int(getattr(getattr(_fe, "response", None), "status_code", 0) or
                                        getattr(_fe, "status_code", 0) or 0) or None
                        except Exception:
                            _st_f = None
                        _route_trace.record_attempt(provider=_rt_prov_lbl, model=m, ok=False,
                                                    status=_st_f, reason=str(_fe),
                                                    latency_ms=int((time.time() - _t_fr) * 1000),
                                                    fallback_from=_rt_prev[0], stage="free")
                        _rt_prev[0] = _rt_prov_lbl
                        try:
                            setattr(_fe, "_gama_rt_recorded", True)
                        except Exception:
                            pass
                        raise
                finally:
                    _free_sem_release()
                if _fr.get("err"):
                    _route_trace.record_attempt(provider=_rt_prov_lbl, model=m, ok=False,
                                                status=_fr.get("code"), reason=str(_fr.get("err") or ""),
                                                latency_ms=int((time.time() - _t_fr) * 1000),
                                                fallback_from=_rt_prev[0], stage="free")
                    _rt_prev[0] = _rt_prov_lbl
                    last = _fr["err"]
                    DEAD_UNTIL[_dk] = time.time() + int(_fr.get("retry_after") or 60)
                    # FREE_STABILITY_V1: svi free provajderi dijele isti OpenRouter limit ->
                    return {"ok": False, "err": _fr["err"], "free": True,
                            "retry_after": int(_fr.get("retry_after") or 60),
                            "model": m, "provider": p.get("name")}
                r = _fr["resp"]
                _fcode = int(getattr(r, "status_code", 200) or 200)
                _frsn = ""
                if _fcode >= 400:
                    try:
                        _frsn = "HTTP %s %s" % (_fcode, str(getattr(r, "text", "") or "")[:200])
                    except Exception:
                        _frsn = "HTTP %s" % _fcode
                _route_trace.record_attempt(provider=_rt_prov_lbl, model=m, ok=(_fcode < 400),
                                            status=_fcode, reason=_frsn,
                                            latency_ms=int((time.time() - _t_fr) * 1000),
                                            fallback_from=_rt_prev[0], stage="free")
                _rt_prev[0] = _rt_prov_lbl
                try:
                    setattr(r, "_gama_rt_recorded", True)
                except Exception:
                    pass
                _jj = _fr.get("json") or {}
                r.raise_for_status()
            else:
                r = _rt_post(url, body, headers, _tmo, "provider", _rt_prov_lbl, m)
                _paid_att_s = 0
                _rtm_s = _rt_retry_max()
                while True:
                    _code_s = int(getattr(r, "status_code", 200) or 200)
                    if _code_s >= 400 and _ovf_att < _ovf_max:
                        try:
                            _txt_s = str(getattr(r, "text", "") or "")
                        except Exception:
                            _txt_s = ""
                        if is_overflow(_txt_s, _code_s):
                            try:
                                r.close()
                            except Exception:
                                pass
                            _nm_s, _oi_s = recover(messages, model=m, level=_ovf_att + 1)
                            if _oi_s.get("changed"):
                                messages = _nm_s
                                _ovf_att += 1
                                try:
                                    log("CONTEXT_OVERFLOW_RETRY_V1 level=%s chars=%s->%s" % (
                                        _oi_s.get("level"), _oi_s.get("chars_before"),
                                        _oi_s.get("chars_after")), "warn")
                                except Exception:
                                    pass
                                _msgs_eff, url, body, headers = _ovf_rebuild(messages)
                                try:
                                    _pck2 = body.get("prompt_cache_key") if isinstance(body, dict) else None
                                    if _pck2:
                                        _lc2 = getattr(harness, "_LLM_CTX", None)
                                        if _lc2 is not None:
                                            _lc2.tl_cache_key = str(_pck2)
                                except Exception:
                                    pass
                                if _DL - time.time() <= 0.1:
                                    last = "deadline (%ss) presjecen" % timeout
                                    break
                                _tmo = max(0.05, min(_slice, _DL - time.time()))
                                r = _rt_post(url, body, headers, _tmo, "overflow",
                                             _rt_prov_lbl, m)
                                continue
                    if ((not _is_local_p) and _prov_retryable_status(_code_s)
                            and _paid_att_s < _rtm_s):
                        _dly_s = _prov_backoff_delay(r, _paid_att_s)
                        _left_s = _DL - time.time() - 0.1
                        if _left_s > 0.1:
                            try: r.close()
                            except Exception: pass
                            _slp_s = max(0.05, _rt_retry_delay(_dly_s, _paid_att_s, _left_s))
                            try:
                                log("PROV_RETRY_V1: %s HTTP %s -> retry %.2fs attempt=%d/%d" % (
                                    str(url)[:70], _code_s, _slp_s, _paid_att_s + 1,
                                    max(1, _rtm_s)), "warn")
                            except Exception: pass
                            _rt_sleep(_slp_s)
                            _paid_att_s += 1
                            if _DL - time.time() <= 0.1:
                                last = "deadline (%ss) presjecen" % timeout
                                break
                            _tmo = max(0.05, min(_slice, _DL - time.time()))
                            r = _rt_post(url, body, headers, _tmo, "retry",
                                         _rt_prov_lbl, m)
                            continue
                    break
                r.raise_for_status()
                _jj = r.json() or {}
            _res_cache_opt = {}
            if _kind != "openai" and _PA is not None:
                try:
                    _nmsg, _u_nat, _nat_fin = _PA.parse_response(_kind, _jj)
                except Exception as _pe:
                    try:
                        _route_trace.mark_last_failure("native parse: %s" % str(_pe)[:100])
                    except Exception:
                        pass
                    last = "native parse (%s): %s" % (m, str(_pe)[:80])
                    continue
                _nat_usage = _native_usage_openai(_u_nat)
                try:
                    if isinstance(_nat_usage, dict):
                        _nat_opt = optional_cache_fields(_u_nat if isinstance(_u_nat, dict) else _nat_usage)
                        if _nat_opt:
                            _nat_usage = dict(_nat_usage, **_nat_opt)
                except Exception:
                    pass
                try:
                    _usage_add({"usage": _nat_usage, "model": m}, model=m)
                except Exception:
                    pass
                _msg = _fix_msg_encoding(_nmsg or {})
                if not _msg.get("tool_calls") and _is_bad_answer(_msg.get("content")):
                    try:
                        _route_trace.mark_last_failure("sentinel/empty answer")
                    except Exception:
                        pass
                    last = "sentinel/prazno (%s): %s" % (m, str(_msg.get("content") or "")[:60])
                    continue
            else:
                choices = _jj.get("choices") or []
                _usage_add(_jj, model=m)
                try:
                    _res_cache_opt = optional_cache_fields((_jj or {}).get("usage") or {})
                except Exception:
                    _res_cache_opt = {}
                if not choices:
                    try:
                        _route_trace.mark_last_failure("no choices")
                    except Exception:
                        pass
                    last = "no choices (%s)" % m
                    continue
                _msg = _fix_msg_encoding(choices[0].get("message") or {})
                if not _msg.get("tool_calls") and _is_bad_answer(_msg.get("content")):
                    try:
                        _route_trace.mark_last_failure("sentinel/empty answer")
                    except Exception:
                        pass
                    last = "sentinel/prazno (%s): %s" % (m, str(_msg.get("content") or "")[:60])
                    continue
            if _esc:
                _CASCADE["escalations"] += 1
                log("CASCADE_METRIC_V1: escalations=%d (prvi izbor pao) -> %s" % (_esc, m))
            if _pi > 0:
                try: log("PROV_FALLBACK_V1: PRIMARNI PAO -> %s (idx %d)" % (str(p.get("name")), _pi), "error")
                except Exception: pass
            DEAD_UNTIL.pop(_dk, None)
            _res = {"ok": True, "message": _msg, "via": m, "provider": p.get("name")}
            if _kind != "openai":
                try:
                    if _nat_fin:
                        _res["finish_reason"] = _nat_fin
                    if _nat_usage:
                        _res["usage"] = _nat_usage
                except Exception:
                    pass
            elif _res_cache_opt:
                try:
                    _u_res = (_jj or {}).get("usage") or {}
                    _ru = {"prompt_tokens": int(_u_res.get("prompt_tokens") or 0),
                           "completion_tokens": int(_u_res.get("completion_tokens") or 0)}
                    _ru.update(_res_cache_opt)
                    _res["usage"] = _ru
                except Exception:
                    pass
            try:
                if _ec_key and not _msg.get("tool_calls"):
                    import gama_token_budget as _TB2
                    _TB2.put_cached(_ec_key, {"message": _msg, "model": m})
                    if _bc_key:
                        try:
                            import gama_byte_cache as _BC2
                            _BC2.alias_put(_ec_key, _bc_key, origin_model=str(m or ""))
                        except Exception:
                            pass
            except Exception:
                pass
            if _free_mid:
                _u = _jj.get("usage") or {}
                _fu = {"prompt_tokens": int(_u.get("prompt_tokens") or 0),
                       "completion_tokens": int(_u.get("completion_tokens") or 0),
                       "cost_usd": 0.0}
                try:
                    _fu_opt = optional_cache_fields(_u)
                    if _fu_opt:
                        _fu.update(_fu_opt)
                except Exception:
                    pass
                _res.update({"model": m, "free": True, "usage": _fu})
            return _res
        except Exception as e:
            _rb = ""
            try:
                _rb = " | " + (getattr(e, "response", None).text or "")[:400]
            except Exception:
                _rb = ""
            # CONTEXT_OVERFLOW_V1: generic recovery before local-provider fallback.
            try:
                _resp_e = getattr(e, "response", None)
                _st_e = 0
                try:
                    _st_e = int(getattr(_resp_e, "status_code", 0) or getattr(e, "status_code", 0) or 0)
                except Exception:
                    _st_e = 0
                try:
                    _rt_seen = bool(getattr(e, "_gama_rt_recorded", False))
                    if not _rt_seen and _resp_e is not None:
                        _rt_seen = bool(getattr(_resp_e, "_gama_rt_recorded", False))
                    if not _rt_seen:
                        _route_trace.record_attempt(provider=_rt_prov_lbl, model=m, ok=False,
                                                    status=(_st_e or None), reason=str(e) + _rb,
                                                    latency_ms=0, fallback_from=_rt_prev[0],
                                                    stage="provider_exc")
                        _rt_prev[0] = _rt_prov_lbl
                except Exception:
                    pass
                _txt_e = str(getattr(_resp_e, "text", "") or "") + " " + _rb
                if (_DL - time.time() > 0.1) and _ovf_att < _ovf_max and is_overflow(_txt_e, _st_e or None):
                    _nm_e, _oi_e = recover(messages, model=m, level=_ovf_att + 1)
                    if _oi_e.get("changed"):
                        messages = _nm_e
                        _ovf_att += 1
                        try:
                            log("CONTEXT_OVERFLOW_RETRY_V1 level=%s chars=%s->%s" % (
                                _oi_e.get("level"), _oi_e.get("chars_before"),
                                _oi_e.get("chars_after")), "warn")
                        except Exception:
                            pass
                        _msgs_eff2, _url2, _body2, _hdr2 = _ovf_rebuild(messages)
                        _tmo2 = max(0.05, min(_slice, _DL - time.time()))
                        _r_oe = _rt_post(_url2, _body2, _hdr2, _tmo2, "overflow_recover",
                                         _rt_prov_lbl, m)
                        _r_oe.raise_for_status()
                        _jj_oe = _r_oe.json() or {}
                        _msg_oe = None
                        if _kind != "openai" and _PA is not None:
                            _nmsg_oe, _u_oe, _nf_oe = _PA.parse_response(_kind, _jj_oe)
                            try:
                                _usage_add({"usage": _native_usage_openai(_u_oe), "model": m}, model=m)
                            except Exception:
                                pass
                            _msg_oe = _fix_msg_encoding(_nmsg_oe or {})
                        else:
                            _ch_oe = _jj_oe.get("choices") or []
                            if _ch_oe:
                                _usage_add(_jj_oe, model=m)
                                _msg_oe = _fix_msg_encoding(_ch_oe[0].get("message") or {})
                        if _msg_oe:
                            DEAD_UNTIL.pop(_dk, None)
                            return {"ok": True, "message": _msg_oe, "via": m,
                                    "provider": p.get("name")}
            except Exception:
                pass
            try:
                if _is_local_p and body.get("tools"):
                    _low_e = (str(e) + " " + _rb).lower()
                    if any(k in _low_e for k in ("context", "token", "too long", "maximum", "exceed", "n_ctx",
                                                 "tools", "tool", "function", "stream_options", "template",
                                                 "jinja", "system message", "400", "500", "413")):
                        _b2 = dict(body)
                        for _k2 in ("tools", "tool_choice", "stream_options"):
                            _b2.pop(_k2, None)
                        _b2["messages"] = _trim_messages_for_local(
                            _collapse_system_messages(messages, base=base, name=_pname, model=m)[0],
                            max_chars=int(os.environ.get("GAMA_LOCAL_RETRY_CHARS", "5000")))
                        _b2["max_tokens"] = min(int(_b2.get("max_tokens") or 512),
                                                int(os.environ.get("GAMA_LOCAL_RETRY_MAX_TOKENS", "512")))
                        if _DL - time.time() <= 0.1:
                            raise TimeoutError("deadline (%ss) presjecen" % timeout)
                        _tmo3 = max(0.05, min(_slice, _DL - time.time()))
                        _r3 = _rt_post(url, _b2, headers, _tmo3, "local_compact",
                                       _rt_prov_lbl, m)
                        _r3.raise_for_status()
                        _jj3 = _r3.json() or {}
                        _ch3 = _jj3.get("choices") or []
                        if _ch3:
                            _msg3 = _fix_msg_encoding(_ch3[0].get("message") or {})
                            _usage_add(_jj3, model=m)
                            DEAD_UNTIL.pop(_dk, None)
                            log("LOCAL_COMPACT_RETRY_V1: %s ok without tools/trimmed context" % str(m)[:50])
                            return {"ok": True, "message": _msg3, "via": m, "provider": p.get("name"), "local_compact": True}
            except Exception:
                pass
            _prov_cooldown(_dk, exc=e)  # DEAD_PROV_MARK_V2: 401/403/404 600s; 429/5xx/timeout 120s (Retry-After cap 120)
            last = "%s: %s%s" % (m, str(e)[:120], _rb)
            try:
                _LAST_LLM_ERR["ts"] = time.time(); _LAST_LLM_ERR["msg"] = last
            except Exception:
                pass
            try:
                _pay = bool(_re.search(r"(?i)(402|payment required|insufficient|quota|balance)", str(e) + " " + _rb))
                if _pay and not vars(harness).get("_PAYFALLBACK_DONE"):
                    _pf = [x.strip() for x in str(os.environ.get("GAMA_PAYFALLBACK", "deepseek-pro,deepseek")).split(",") if x.strip()]
                    _alts = []
                    for _pp in _provider_list("llm"):
                        _nm = str(_pp.get("name") or "")
                        if _pp in _provs or _pp.get("base") in [q.get("base") for q in _provs]:
                            continue
                        if any(_nm.lower().startswith(x) for x in _pf) and _resolve_provider_key(_pp.get("key")):
                            _alts.append(_pp)
                    if _alts:
                        vars(harness)["_PAYFALLBACK_DONE"] = True
                        _provs.extend(_alts[:2])
                        log("PAYFALLBACK_V1: 402 na %s -> dodajem %s" % (
                            _pname, ",".join(str(x.get("name")) for x in _alts[:2])), "warn")
            except Exception:
                pass
    if not last:
        try:
            if time.time() - float(_LAST_LLM_ERR.get("ts") or 0) < 300:
                last = str(_LAST_LLM_ERR.get("msg") or "")
        except Exception:
            pass
    return {"ok": False, "err": "LLM error: %s" % (last or "no provider available")}


def _llm_chat_core(harness, messages, tools=None, tool_choice=None, model=None, timeout=65, temperature=None, seed=None):
    _route_trace.begin_request()
    try:
        return _llm_chat_core_impl(harness, messages, tools=tools, tool_choice=tool_choice,
                                   model=model, timeout=timeout, temperature=temperature, seed=seed)
    finally:
        _route_trace.end_request(harness)
