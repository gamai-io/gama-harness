"""Extracted from gama_harness (_skill_best_bounded) into gama_core.integrations.skill_best_bounded; live harness context resolved at call time."""


def _skill_best_bounded(harness, text, n=2, timeout=2.0):
    """SKILL_SCAN_BOUNDED_V1: skill scan (4000+ files) must not block a turn for 15 s.

    The result is cached 60 s per text; if the scan exceeds `timeout`, it is blocked for 300 s
    (the model continues without skill injection, instead of the turn hanging).
    """
    h = harness
    _SKILL_CALL = h._SKILL_CALL
    log = h.log
    threading = h.threading
    time = h.time
    try:
        _now = time.time()
        if _now < float(_SKILL_CALL.get("block_until") or 0):
            return []
        _key = str(text or "")[:300]
        if _key == _SKILL_CALL.get("last_key") and (_now - float(_SKILL_CALL.get("ts") or 0)) < 60:
            return list(_SKILL_CALL.get("last_hits") or [])
        _box = {}

        def _w():
            try:
                import gama_skill_router as _SRb
                _box["h"] = _SRb.best(text, n) or []
            except Exception:
                _box["h"] = []
        _th = threading.Thread(target=_w, daemon=True, name="skill-scan")
        _th.start()
        _th.join(float(timeout))
        if _th.is_alive():
            _SKILL_CALL["block_until"] = _now + 300.0
            try:
                log("SKILL_SCAN_TIMEOUT_V1: preskacem skill scan 300s", "warn")
            except Exception:
                pass
            return []
        _hits = _box.get("h") or []
        _SKILL_CALL.update({"last_key": _key, "last_hits": list(_hits), "ts": _now})
        return list(_hits)
    except Exception:
        return []

