"""Extracted from gama_harness (gama_fleet_resources); live harness context resolved at call time."""


def fleet_resources(harness, timeout=8):
    """FLEET_RESOURCES_V1: RAM po cvoru (Linux free -m), keyed po imenu cvora.

    FLEET_STATUS_CACHE_V1 (2026-11-27): fleet_status traje ~9 s (24 cvora, neki offline);
    kesiraj ga 20 s da ponovljeni upiti ("koliko RAM-a …") ne cekaju iznova.
    """
    h = harness
    _FLEET_RAM_NODE = h._FLEET_RAM_NODE
    _FLEET_STATUS_CACHE = h._FLEET_STATUS_CACHE
    _re = h._re
    exec_tool = h.exec_tool
    fleet_status = h.fleet_status
    time = h.time
    try:
        _now = time.time()
        _c = _FLEET_STATUS_CACHE.get(int(timeout) or 8)
        if _c and (_now - _c[0]) < 20:
            _st = _c[1]
        else:
            _st = fleet_status(timeout=timeout)
            _FLEET_STATUS_CACHE[int(timeout) or 8] = (_now, _st)
    except Exception as _e:
        try:
            _st = fleet_status(timeout=timeout)
        except Exception as _e2:
            return {"ok": False, "err": "fleet_status: %s" % str(_e2)[:120]}
    _nodes = _st.get("online_nodes") or []
    _out = {}
    def _one(_n):
        _cn = _FLEET_RAM_NODE.get(_n)
        if _cn and (time.time() - _cn[0]) < 30:
            _out[_n] = _cn[1]
            return
        try:
            _r = exec_tool("hc", {"host": _n, "cmd": "shell free -m", "timeout": 3})
            _txt = str((_r or {}).get("out") or "")
            _m = _re.search(r"Mem:\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s+(\d+)", _txt)
            if not _m:
                if "unknown command" in _txt or "unknown command" in str((_r or {}).get("err") or ""):
                    try:
                        import subprocess as _sp
                        _p = _sp.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=3", _n, "free -m"],
                                     capture_output=True, text=True, timeout=6)
                        if _p.returncode == 0:
                            _txt = _p.stdout or ""
                            _m = _re.search(r"Mem:\s+(\d+)\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s+(\d+)", _txt)
                    except Exception:
                        pass
            if _m:
                _out[_n] = {"total_mb": int(_m.group(1)), "used_mb": int(_m.group(2)),
                            "free_mb": int(_m.group(3)), "avail_mb": int(_m.group(4))}
                _FLEET_RAM_NODE[_n] = (time.time(), _out[_n])
            else:
                _out[_n] = {"err": "parse/OS bez free", "raw": _txt[:80]}
                _FLEET_RAM_NODE[_n] = (time.time(), _out[_n])
        except Exception as _e:
            _out[_n] = {"err": str(_e)[:80]}
    try:
        from concurrent.futures import ThreadPoolExecutor as _TPE, wait as _fwait
        _ex = _TPE(max_workers=max(1, min(32, len(_nodes))))
        _futs = {_ex.submit(_one, _n): _n for _n in _nodes}
        _fwait(list(_futs), timeout=2.5)
        for _f, _n in _futs.items():
            if _f.done() and _n not in _out:
                try:
                    _f.result(timeout=0)
                except Exception:
                    pass
            if _n not in _out:
                _out[_n] = {"err": "timeout (2.5s)"}
                _FLEET_RAM_NODE[_n] = (time.time(), _out[_n])
        try:
            _ex.shutdown(wait=False)
        except Exception:
            pass
    except Exception:
        for _n in _nodes:
            if _n not in _out:
                _one(_n)
    return {"ok": True, "count": len(_out), "nodes": _out}


