"""Extracted from gama_harness (_p2_code_mode_schema) into gama_core.agent.p2_code_mode_schema; live harness context resolved at call time."""


def _p2_code_mode_schema(harness):
    """Schema for code_mode (from TOOLS when present, otherwise a synthetic minimal one)."""
    h = harness
    TOOLS = h.TOOLS
    try:
        for _t in TOOLS:
            if isinstance(_t, dict) and (
                    ((_t.get("function") or {}).get("name") or _t.get("name")) == "code_mode"):
                return _t
    except Exception:
        pass
    return {"type": "function", "function": {
        "name": "code_mode",
        "description": "Run Python code with call_tool(name, args) (allowlist of code_mode tokens).",
        "parameters": {"type": "object", "properties": {
            "code": {"type": "string", "description": "Python kod (koristi call_tool)"},
            "timeout_s": {"type": "integer", "description": "sekunde 5-120 (default 60)"},
            "tools": {"type": "array", "items": {"type": "string"},
                      "description": "opciono: suzenje allowliste"}},
            "required": ["code"]}}}

