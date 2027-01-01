"""Extracted from gama_harness (_cascade_mod) into gama_core.integrations.cascade_mod; live harness context resolved at call time."""


def _cascade_mod(harness):
    h = harness
    _VC_MOD = h._VC_MOD
    try:
        if _VC_MOD["tried"]:
            return _VC_MOD["mod"]
        _VC_MOD["tried"] = True
        import gama_verify_cascade as _vc
        _VC_MOD["mod"] = _vc
    except Exception:
        _VC_MOD["mod"] = None
    return _VC_MOD["mod"]

