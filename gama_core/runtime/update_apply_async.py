"""Extracted from gama_harness (_update_apply_async) into gama_core.runtime.update_apply_async; live harness context resolved at call time."""


def _update_apply_async(harness):
    """UPDATE_APPLY_V1: download, verify, replace app files and restart (preserves config/sessions)."""
    h = harness
    _UPDATE_JOB = h._UPDATE_JOB
    _UPDATE_JOB_LOCK = h._UPDATE_JOB_LOCK
    _update_worker = h._update_worker
    _version = h._version
    sys = h.sys
    threading = h.threading
    time = h.time
    try:
        if not getattr(sys, "frozen", False):
            return {"ok": False, "err": "Self-update applies to the downloaded GAMACODE desktop app (Windows/Linux). From source, use: pip install -U gama-harness"}
        with _UPDATE_JOB_LOCK:
            _st = str(_UPDATE_JOB.get("state") or "idle")
            _ts = float(_UPDATE_JOB.get("ts") or 0)
            if _st in ("checking", "downloading", "verifying", "extracting", "installing") and (time.time() - _ts) < 600:
                return {"ok": True, "started": False, "running": True, **{k: v for k, v in _UPDATE_JOB.items() if k != "ts"}}
            _UPDATE_JOB.update({"ts": time.time(), "state": "checking", "msg": "Starting update...",
                                "latest": "", "from": _version(), "error": "", "percent": 1})
        _th = threading.Thread(target=_update_worker, name="gamacode-update", daemon=True)
        _th.start()
        return {"ok": True, "started": True, "state": "checking", "msg": "Starting update...", "current": _version()}
    except Exception as _ae:
        return {"ok": False, "err": "update apply error: %s" % str(_ae)[:180]}

