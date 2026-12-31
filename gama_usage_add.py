"""Extracted from gama_harness (gama_usage_add); live harness context resolved at call time."""


def usage_add(harness, j, model=None):
    """USAGE_MODEL_FIX_V1 (2026-10-22): model is taken from the response OR from the call (never unknown)."""
    h = harness
    _REQ_USAGE = h._REQ_USAGE
    _REQ_USAGE_LOCK = h._REQ_USAGE_LOCK
    _REQ_USAGE_ORDER = h._REQ_USAGE_ORDER
    _USAGE = h._USAGE
    _USAGE_LOCK = h._USAGE_LOCK
    _budget_account = h._budget_account
    _cost_usd_for = h._cost_usd_for
    _data_root = h._data_root
    _llm_ctx_get = h._llm_ctx_get
    _model_actual_set = h._model_actual_set
    _model_canon = h._model_canon
    _token_ledger_record = h._token_ledger_record
    json = h.json
    os = h.os
    time = h.time
    try:
        u = (j or {}).get("usage") or {}
        # PREFIX_CACHE_TRACK_V1: DeepSeek prompt_cache_hit_tokens; CACHE_HIT_TOKENS_V1: svi provajderi
        _hit = int(u.get("prompt_cache_hit_tokens") or 0)
        _cached = int(u.get("cached_tokens") or 0)
        _det = u.get("prompt_tokens_details") or {}
        if not _cached and isinstance(_det, dict):
            _cached = int(_det.get("cached_tokens") or 0)
        _anth = int(u.get("cache_read_input_tokens") or 0)
        _hit = max(_hit, _cached, _anth)
        _pt = int(u.get("prompt_tokens") or 0)
        _ct = int(u.get("completion_tokens") or 0)
        _miss = int(u.get("prompt_cache_miss_tokens") or 0)
        if not _miss and _pt and _hit:
            _miss = max(0, _pt - _hit)
        # USAGE_PARITY_V1 (2026-12-04, Claude Code paritet): thinking + cache-creation tokeni
        try:
            _thinking = int(u.get("completion_tokens_details", {}).get("reasoning_tokens") or 0)
            _cache_create = int(u.get("cache_creation_input_tokens") or 0)
        except Exception:
            _thinking, _cache_create = 0, 0
        _model_raw = str((j or {}).get("model") or model or _llm_ctx_get("model") or "").strip()
        _model = _model_canon(_model_raw)  # MODEL_ID_CONSISTENCY_V1
        if _model_raw:
            _model_actual_set(_model_raw)
        _rid = str(_llm_ctx_get("request_id") or "")
        _sid = str(_llm_ctx_get("sid") or "")
        _src = str(_llm_ctx_get("source") or "api")
        _cost, _psrc = _cost_usd_for(_model, _pt, _ct)
        with _USAGE_LOCK:
            _USAGE["prompt"] += _pt
            _USAGE["completion"] += _ct
            _USAGE["calls"] += 1
            _USAGE["cache_hit"] += _hit
            _USAGE["cache_miss"] += _miss
            _USAGE["cache_hit_tokens"] += _hit
            _USAGE["thinking_tokens"] = int(_USAGE.get("thinking_tokens") or 0) + _thinking
            _USAGE["cache_create_tokens"] = int(_USAGE.get("cache_create_tokens") or 0) + _cache_create
            _USAGE["cost_usd"] = round(float(_USAGE.get("cost_usd") or 0.0) + _cost, 8)
        _budget_account(_pt, _ct, _model)
        if _rid:
            with _REQ_USAGE_LOCK:
                _r = _REQ_USAGE.get(_rid)
                if _r is None:
                    _r = {"prompt_tokens": 0, "completion_tokens": 0, "cache_hit_tokens": 0,
                          "cost_usd": 0.0, "llm_calls": 0, "models": {}}
                    _REQ_USAGE[_rid] = _r
                    try:
                        _REQ_USAGE_ORDER.append(_rid)
                        while len(_REQ_USAGE_ORDER) > 500:
                            _REQ_USAGE.pop(_REQ_USAGE_ORDER.popleft(), None)
                    except Exception:
                        pass
                _r["prompt_tokens"] += _pt
                _r["completion_tokens"] += _ct
                _r["cache_hit_tokens"] += _hit
                _r["cost_usd"] = round(float(_r["cost_usd"]) + _cost, 8)
                _r["llm_calls"] += 1
                _mk = _model or "unknown"
                _r["models"][_mk] = int(_r["models"].get(_mk) or 0) + 1
        try:
            _token_ledger_record(
                sid=(_llm_ctx_get("tl_sid") or _sid),
                engine=(_llm_ctx_get("tl_engine") or "llm"),
                tier=(_llm_ctx_get("tl_tier") or ""),
                route=(_llm_ctx_get("tl_route") or ""),
                tools_sent=int(_llm_ctx_get("tl_tools_n") or 0),
                schema_bytes=int(_llm_ctx_get("tl_schema_bytes") or 0),
                prompt_tokens=_pt, completion_tokens=_ct, model=_model,
                shortcircuit=0, cache_hit=1 if _hit > 0 else 0, cache_hit_tokens=_hit,
                phase=str(_llm_ctx_get("tl_phase") or ""))
        except Exception:
            pass
        if not _model or (_pt + _ct) <= 0:
            return
        _rec = {"ts": int(time.time()), "request_id": _rid, "sid": _sid,
                "model": _model, "prompt_tokens": _pt, "completion_tokens": _ct,
                "cache_hit_tokens": _hit, "cost_usd": round(_cost, 8), "source": _src,
                "price_src": _psrc, "cached_tokens": _cached,
                "prompt_cache_miss_tokens": _miss}
        if _model_raw and _model_raw != _model:
            _rec["model_actual"] = _model_raw  # keep the real backend id visible
        _td = os.path.join(_data_root(), "out")
        os.makedirs(_td, exist_ok=True)
        with open(os.path.join(_td, "usage.jsonl"), "a", encoding="utf-8") as _uf:
            _uf.write(json.dumps(_rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


