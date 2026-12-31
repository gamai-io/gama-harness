"""Extracted from gama_harness (gama_nt_llm); live harness context resolved at call time."""


def nt_llm(harness, prompt, timeout=45.0, max_tokens=900, temperature=0.2):
    """NATIVE_TOOLS_2_V1: single LLM call via LiteLLM (deepseek-chat -> deepseek fallback)."""
    h = harness
    _litellm_master_key = h._litellm_master_key
    json = h.json
    os = h.os
    requests = h.requests
    time = h.time
    _t0 = time.time()
    _dl = _t0 + max(3.0, float(timeout))
    _url = str(os.environ.get("GAMA_LLM_URL") or "http://127.0.0.1:4000/v1/chat/completions")
    _key = _litellm_master_key()
    if not _key:
        return {"ok": False, "err": "no litellm key"}
    _models = []
    for _m in ((os.environ.get("GAMA_SUMMARY_MODEL") or "deepseek-flash"),):
        if _m and _m not in _models:
            _models.append(_m)
    _last = ""
    for _model in _models:
        _rem = _dl - time.time()
        if _rem < 2.0:
            break
        _body = {"model": _model, "messages": [{"role": "user", "content": prompt}],
                 "temperature": float(temperature), "max_tokens": int(max_tokens), "stream": False}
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
            continue
        try:
            _j = json.loads(_txt)
            _c = ((_j.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        except Exception as _e:
            _last = "json: %s" % str(_e)[:120]
            continue
        _c = str(_c).strip()
        if _c:
            return {"ok": True, "text": _c[:20000], "model": _model,
                    "ms": int((time.time() - _t0) * 1000)}
        _last = "prazan odgovor"
    return {"ok": False, "err": _last or "llm timeout", "ms": int((time.time() - _t0) * 1000)}


