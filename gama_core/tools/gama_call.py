"""Extracted from gama_harness (gama_call) into gama_core.tools.gama_call; live harness context resolved at call time."""


def gama_call(harness, tool, args):
    h = harness
    _tool_index = h._tool_index
    exec_tool = h.exec_tool
    if not isinstance(args, dict):
        args = {}
    if tool not in _tool_index():
        return {"ok": False, "err": "unknown tool: %s (use list_tools)" % tool}
    if tool in ("gama", "list_tools", "help"):
        return {"ok": False, "err": "recursion is not allowed"}
    return exec_tool(tool, args)

