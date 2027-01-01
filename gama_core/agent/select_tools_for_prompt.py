"""Extracted from gama_harness (_select_tools_for_prompt) into gama_core.agent.select_tools_for_prompt; live harness context resolved at call time."""


def _select_tools_for_prompt(harness, text, tools):
    """OFF -> all schemas; ON -> CORE+top-k+tool_search; error -> all (fail-open)."""
    h = harness
    _deferred_enabled = h._deferred_enabled
    _deferred_k = h._deferred_k
    _deferred_tools_for = h._deferred_tools_for
    log = h.log
    _tools = list(tools or [])
    if not _deferred_enabled():
        return _tools
    _sel = _deferred_tools_for(text, _tools)
    if not _sel:
        return _tools
    try:
        _names = {(t.get("function") or {}).get("name") for t in _sel}
        _names.discard(None)
        log("DEFERRED_TOOLS_V1: %d sema (od %d), k=%d, tool_search=%s" % (
            len(_sel), len(_tools), _deferred_k(), "tool_search" in _names))
    except Exception:
        pass
    return _sel

