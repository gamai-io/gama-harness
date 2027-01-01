"""MCP bridge initialization/reconfigure and admin schemas extracted from gama_harness.py (2027-01-01)."""


def init_mcp_bridge(harness):
    h = harness
    try:
        import gama_mcp_bridge as _mcp_bridge
        _mcp_bridge.configure(
            # mcp_bridge_LATE_BIND_V1 (2026-12-13): exec_tool is defined LOWER in the module, so it is
            exec_tool=lambda *_a, **_k: h.__dict__["exec_tool"](*_a, **_k), mcp_call=h.mcp_call,
            mcp_names=lambda: set(h.MCP_NAMES),
            native_names=lambda: set((t.get("function") or {}).get("name") for t in h.TOOLS),
            native_first=lambda: set(h._NATIVE_FIRST),  # TOOL01_NATIVE_FIRST_V1
            mcp_mgr=lambda: h._mcp_mgr(),
            mcp_url=h.MCP_URL, log=h.log)
        h.log("mcp_bridge_V1: aktivan (routing+kes+auth)")
    except Exception as _gwe:
        _mcp_bridge = None
        h.log("mcp_bridge_V1 greska: %s" % str(_gwe)[:150], "error")
    h._mcp_bridge = _mcp_bridge


def rebind_mcp_bridge_and_admin_schemas(harness):
    h = harness
    try:
        if h._mcp_bridge is not None:
            h._mcp_bridge.configure(
                exec_tool=h.exec_tool, mcp_call=h.mcp_call,
                mcp_names=lambda: set(h.MCP_NAMES),
                native_names=lambda: set((t.get("function") or {}).get("name") for t in h.TOOLS),
                native_first=lambda: set(h._NATIVE_FIRST),
                mcp_mgr=lambda: h._mcp_mgr(),
                mcp_url=h.MCP_URL, log=h.log)
            h.log("HOOKS_V1: MCP gateway re-konfigurisan na exec_tool omotac")
    except Exception as _gwr:
        h.log("HOOKS_V1: gateway reconfigure greska: %s" % str(_gwr)[:140], "error")
    # hooks_admin schema (the model sees it; the handler is in the exec_tool wrapper)
    try:
        if not any((t.get("function") or {}).get("name") == "hooks_admin" for t in h.TOOLS):
            h.TOOLS.append({"type": "function", "function": {
                "name": "hooks_admin",
                "description": "HOOKS_V1: upravljaj lifecycle hookovima (workspace/hooks.json). "
                               "Hook item: argv (command:[...]) ILI HTTP ({type:\"http\",url,method?,headers?,timeout_ms?}; "
                               "headers smiju koristiti ${ENV_VAR} — nikad tajne u fajlu; HTTP je fail-open, timeout 2s). "
                               "PreToolUse hook moze vratiti {\"deny\":true,\"reason\":\"...\"} ili exit 2. "
                               "action=list (config+stats) | reload | test (name: koji bi alat bio blokiran).",
                "parameters": h._obj({"action": h._s("list|reload|test"), "name": h._s("ime alata za test"),
                                    "args": {"type": "object", "description": "test: args koji se salju hooku"}},
                                   ["action"])}})
    except Exception as _hea:
        h.log("HOOKS_V1: hooks_admin schema nije dodata: %s" % str(_hea)[:120], "warn")
    try:  # OWNER_SELF_ADMIN_V1: schema (owner-only po izvrsenju)
        if not any((t.get("function") or {}).get("name") == "self_admin" for t in h.TOOLS):
            h.TOOLS.append({"type": "function", "function": {
                "name": "self_admin",
                "description": "OWNER ONLY: upravljanje harnessom — status, restart servisa, env_set/env_get, "
                               "tool_disable/tool_enable (iskljuci/ukljuci bilo koji alat). Trazi owner token.",
                "parameters": h._obj({"action": h._s("status|restart|env_set|env_get|tool_disable|tool_enable"),
                                    "key": h._s("env kljuc (za env_set/env_get)"),
                                    "value": h._s("env vrijednost (za env_set)"),
                                    "name": h._s("ime alata (za tool_disable/tool_enable)")}, ["action"])}})
        h._HANDLER_NAMES.add("self_admin")
    except Exception as _osa:
        h.log("OWNER_SELF_ADMIN_V1: schema nije dodata: %s" % str(_osa)[:120], "warn")
