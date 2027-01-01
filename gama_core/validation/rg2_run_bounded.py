"""Extracted from gama_harness (_rg2_run_bounded) into gama_core.validation.rg2_run_bounded; live harness context resolved at call time."""


def _rg2_run_bounded(harness, payload, seconds):
    """REVIEW_GATE_V2_CAP (2026-10-22): review najvise `seconds`; prekoracenje -> skipped(timeout).
    Ne blokira /chat duze od cap-a; subprocess dobija svoj timeout pa se sam ugasi."""
    h = harness
    review_run = h.review_run
    import threading as _th
    _box = {}

    def _w():
        try:
            _box["res"] = review_run(payload)
        except Exception as _e:
            _box["err"] = _e

    _t = _th.Thread(target=_w, daemon=True)
    _t.start()
    _t.join(float(seconds))
    if _t.is_alive():
        return {"_timeout": True}
    if "err" in _box:
        return {"ok": False, "err": "review: %s" % str(_box["err"])[:200],
                "findings": [], "degraded": True, "timeout": False}
    return _box.get("res") or {}

