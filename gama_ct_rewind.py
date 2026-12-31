"""Extracted from gama_harness (gama_ct_rewind); live harness context resolved at call time."""


def ct_rewind(harness, rid):
    h = harness
    _CHANGES_LOCK = h._CHANGES_LOCK
    _CT_RW_RE = h._CT_RW_RE
    _ct_base = h._ct_base
    _ct_index_load = h._ct_index_load
    _ct_index_put = h._ct_index_put
    _ct_read_manifest = h._ct_read_manifest
    _ct_restore = h._ct_restore
    _ct_write_manifest = h._ct_write_manifest
    json = h.json
    os = h.os
    time = h.time
    if not _CT_RW_RE.match(str(rid or "")):
        return {"ok": False, "err": "neispravan checkpoint id", "id": str(rid or "")[:64]}
    with _CHANGES_LOCK:
        _items = [x for x in _ct_index_load() if str(x.get("request_id") or "") == str(rid)]
    _items = sorted(_items, key=lambda x: float(x.get("ts") or 0))
    if not _items:
        return {"ok": False, "err": "no changes for that checkpoint", "id": rid, "changes": 0}
    _map, _order = {}, []
    for _it in _items:
        for _f in (_it.get("files") or []):
            _p = (_f or {}).get("path")
            if not _p:
                continue
            if _p not in _map:
                _map[_p] = {"path": _p, "existed": bool(_f.get("existed")),
                            "before_sha": _f.get("before_sha"), "before_path": _f.get("before_path"),
                            "after_sha": _f.get("after_sha")}
                _order.append(_p)
            else:
                _map[_p]["after_sha"] = _f.get("after_sha")
    _targets = [_map[p] for p in _order]
    _r = _ct_restore(_targets)
    if not _r.get("ok"):
        return {"ok": False, "conflict": True, "id": rid, "changes": len(_items),
                "files": len(_targets), "restored": _r.get("restored") or [],
                "removed": _r.get("removed") or [], "conflicts": _r.get("conflicts") or [],
                "err": "conflict: some file changed after request (nothing was changed)"}
    with _CHANGES_LOCK:
        for _it in _items:
            _m = _ct_read_manifest(_it.get("id"))
            if _m:
                _m["status"] = "rewound"
                _m["rewound_ts"] = time.time()
                _ct_write_manifest(_m["id"], _m)
                _ct_index_put(_m)
    try:
        _rp = os.path.join(_ct_base(), "rewind", str(rid) + ".json")
        if os.path.exists(_rp):
            _d = json.load(open(_rp, encoding="utf-8"))
            _d["rewound_ts"] = time.time()
            _d["changes"] = [x.get("id") for x in _items]
            with open(_rp, "w", encoding="utf-8") as _f:
                json.dump(_d, _f, ensure_ascii=False, indent=1)
    except Exception:
        pass
    return {"ok": True, "id": rid, "changes": len(_items), "files": len(_targets),
            "restored": _r.get("restored"), "removed": _r.get("removed"), "conflict": False}


