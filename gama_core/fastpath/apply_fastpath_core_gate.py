"""Extracted from gama_harness (_apply_fastpath_core_gate) into gama_core.fastpath.apply_fastpath_core_gate; live harness context resolved at call time."""


def _apply_fastpath_core_gate(harness):
    h = harness
    _apply_fastpath_core_gate_core = h._apply_fastpath_core_gate_core
    _external_profile = h._external_profile
    try:
        if _external_profile():
            vars(harness)["_FASTPATH_CORE"] = set()
            vars(harness)["_FASTPATH_LEAN"] = set()
            _apply_fastpath_core_gate_core()
            return
    except Exception:
        pass
    try:
        import gama_p1 as _P1g
        _prof = _P1g.fastpath_profile()
    except Exception:
        _prof = "core"
    if _prof == "lean":
        vars(harness)["_FASTPATH_CORE"] = h._FASTPATH_LEAN
    _apply_fastpath_core_gate_core()

