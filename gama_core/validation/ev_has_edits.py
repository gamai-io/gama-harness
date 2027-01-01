"""Extracted from gama_harness (_ev_has_edits) into gama_core.validation.ev_has_edits; live harness context resolved at call time."""


def _ev_has_edits(harness, sid):
    h = harness
    try:
        import gama_evidence as _GEe
        return bool(_GEe.has_edits(_GEe.get(sid)))
    except Exception:
        return False

