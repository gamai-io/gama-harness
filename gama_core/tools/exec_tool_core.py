"""Extracted from gama_harness (exec_tool_core) into gama_core.tools.exec_tool_core; live harness context resolved at call time."""


def exec_tool_core(harness, name, args):
    h = harness
    MCP_NAMES = h.MCP_NAMES
    MCP_TOOLS = h.MCP_TOOLS
    PRODUCT_ALLOWED_TOOLS = h.PRODUCT_ALLOWED_TOOLS
    _external_profile = h._external_profile
    _lg_dispatch = h._lg_dispatch
    _lg_wrap_result = h._lg_wrap_result
    _loop_guard_check = h._loop_guard_check
    if _external_profile():
        try:
            _pn = str(name or "").strip()
            _mcp_ok = False
            try:
                _mcp_ok = _pn in MCP_NAMES or any(((t.get("function") or {}).get("name") or "") == _pn for t in MCP_TOOLS)
            except Exception:
                _mcp_ok = False
            if _pn and _pn not in PRODUCT_ALLOWED_TOOLS and not _mcp_ok and not _pn.startswith(("plugin__", "mcp__")):
                return {"ok": False, "blocked": "policy", "tool": _pn,
                        "err": "Tool '%s' is not available in the desktop product toolset." % _pn}
        except Exception:
            pass
    if not isinstance(args, dict):
        args = {}
    _lg_blk = _loop_guard_check(name, args)
    if _lg_blk is not None:
        return _lg_blk
    _lg_res = _lg_dispatch(name, args)
    return _lg_wrap_result(name, args, _lg_res) if _lg_res is not None else _lg_res

