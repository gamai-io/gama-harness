"""Extracted from gama_harness (_arg_gate) into gama_core.runtime.arg_gate; live harness context resolved at call time."""


def _arg_gate(harness, name, args):
    """ARG_GATE_V1: validate REQUIRED arguments before calling the tool (return the list of missing ones)."""
    h = harness
    all_tools = h.all_tools
    try:
        for t in all_tools():
            fn = t.get("function") or {}
            if fn.get("name") == name:
                params = fn.get("parameters") or {}
                req = params.get("required") or []
                if not req:
                    return []
                a = args if isinstance(args, dict) else {}
                return [r for r in req if r not in a or a.get(r) in (None, "", [], {})]
    except Exception:
        return []
    return []

