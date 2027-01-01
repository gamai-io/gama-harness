"""Extracted from gama_harness (_ponuda_hist_put) into gama_core.business.ponuda_hist_put; live harness context resolved at call time."""


def _ponuda_hist_put(harness, sid, rec):
    h = harness
    _PONUDA_HIST = h._PONUDA_HIST
    _PONUDA_HIST_LOCK = h._PONUDA_HIST_LOCK
    _ponuda_hist_file = h._ponuda_hist_file
    _ponuda_hist_key = h._ponuda_hist_key
    _ponuda_hist_load = h._ponuda_hist_load
    _ponuda_hist_slim = h._ponuda_hist_slim
    json = h.json
    try:
        _ponuda_hist_load()
        _sl = _ponuda_hist_slim(sid, rec or {})
        if not (_sl.get("num") or _sl.get("sha256") or _sl.get("pdf")):
            return None
        _k = _ponuda_hist_key(_sl)
        with _PONUDA_HIST_LOCK:
            _PONUDA_HIST[:] = [x for x in _PONUDA_HIST if _ponuda_hist_key(x) != _k]
            _PONUDA_HIST.append(_sl)
            del _PONUDA_HIST[:-300]
            try:
                with open(_ponuda_hist_file(), "w", encoding="utf-8") as _f:
                    json.dump(_PONUDA_HIST, _f, ensure_ascii=False)
            except Exception:
                pass
    except Exception:
        pass
    return None

