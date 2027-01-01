"""Extracted from gama_harness (_health_mcp_probe) into gama_core.mcp.health_mcp_probe; live harness context resolved at call time."""


def _health_mcp_probe(harness):
    """HEALTH_MCP_PROBE_V1: (servers, alive, timed_out) with an env threshold (default 400ms)."""
    h = harness
    _health_mcp_fast = h._health_mcp_fast
    os = h.os
    threading = h.threading
    try:
        _thr = max(0.05, float(os.environ.get("GAMA_HEALTH_MCP_MS", "400") or 400) / 1000.0)
    except Exception:
        _thr = 0.4
    _box = {}
    def _w():
        try:
            _box["r"] = _health_mcp_fast()
        except Exception:
            _box["r"] = (0, 0)
    _t = threading.Thread(target=_w, daemon=True)
    _t.start()
    _t.join(_thr)
    if _t.is_alive():
        return 0, 0, True
    _r = _box.get("r") or (0, 0)
    try:
        return int(_r[0]), int(_r[1]), False
    except Exception:
        return 0, 0, True

