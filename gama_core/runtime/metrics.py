"""Extracted from gama_harness (_metrics) into gama_core.runtime.metrics; live harness context resolved at call time."""


def _metrics(harness, args):
    h = harness
    _data_root = h._data_root
    os = h.os
    a = args or {}
    act = str(a.get("action") or "snapshot").lower()
    try:
        import gama_metrics as _mt
        if act == "snapshot":
            return {"ok": True, "metrics": _mt.snapshot()}
        if act == "dump":
            _root = os.path.realpath(os.path.join(_data_root(), "out"))
            os.makedirs(_root, exist_ok=True)
            _reqp = a.get("path")
            if _reqp:
                _cand = os.path.realpath(str(_reqp)) if os.path.isabs(str(_reqp)) else os.path.realpath(os.path.join(_root, str(_reqp)))
                if not (_cand == _root or _cand.startswith(_root + os.sep)):
                    return {"ok": False, "err": "METRICS_PATH_V1: dump path mora biti unutar data out direktorija"}
                _outp = _cand
            else:
                _outp = os.path.join(_root, "metrics.json")
            return {"ok": True, "path": _mt.dump(_outp)}
        if act == "reset":
            if not a.get("confirm"):
                return {"ok": False, "err": "METRICS_RESET_V1: reset zahtijeva confirm=true"}
            _mt.reset()
            return {"ok": True, "reset": True}
        return {"ok": False, "err": "unknown action: %s" % act}
    except Exception as e:
        return {"ok": False, "err": "metrics: %s" % str(e)[:200]}

