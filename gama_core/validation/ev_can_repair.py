"""Extracted from gama_harness (_ev_can_repair) into gama_core.validation.ev_can_repair; live harness context resolved at call time."""


def _ev_can_repair(harness, sid, n=1):
    h = harness
    try:
        import gama_evidence as _GEc
        return bool(_GEc.can_repair(sid, n))
    except Exception:
        return True

