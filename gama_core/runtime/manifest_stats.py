"""Extracted from gama_harness (_manifest_stats) into gama_core.runtime.manifest_stats; live harness context resolved at call time."""


def _manifest_stats(harness, days=7, limit=500):
    """MANIFEST_STATS_V1: aggregate success rate, steps, models, tools from the manifest."""
    h = harness
    DATA_DIR = h.DATA_DIR
    json = h.json
    os = h.os
    time = h.time
    try:
        _dir = os.path.join(DATA_DIR, "out", "manifests")
        if not os.path.isdir(_dir):
            return {"ok": True, "count": 0, "runs": []}
        _cut = time.time() - max(1, int(days)) * 86400
        _rows = []
        for _n in sorted(os.listdir(_dir))[-int(limit):]:
            if not _n.endswith(".json"):
                continue
            try:
                _r = json.load(open(os.path.join(_dir, _n), "r", encoding="utf-8"))
            except Exception:
                continue
            if float(_r.get("ts") or 0) >= _cut:
                _rows.append(_r)
        _n = len(_rows)
        _ok = sum(1 for r in _rows if r.get("ok"))
        _steps = [int(r.get("steps") or 0) for r in _rows if r.get("steps")]
        _ms = [int(r.get("ms") or 0) for r in _rows if r.get("ms")]
        _models = {}
        _tools = {}
        for _r in _rows:
            _m = str(_r.get("model") or "")
            if _m:
                _models[_m] = _models.get(_m, 0) + 1
            for _t in _r.get("tools") or []:
                _tools[_t] = _tools.get(_t, 0) + 1
        _cost = sum(float(r.get("cost_usd") or 0.0) for r in _rows)
        return {"ok": True, "days": days, "count": _n, "ok_count": _ok, "cost_usd_total": round(_cost, 6),
                "ok_rate": round(_ok / _n, 3) if _n else None,
                "avg_steps": round(sum(_steps) / len(_steps), 1) if _steps else None,
                "avg_ms": int(sum(_ms) / len(_ms)) if _ms else None,
                "models": dict(sorted(_models.items(), key=lambda x: -x[1])[:10]),
                "top_tools": dict(sorted(_tools.items(), key=lambda x: -x[1])[:12]),
                "recent": [{"ts": r.get("ts"), "ok": r.get("ok"), "steps": r.get("steps"),
                             "text": str(r.get("text") or "")[:80]} for r in _rows[-10:]]}
    except Exception as e:
        return {"ok": False, "err": str(e)[:200]}

