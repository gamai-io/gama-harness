"""Extracted from gama_harness (_p2_load_tools_schema) into gama_core.agent.p2_load_tools_schema; live harness context resolved at call time."""


def _p2_load_tools_schema(harness):
    h = harness
    return {"type": "function", "function": {
        "name": "load_tools",
        "description": "Load additional tools by name; their schemas apply from the next step.",
        "parameters": {"type": "object", "properties": {
            "names": {"type": "array", "items": {"type": "string"},
                      "description": "imena alata za ucitavanje"}},
            "required": ["names"]}}}

