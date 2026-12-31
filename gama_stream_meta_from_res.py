"""Extracted from gama_harness (gama_stream_meta_from_res); live harness context resolved at call time."""


def stream_meta_from_res(harness, _res):
    """STREAM_META_TRUTH_V1 (2026-12-15): meta for `result_meta` and final `done` frame.

    Same keys as before + gate board summary (`gate`, `gate_rank`, `truth`) written by
    gama_truth.finalize. A clean answer (no gate) does not get those keys — nothing
    changes for existing clients.
    """
    h = harness
    _external_profile = h._external_profile
    _r = _res if isinstance(_res, dict) else {}
    _meta = {k: _r.get(k) for k in ("ok", "steps", "engine", "fastpath", "provider",
                                    "verified", "request_id", "usage", "error",
                                    "plan_id", "plan_path", "mode")
             if _r.get(k) is not None}
    _meta["say"] = str(_r.get("say") or "")
    try:
        if _external_profile():
            _meta = {k: _meta.get(k) for k in ("ok", "steps", "verified", "status", "request_id", "usage", "error", "say",
                                               "plan_id", "plan_path", "mode")
                     if _meta.get(k) is not None}
            return _meta
    except Exception:
        pass
    try:
        _g = _r.get("gate")
        if _g:
            _meta["gate"] = str(_g)
    except Exception:
        pass
    try:
        _gr = _r.get("gate_rank")
        if _gr is not None and not isinstance(_gr, bool):
            _meta["gate_rank"] = int(_gr)
    except Exception:
        pass
    try:
        _t = _r.get("truth")
        if isinstance(_t, dict):
            _tg = [{"name": str(_x.get("name") or ""), "rank": int(_x.get("rank") or 0)}
                   for _x in (_t.get("gates") or []) if isinstance(_x, dict)]
            _tc = {"n": len(_tg), "gates": _tg[:8]}
            if _t.get("gate"):
                _tc["gate"] = str(_t.get("gate"))
            _tr = _t.get("rank")
            if _tr is not None and not isinstance(_tr, bool):
                _tc["rank"] = int(_tr)
            _meta["truth"] = _tc
    except Exception:
        pass
    return _meta


