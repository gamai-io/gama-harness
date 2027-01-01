"""Extracted from gama_harness (_gate_fail) into gama_core.validation.gate_fail; live harness context resolved at call time."""


def _gate_fail(harness, o, name, rank=None, detail=""):
    """GATE_NOTE_V1: report a gate failure to the gate board (rank decides the winner in finalize)."""
    h = harness
    try:
        import gama_truth as _GTg
        return _GTg.gate_fail(o, name, rank=rank, detail=detail)
    except Exception:
        return o

