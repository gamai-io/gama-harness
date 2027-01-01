"""Extracted from gama_harness (_ponuda_hist_find_token) into gama_core.business.ponuda_hist_find_token; live harness context resolved at call time."""


def _ponuda_hist_find_token(harness, tok):
    h = harness
    _PONUDA_HIST = h._PONUDA_HIST
    _PONUDA_HIST_LOCK = h._PONUDA_HIST_LOCK
    _ponuda_hist_load = h._ponuda_hist_load
    _re = h._re
    try:
        _m = _re.search(r"(\d{3,6})(?:\s*/\s*(\d{4}))?", str(tok or ""))
        if not _m:
            return None
        _num, _yr = _m.group(1), (_m.group(2) or "")
        _ponuda_hist_load()
        _hit = None
        with _PONUDA_HIST_LOCK:
            for _r in _PONUDA_HIST:
                _mm = _re.search(r"(\d{3,6})(?:\s*/\s*(\d{4}))?", str(_r.get("num") or ""))
                if not _mm or _mm.group(1) != _num:
                    continue
                if _yr and (_mm.group(2) or "") != _yr:
                    continue
                _hit = dict(_r)
        return _hit
    except Exception:
        return None

