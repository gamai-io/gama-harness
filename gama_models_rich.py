"""Extracted from gama_harness (gama_models_rich); live harness context resolved at call time."""


def models_rich(harness):
    """GET /models/rich: {id, provider, context, reasoning[]} iz gama_models; fallback /models."""
    h = harness
    PROVIDERS = h.PROVIDERS
    _MODELS_RICH_CACHE = h._MODELS_RICH_CACHE
    _context_window = h._context_window
    _infer_reasoning_levels = h._infer_reasoning_levels
    _model_denied = h._model_denied
    _models_with_health = h._models_with_health
    list_models = h.list_models
    os = h.os
    time = h.time
    try:
        _ttl = float(os.environ.get("GAMA_MODELS_RICH_TTL", "600"))
    except Exception:
        _ttl = 600.0
    _now = time.time()
    _c = _MODELS_RICH_CACHE
    if isinstance(_c.get("data"), dict) and _ttl > 0 and (_now - float(_c.get("t") or 0)) < _ttl:
        _d = _c["data"]
        return {"ok": _d.get("ok"), "count": _d.get("count"),
                "models": _models_with_health(_d.get("models") or []), "err": _d.get("err")}
    _out = []
    _err = ""
    try:
        import gama_models as _gm
        _res = _gm.catalog(cache_s=3600)
        if isinstance(_res, dict) and _res.get("ok"):
            for _m in (_res.get("models") or []):
                if not isinstance(_m, dict):
                    continue
                _ctx = _m.get("ctx") or _m.get("context") or _m.get("context_window") or 0
                try:
                    _ctx = int(_ctx or 0)
                except Exception:
                    _ctx = 0
                _rl = list(_m.get("reasoning") or [])
                if not _rl:
                    _rl = _infer_reasoning_levels(_m.get("id"))
                _out.append({"id": _m.get("id"), "provider": _m.get("provider"),
                             "context": _ctx, "reasoning": _rl})
        else:
            _err = str((_res or {}).get("err") or "")[:200]
    except Exception as _e:
        _err = str(_e)[:200]
    try:
        _ids_seen = {str(m.get("id") or "") for m in _out if isinstance(m, dict)}
        for _p in (PROVIDERS or []):
            _pm = str((_p or {}).get("model") or "")
            _pn = str((_p or {}).get("name") or "provider")
            if _pm and _pm not in _ids_seen:
                _out.insert(0, {"id": _pm, "provider": _pn,
                                "context": _context_window(_pm), "reasoning": _infer_reasoning_levels(_pm)})
                _ids_seen.add(_pm)
    except Exception:
        pass
    if not _out:
        try:
            _lm = list_models()
            for _m in (_lm.get("models") or []):
                _mid = str(_m.get("id") or "")
                _out.append({"id": _mid,
                             "provider": _m.get("provider") or _mid.split("/", 1)[0],
                             "context": _context_window(_mid), "reasoning": _infer_reasoning_levels(_mid)})
        except Exception:
            pass
    try:
        _out = [m for m in _out if not _model_denied((m or {}).get("id"))]
    except Exception:
        pass
    _res_final = {"ok": bool(_out), "count": len(_out), "models": _out, "err": _err or None}
    try:
        if _out:
            _MODELS_RICH_CACHE["t"] = _now
            _MODELS_RICH_CACHE["data"] = _res_final
    except Exception:
        pass
    return {"ok": _res_final.get("ok"), "count": _res_final.get("count"),
            "models": _models_with_health(_out), "err": _res_final.get("err")}


