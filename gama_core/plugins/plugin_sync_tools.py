"""Extracted from gama_harness (_plugin_sync_tools) into gama_core.plugins.plugin_sync_tools; live harness context resolved at call time."""


def _plugin_sync_tools(harness):
    """Ukloni stare plugin__ seme iz TOOLS i dodaj aktivne (idempotentno)."""
    _h = harness
    PLUGIN_TOOLS = _h.PLUGIN_TOOLS
    TOOLS = _h.TOOLS
    _HANDLER_NAMES = _h._HANDLER_NAMES
    _KNOWN_TOOLS = _h._KNOWN_TOOLS
    _PLUGIN_LOCK = _h._PLUGIN_LOCK
    with _PLUGIN_LOCK:
        _new_tools = [t for t in TOOLS
                      if not str((t.get("function") or {}).get("name") or "").startswith("plugin__")]
        for _hn in [h for h in list(_HANDLER_NAMES) if str(h).startswith("plugin__")]:
            _HANDLER_NAMES.discard(_hn)
        for full, spec in sorted(PLUGIN_TOOLS.items()):
            _new_tools.append({"type": "function", "function": {
                "name": full,
                "description": spec.get("description") or "",
                "parameters": spec.get("schema") or {"type": "object", "properties": {}}}})
            _HANDLER_NAMES.add(full)
        TOOLS[:] = _new_tools
        _KNOWN_TOOLS["ts"] = 0.0
        _KNOWN_TOOLS["names"] = set()

