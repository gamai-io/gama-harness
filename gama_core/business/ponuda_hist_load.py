"""Extracted from gama_harness (_ponuda_hist_load) into gama_core.business.ponuda_hist_load; live harness context resolved at call time."""


def _ponuda_hist_load(harness):
    h = harness
    WORKDIR = h.WORKDIR
    _PONUDA_HIST = h._PONUDA_HIST
    _PONUDA_HIST_LOADED = h._PONUDA_HIST_LOADED
    _PONUDA_HIST_LOCK = h._PONUDA_HIST_LOCK
    _ponuda_hist_file = h._ponuda_hist_file
    _ponuda_hist_key = h._ponuda_hist_key
    _ponuda_hist_slim = h._ponuda_hist_slim
    json = h.json
    os = h.os
    with _PONUDA_HIST_LOCK:
        if _PONUDA_HIST_LOADED[0]:
            return
        _PONUDA_HIST_LOADED[0] = True
        _seen = set()
        _srcs = []
        try:
            with open(_ponuda_hist_file(), encoding="utf-8") as _f:
                _srcs.extend([x for x in (json.load(_f) or []) if isinstance(x, dict)])
        except Exception:
            pass
        try:
            with open(os.path.join(WORKDIR, "_ponuda_last.json"), encoding="utf-8") as _f:
                _srcs.extend([x for x in (json.load(_f) or {}).values() if isinstance(x, dict)])
        except Exception:
            pass
        for _r in _srcs:
            if not _r.get("items") or not (_r.get("num") or _r.get("sha256") or _r.get("pdf")):
                continue
            _sl = _ponuda_hist_slim(_r.get("sid") or "", _r)
            _k = _ponuda_hist_key(_sl)
            if _k in _seen:
                continue
            _seen.add(_k)
            _PONUDA_HIST.append(_sl)
        del _PONUDA_HIST[:-300]

