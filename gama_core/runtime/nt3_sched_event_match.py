"""Extracted from gama_harness (_nt3_sched_event_match) into gama_core.runtime.nt3_sched_event_match; live harness context resolved at call time."""


def _nt3_sched_event_match(harness, rule, ev):
    """SCHED_EVENT_V1: match an MCP notification against a job event rule.

    Rules: '*' / 'mcp' / 'mcp:*' (any MCP event), 'mcp:<server>', 'mcp:<server>:<method>',
    'mcp:<method>', or the exact notification method name.
    """
    h = harness
    _r = str(rule or "").strip()
    if not _r or not isinstance(ev, dict):
        return False
    _method = str(ev.get("method") or "")
    _server = str(ev.get("server") or "")
    if _r in ("*", "mcp", "mcp:*"):
        return True
    if _r == _method:
        return True
    if _r.startswith("mcp:"):
        _rest = _r[4:]
        if _rest == _server or _rest == _method:
            return True
        if _rest == ("%s:%s" % (_server, _method)):
            return True
    return False

