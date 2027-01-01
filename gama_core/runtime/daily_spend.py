"""Extracted from gama_harness (_daily_spend) into gama_core.runtime.daily_spend; live harness context resolved at call time."""


def _daily_spend(harness, force=False):
    """DAILY_BUDGET_V1 (2026-11-29): how much was spent today (sum add_usd from out/cost.jsonl
    since local midnight). 30s cache so the file isn't read on every call."""
    h = harness
    _DAILY_CACHE = h._DAILY_CACHE
    _bench_sid_has = h._bench_sid_has
    _data_root = h._data_root
    json = h.json
    os = h.os
    time = h.time
    try:
        _now = time.time()
        if (not force) and (_now - _DAILY_CACHE["ts"] < 30):
            return _DAILY_CACHE["usd"]
        import datetime as _dt
        _mid = _dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        _p = os.path.join(_data_root(), "out", "cost.jsonl")
        _tot = 0.0
        if os.path.isfile(_p):
            with open(_p, "r", encoding="utf-8", errors="ignore") as _f:
                for _ln in _f:
                    try:
                        _d = json.loads(_ln)
                    except Exception:
                        continue
                    if float(_d.get("ts") or 0) < _mid:
                        continue
                    try:
                        _dsid = str(_d.get("sid") or "")
                        if _dsid and _bench_sid_has(_dsid):
                            continue
                    except Exception:
                        pass
                    _tot += float(_d.get("add_usd") or _d.get("usd") or _d.get("cost") or 0)
        _DAILY_CACHE.update({"ts": _now, "usd": _tot})
        return _tot
    except Exception:
        return 0.0

