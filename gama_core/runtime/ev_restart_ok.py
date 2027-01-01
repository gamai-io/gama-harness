"""Extracted from gama_harness (_ev_restart_ok) into gama_core.runtime.ev_restart_ok; live harness context resolved at call time."""


def _ev_restart_ok(harness, sid, why=""):
    """P3 SINGLE_GATE_RESTART_V1: at most one repair/gate restart per turn; never when evidence is green."""
    h = harness
    log = h.log
    try:
        import gama_evidence as _GErs
        _b = _GErs.get(sid)
        if _b and _GErs.has_edits(_b) and _GErs.green_test(_b):
            if str(why or "") not in ("baseline", "regression"):
                log("GATE_RESTART_BLOCK_V1: evidence zelen (edits+test) -> bez restarta (%s) sid=%s" % (
                    str(why or "")[:40], str(sid or "")[:30]))
                return False
            log("GATE_RESTART_ALLOW_REGRESSION_V1: regresija nadjacava zeleni evidence (%s) sid=%s" % (
                str(why or "")[:40], str(sid or "")[:30]))
        if not _GErs.can_repair(sid, 1):
            log("GATE_RESTART_BLOCK_V1: repair budzet potrosen -> bez restarta (%s) sid=%s" % (
                str(why or "")[:40], str(sid or "")[:30]))
            return False
        return True
    except Exception:
        return True

