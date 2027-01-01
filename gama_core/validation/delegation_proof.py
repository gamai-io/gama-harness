"""Extracted from gama_harness (_delegation_proof) into gama_core.validation.delegation_proof; live harness context resolved at call time."""


def _delegation_proof(harness, tools):
    """Return True if the trajectory has a delegated call with ok:true/evidence."""
    h = harness
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _DELEGATION_PROOF_TOOLS = h._DELEGATION_PROOF_TOOLS
    for t in (tools or []):
        if not isinstance(t, dict):
            continue
        tn = str(t.get("tool") or t.get("name") or "").lower()
        try:
            tn = str(_ALIAS_TOOLS.get(tn, tn)).lower()
        except Exception:
            pass
        if tn not in _DELEGATION_PROOF_TOOLS:
            continue
        if t.get("ok") is True or t.get("evidence") is True or t.get("evidence_id"):
            return True
        for _k in ("out", "result", "data", "response"):
            _v = t.get(_k)
            if isinstance(_v, dict) and (_v.get("ok") is True or _v.get("evidence") is True
                                         or _v.get("evidence_id")):
                return True
    return False

