"""Extracted from gama_harness (_rf_mark_bad) into gama_core.validation.rf_mark_bad; live harness context resolved at call time."""


def _rf_mark_bad(harness, sid, detail):
    h = harness
    _RF_FINAL_BAD = h._RF_FINAL_BAD
    _RF_FINAL_LOCK = h._RF_FINAL_LOCK
    try:
        with _RF_FINAL_LOCK:
            _RF_FINAL_BAD[str(sid or "")] = str(detail)[:400]
            if len(_RF_FINAL_BAD) > 500:
                for _k in list(_RF_FINAL_BAD)[:250]:
                    _RF_FINAL_BAD.pop(_k, None)
    except Exception:
        pass

