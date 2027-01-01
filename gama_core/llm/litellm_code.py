"""Extracted from gama_harness (gama_litellm_code); live harness context resolved at call time."""


def litellm_code(harness, text, timeout=12.0, max_tokens=1200, max_prompt_chars=4000):
    """FAST_CODE_LITELLM_V1: ONE direct LiteLLM call (default deepseek, GAMA_FAST_CODE_MODEL),
    hard deadline timeout. FAST_CODE_ONE_CALL_V1 (2026-10-21): default is 'deepseek' (works, no 400);
    retry on 'deepseek' exists ONLY if the first model returns 400 due to the model -> normal operation = 1 call."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _budget_precheck = h._budget_precheck
    _litellm_master_key = h._litellm_master_key
    _strip_code_fence = h._strip_code_fence
    _usage_add = h._usage_add
    json = h.json
    log = h.log
    os = h.os
    requests = h.requests
    time = h.time
    _t0 = time.time()
    _dl = _t0 + max(2.0, float(timeout))
    _url = str(os.environ.get("GAMA_FAST_CODE_URL") or "http://127.0.0.1:4000/v1/chat/completions")
    _key = _litellm_master_key()
    if not _key:
        return {"ok": False, "err": "no litellm key"}
    _prompt = "Vrati SAMO kod bez objašnjenja. Zadatak: %s" % str(text or "")[:int(max_prompt_chars or 4000)]
    _models = []
    for _m in ((os.environ.get("GAMA_FAST_CODE_MODEL") or "deepseek-flash"),):
        if _m and _m not in _models:
            _models.append(_m)
    _last = ""
    _tries = 0
    _i = 0
    while _i < len(_models):
        _model = _models[_i]
        _i += 1
        _tries += 1
        _rem = _dl - time.time()
        if _rem < 1.5:
            break
        _bpc = _budget_precheck([{"role": "user", "content": _prompt}], model=_model,
                                sid=(_CUR_SID_V.get() or None), max_out=int(max_tokens or 1200))  # BUDGET_PRECHECK_V1
        if _bpc:
            return _bpc
        _body = {"model": _model, "messages": [{"role": "user", "content": _prompt}],
                 "temperature": 0, "max_tokens": int(max_tokens or 1200), "stream": False}  # FAST_CODE_MAXTOK_V1
        try:
            if requests is not None:
                _r = requests.post(_url, json=_body, timeout=(3, _rem),
                                   headers={"Authorization": "Bearer %s" % _key,
                                            "Content-Type": "application/json"})
                _code, _txt = _r.status_code, _r.text
            else:
                import urllib.request as _ur
                _rq = _ur.Request(_url, data=json.dumps(_body).encode("utf-8"),
                                  headers={"Authorization": "Bearer %s" % _key,
                                           "Content-Type": "application/json"})
                with _ur.urlopen(_rq, timeout=_rem) as _rr:
                    _code, _txt = _rr.status, _rr.read().decode("utf-8", "replace")
        except Exception as _e:
            _last = "http: %s" % str(_e)[:120]
            continue
        if _code != 200:
            _last = "http %s: %s" % (_code, str(_txt)[:160])
            _low = str(_txt or "").lower()
            _known = [str(x).lower() for x in _models]
            if (_code == 400 and _model.lower() != "deepseek-flash" and "deepseek-flash" not in _known
                    and ("model" in _low or "not found" in _low or "does not exist" in _low)):
                _models.append("deepseek-flash")
            continue
        try:
            _j = json.loads(_txt)
            _usage_add(_j, model=_model)  # CACHE_HIT_TOKENS_V1
            _c = ((_j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        except Exception as _e:
            _last = "json: %s" % str(_e)[:120]
            continue
        _c = _strip_code_fence(_c)
        if _c:
            _ms = int((time.time() - _t0) * 1000)
            try:
                log("LLM_CALL fast_code model=%s ms=%d try=%d" % (_model, _ms, _tries))
            except Exception:
                pass
            return {"ok": True, "code": _c[:6000], "model": _model, "ms": _ms,
                    "llm_calls": _tries}
        _last = "prazan odgovor"
    return {"ok": False, "err": _last or "litellm timeout", "ms": int((time.time() - _t0) * 1000),
            "llm_calls": _tries}


