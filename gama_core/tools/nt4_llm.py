"""Extracted from gama_harness (gama_nt4_llm); live harness context resolved at call time."""


def nt4_llm(harness, prompt, max_tokens=1500, timeout=45.0):
    """NATIVE_TOOLS_4_V1: single LiteLLM call (deepseek alias first), no shell=True."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _budget_precheck = h._budget_precheck
    _litellm_master_key = h._litellm_master_key
    json = h.json
    os = h.os
    requests = h.requests
    time = h.time
    _t0 = time.time()
    _dl = _t0 + max(5.0, float(timeout))
    if requests is None:
        return {"ok": False, "err": "requests is not installed", "ms": 0}
    _url = str(os.environ.get("GAMA_LLM_URL") or "http://127.0.0.1:4000/v1/chat/completions")
    _key = _litellm_master_key()
    if not _key:
        return {"ok": False, "err": "no litellm key", "ms": 0}
    _last = ""
    for _model in ("deepseek-flash",):
        _rem = _dl - time.time()
        if _rem < 2.0:
            break
        _bpc = _budget_precheck([{"role": "user", "content": prompt}], model=_model,
                                sid=(_CUR_SID_V.get() or None), max_out=int(max_tokens))  # BUDGET_PRECHECK_V1
        if _bpc:
            return _bpc
        _body = {"model": _model, "messages": [{"role": "user", "content": prompt}],
                 "temperature": 0.0, "max_tokens": int(max_tokens), "stream": False}
        try:
            _r = requests.post(_url, json=_body, timeout=(3, _rem),
                               headers={"Authorization": "Bearer %s" % _key,
                                        "Content-Type": "application/json"})
            _code, _txt = _r.status_code, _r.text
        except Exception as _e:
            _last = "http: %s" % str(_e)[:140]
            continue
        if _code != 200:
            _last = "http %s: %s" % (_code, str(_txt)[:160])
            continue
        try:
            _j = json.loads(_txt)
            _c = ((_j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        except Exception as _e:
            _last = "json: %s" % str(_e)[:140]
            continue
        _c = str(_c).strip()
        if _c:
            return {"ok": True, "text": _c[:40000], "model": _model,
                    "ms": int((time.time() - _t0) * 1000)}
        _last = "prazan odgovor"
    return {"ok": False, "err": _last or "llm nije odgovorio", "ms": int((time.time() - _t0) * 1000)}


