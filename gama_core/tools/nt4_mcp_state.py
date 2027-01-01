"""Extracted from gama_harness (_nt4_mcp_state) into gama_core.tools.nt4_mcp_state; live harness context resolved at call time."""


def _nt4_mcp_state(harness, mgr):
    h = harness
    _mcp_is_mgr = h._mcp_is_mgr
    try:
        _st = mgr.status() if _mcp_is_mgr(mgr) else {}
    except Exception:
        _st = {}
    _srv = []
    for _n, _v in sorted((_st or {}).items()):
        _srv.append({"name": _n, "alive": bool((_v or {}).get("alive")),
                     "tools": int((_v or {}).get("tools") or 0)})
    return _srv

