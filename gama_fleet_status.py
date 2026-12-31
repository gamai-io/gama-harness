"""Extracted from gama_harness (gama_fleet_status); live harness context resolved at call time."""


def fleet_status(harness, fanout_hc=True, timeout=8):
    """FLEET_STATUS_ALL_ACTIVE_V1 (1.2.0): return ALL active nodes from gama_fleet_most FLEET/ACTIVE + HC fan-out."""
    h = harness
    CONFIG = h.CONFIG
    _FS_CACHE = h._FS_CACHE
    _FS_PROBE_DEAD = h._FS_PROBE_DEAD
    _direct_hc_node = h._direct_hc_node
    _fleet_mod = h._fleet_mod
    _fleet_most_nodes = h._fleet_most_nodes
    _fleet_most_tok = h._fleet_most_tok
    hc = h.hc
    json = h.json
    os = h.os
    time = h.time
    try:  # FLEET_STATUS_CACHE_V1 (fan-out 12s -> 0.001s u TTL-u)
        _cv = _FS_CACHE.get("v")
        if isinstance(_cv, dict) and _cv.get("ok") and len(_cv.get("cvorovi") or {}) >= 5 and (time.time() - _FS_CACHE["t"]) < 20:
            return _cv
    except Exception:
        pass
    fleet_map, offline_map, active_map = _fleet_most_nodes()
    m = _fleet_mod()
    meta_all = (getattr(m, "FLEET", None) or {}) if m else {}
    raw_res = {}
    _tok = _fleet_most_tok()
    _hdrs = {"Content-Type": "application/json"}
    if _tok:
        _hdrs["X-Token"] = _tok
    _body = json.dumps({"cmd": "who", "tok": _tok} if _tok else {"cmd": "who"}).encode("utf-8")
    _urls = ["http://127.0.0.1:7200/fleet"]
    _cfg_u = str(CONFIG.get("fleet_most") or os.environ.get("GAMA_FLEET_MOST") or "http://127.0.0.1:7200/fleet").strip()
    if _cfg_u and not _cfg_u.endswith("/fleet"):
        _cfg_u = _cfg_u.rstrip("/") + "/fleet"
    if _cfg_u and _cfg_u not in _urls:
        _urls.append(_cfg_u)
    import urllib.request as _urq
    for _u in _urls:
        try:
            _rq = _urq.Request(_u, data=_body, headers=_hdrs)
            _d = json.loads(_urq.urlopen(_rq, timeout=min(float(timeout), 4.0)).read().decode("utf-8", "replace") or "{}")
            _r = _d.get("results") or _d.get("cvorovi") or {}
            if isinstance(_r, dict) and _r:
                for _nk, _nv in _r.items():
                    if isinstance(_nv, dict) and (_nk not in raw_res or _nv.get("ok")):
                        raw_res[_nk] = _nv
                if sum(1 for _x in raw_res.values() if isinstance(_x, dict) and _x.get("ok")) >= 5:
                    break
        except Exception:
            continue
        if raw_res:
            break
    if fanout_hc:
        _need = [k for k in active_map if not (raw_res.get(k) or {}).get("ok")]
        # FLEET_PROBE_DEAD_CACHE_V1: a dead node is not queried again for 120 s (fan-out previously took 24 s).
        _nowp = time.time()
        _need = [k for k in _need if (_nowp - float(_FS_PROBE_DEAD.get(k) or 0)) > 120]
        if _need:
            def _probe_one(_nd):
                try:
                    if _nd == "localnode":
                        _r0 = hc("who", timeout=2)
                    else:
                        _r0 = _direct_hc_node(_nd, "who", timeout=(12 if _nd in ("nodel3","kuca","tablet","moto","nodeb","server") else 3))
                    if isinstance(_r0, dict) and (_r0.get("ok") is not False) and not _r0.get("err"):
                        return _nd, {"ok": True, "host": _r0.get("host") or _nd, "os": _r0.get("os")}
                except Exception:
                    pass
                return _nd, None
            try:
                # waited on shutdown(wait=True) -> a slow node held the entire status for 24 s.
                from concurrent.futures import ThreadPoolExecutor as _TPE, wait as _fwait
                _ex = _TPE(max_workers=max(1, min(16, len(_need))))
                _futs = {_ex.submit(_probe_one, _nd): _nd for _nd in _need}
                _done, _pend = _fwait(list(_futs), timeout=3.0)
                for _f in _done:
                    try:
                        _nk, _nv = _f.result(timeout=0)
                    except Exception:
                        continue
                    if isinstance(_nv, dict):
                        raw_res[_nk] = _nv
                        _FS_PROBE_DEAD.pop(_nk, None)
                for _f in _pend:
                    _FS_PROBE_DEAD[_futs[_f]] = _nowp
                try:
                    _ex.shutdown(wait=False)
                except Exception:
                    pass
            except Exception:
                pass
    out = {}
    for k in active_map:
        meta = meta_all.get(k) if isinstance(meta_all.get(k), dict) else {}
        v = raw_res.get(k) if isinstance(raw_res.get(k), dict) else {}
        out[k] = {
            "ok": bool(v.get("ok", not raw_res)),
            "active": True,
            "host": v.get("host") or meta.get("host") or str(active_map.get(k) or k).split(":")[0],
            "os": v.get("os") or meta.get("os") or "Linux",
            "rola": meta.get("role") or "GAMA cvor",
        }
    for k, reason in offline_map.items():
        meta = meta_all.get(k) if isinstance(meta_all.get(k), dict) else {}
        out[k] = {
            "ok": False,
            "active": False,
            "offline": True,
            "err": str(reason or "offline"),
            "host": meta.get("host") or str(fleet_map.get(k) or k).split(":")[0],
            "os": meta.get("os") or "Linux",
            "rola": meta.get("role") or "offline",
        }
    active_list = list(active_map.keys())
    online_list = [k for k in active_list if out.get(k, {}).get("ok")]
    fails_list = [k for k in active_list if not out.get(k, {}).get("ok")]
    _v = {
        "ok": True,
        "online": len(online_list),
        "ukupno": len(active_list),
        "active": active_list,
        "online_nodes": online_list,
        "offline": list(offline_map.keys()),
        "fails": fails_list,
        "cvorovi": out,
        "results": out,
        "nodes": out,
    }
    try:
        _FS_CACHE["t"] = time.time()
        _FS_CACHE["v"] = _v
    except Exception:
        pass
    return _v


