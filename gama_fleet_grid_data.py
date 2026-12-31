"""Extracted from gama_harness (gama_fleet_grid_data); live harness context resolved at call time."""


def fleet_grid_data(harness, nodes=None):
    """GET /fleet/grid: thumbovi svih cvorova (kes GAMA_FLEET_GRID_TTL, default 10 s)."""
    h = harness
    _FLEET_GRID_CACHE = h._FLEET_GRID_CACHE
    os = h.os
    threading = h.threading
    time = h.time
    now = time.time()
    cacheable = nodes is None
    c = _FLEET_GRID_CACHE
    try:
        ttl = float(os.environ.get("GAMA_FLEET_GRID_TTL", "10") or 10)
    except Exception:
        ttl = 10.0
    if cacheable and c.get("data") is not None and (now - float(c.get("ts") or 0)) < ttl:
        return c["data"]
    try:
        _gtmo = float(os.environ.get("GAMA_FLEET_GRID_TIMEOUT", "12") or 12)
    except Exception:
        _gtmo = 8.0
    _gtmo = max(0.1, min(30.0, _gtmo))
    _gbox = {}

    def _gw():
        try:
            import gama_fleetview as _fv
            _gbox["g"] = _fv.grid(nodes=nodes)
        except Exception as _ge:
            _gbox["e"] = _ge

    _gt = threading.Thread(target=_gw, daemon=True)
    _gt.start()
    _gt.join(_gtmo)
    if _gt.is_alive():
        if cacheable and c.get("data") is not None:
            _so = dict(c["data"])
            _so["stale"] = True
            _so["timeout"] = True
            return _so
        return {"ok": False, "nodes": [], "online": 0, "total": 0, "thumbs": [],
                "err": "grid timeout %.1fs" % _gtmo, "stale": True, "timeout": True}
    g = _gbox.get("g")
    if g is None and "e" in _gbox:
        if cacheable and c.get("data") is not None:
            _so = dict(c["data"])
            _so["stale"] = True
            return _so
        return {"ok": False, "nodes": [], "online": 0, "total": 0, "thumbs": [],
                "err": "fleetview: %s" % str(_gbox.get("e"))[:160]}
    rows = g.get("nodes") if isinstance(g, dict) else None
    if not isinstance(rows, list):
        rows = []
    thumbs = []
    for r in rows:
        if isinstance(r, dict) and r.get("ok") and r.get("file"):
            thumbs.append({"node": r.get("node"), "ok": True, "file": r.get("file"),
                           "bytes": int(r.get("bytes") or 0)})
    out = {"ok": bool(isinstance(g, dict) and g.get("ok")), "nodes": rows,
           "online": int((g or {}).get("online") or 0) if isinstance(g, dict) else 0,
           "total": int((g or {}).get("total") or 0) if isinstance(g, dict) else 0,
           "thumbs": thumbs}
    if cacheable:
        c["ts"] = time.time()  # CACHE_TS_AFTER_V1: ts at completion (grid takes ~20s -> cache was immediately stale)
        c["data"] = out
    return out


