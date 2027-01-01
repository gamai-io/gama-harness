"""Extracted from gama_harness (_nt4_type_ok) into gama_core.tools.nt4_type_ok; live harness context resolved at call time."""


def _nt4_type_ok(harness, v, t):
    h = harness
    if t == "string":
        return isinstance(v, str)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "array":
        return isinstance(v, list)
    if t == "object":
        return isinstance(v, dict)
    if t == "null":
        return v is None
    return True

