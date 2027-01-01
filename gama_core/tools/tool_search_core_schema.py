"""Extracted from gama_harness (_tool_search_core_schema) into gama_core.tools.tool_search_core_schema; live harness context resolved at call time."""


def _tool_search_core_schema(harness):
    h = harness
    return {"type": "function", "function": {
        "name": "tool_search",
        "description": "Find a tool by description; return the schema from the catalog.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "sta alat treba da radi"},
            "k": {"type": "integer", "description": "broj rezultata (default 10)"}},
            "required": ["query"]}}}

