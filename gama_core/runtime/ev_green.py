"""Extracted from gama_harness (_ev_green) into gama_core.runtime.ev_green; live harness context resolved at call time."""


def _ev_green(harness, sid):
    h = harness
    try:
        import gama_evidence as _GEe
        b = _GEe.get(sid)
        return bool(_GEe.has_edits(b) and _GEe.green_test(b))
    except Exception:
        return False

