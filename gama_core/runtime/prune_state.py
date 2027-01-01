"""Extracted from gama_harness (_prune_state) into gama_core.runtime.prune_state; live harness context resolved at call time."""


def _prune_state(harness):
    """PRUNE_STATE_V1: pocisti stop_*.txt/*.tmp >24h i _journal >30d (ne dira aktivne)."""
    h = harness
    DATA_DIR = h.DATA_DIR
    WORKDIR = h.WORKDIR
    os = h.os
    time = h.time
    try:
        _now = time.time()
        for _f in os.listdir(WORKDIR):
            if _f.startswith("stop_") and _f.endswith(".txt") or _f.endswith(".tmp"):
                _p = os.path.join(WORKDIR, _f)
                try:
                    if _now - os.path.getmtime(_p) > 86400:
                        os.remove(_p)
                except Exception:
                    pass
        _jd = os.path.join(DATA_DIR, "_journal")
        if os.path.isdir(_jd):
            for _f in os.listdir(_jd):
                _p = os.path.join(_jd, _f)
                try:
                    if _now - os.path.getmtime(_p) > 30 * 86400:
                        os.remove(_p)
                except Exception:
                    pass
    except Exception:
        pass

