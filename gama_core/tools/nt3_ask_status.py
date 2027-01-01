"""Extracted from gama_harness (_nt3_ask_status) into gama_core.tools.nt3_ask_status; live harness context resolved at call time."""


def _nt3_ask_status(harness, rec, now=None):
    h = harness
    time = h.time
    _now = float(now or time.time())
    _st = str((rec or {}).get("status") or "pending")
    if _st == "pending":
        try:
            if _now - float(rec.get("ts") or 0) > float(rec.get("timeout_s") or 300):
                _st = "expired"
        except Exception:
            pass
    return _st

