"""Extracted from gama_harness (_profile_gate_check) into gama_core.security.profile_gate_check; live harness context resolved at call time."""


def _profile_gate_check(harness, tool, args=None, sid=None):
    """PERMISSION_PROFILE_GATE_V1: fail-closed gate used by non-hook tool dispatch paths."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    try:
        import gama_permission_modes as _PMg
        _sid = str(sid if sid is not None else (_CUR_SID_V.get() or ""))
        d = _PMg.apply_profile_gate(_sid, str(tool or ""), args if isinstance(args, dict) else {})
        return d if isinstance(d, dict) else {"effect": "deny", "reason": "profile_invalid"}
    except Exception as _pge:
        return {"effect": "deny", "reason": "profile_error", "error": str(_pge)[:120]}

