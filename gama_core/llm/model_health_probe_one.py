"""Extracted from gama_harness (_model_health_probe_one) into gama_core.llm.model_health_probe_one; live harness context resolved at call time."""


def _model_health_probe_one(harness, item):
    h = harness
    _model_health_cache_set = h._model_health_cache_set
    _model_health_probe_allowed = h._model_health_probe_allowed
    _model_health_provider = h._model_health_provider
    requests = h.requests
    time = h.time
    _mid = str((item or {}).get("id") or "")
    _pname = str((item or {}).get("provider") or "")
    if not _mid or not _pname:
        return None
    _prov = _model_health_provider(_pname, _mid)
    if not _prov or not _prov.get("base"):
        return None
    if not _model_health_probe_allowed(_pname, _prov):
        return None
    _url = _prov["base"] + "/models"
    _h = {}
    if _prov.get("key"):
        _h["Authorization"] = "Bearer " + str(_prov.get("key"))
    _t0 = time.time()
    try:
        _r = requests.get(_url, headers=_h, timeout=5)
        _ms = int((time.time() - _t0) * 1000)
        _code = int(getattr(_r, "status_code", 0) or 0)
        if 200 <= _code < 300:
            _model_health_cache_set(_mid, "ok", _ms)
        else:
            _model_health_cache_set(_mid, "error", _ms, "HTTP %s" % _code)
        return _mid
    except Exception as _e:
        _ms = int((time.time() - _t0) * 1000)
        _model_health_cache_set(_mid, "error", _ms, str(_e)[:160])
        return _mid

