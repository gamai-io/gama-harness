"""Extracted from gama_harness (gama_sys_health_snapshot); live harness context resolved at call time."""


def sys_health_snapshot(harness):
    """SYS_SNAPSHOT_V1: zivi brojevi za izvjestaj (health, remote, telemetrija, disk, restart)."""
    h = harness
    BUSY = h.BUSY
    MCP_TOOLS = h.MCP_TOOLS
    TOOLS = h.TOOLS
    WORKDIR = h.WORKDIR
    _MCPM = h._MCPM
    _mcp_is_mgr = h._mcp_is_mgr
    fleet_status = h.fleet_status
    time = h.time
    out = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "alati": 0, "mcp_total": 0, "mcp_alive": 0,
           "busy": 0, "remote_online": None, "remote_total": None, "fails": [], "tel": {},
           "disk_total_gb": None, "disk_free_gb": None, "disk_pct": None,
           "restarts_24h": None, "last_start": ""}
    try:
        out["alati"] = len(TOOLS) + len(MCP_TOOLS)
        out["busy"] = BUSY[0]
    except Exception:
        pass
    try:
        _mg = _MCPM[0]
        if _mcp_is_mgr(_mg):
            _st = _mg.status() or {}
            out["mcp_total"] = len(_st)
            out["mcp_alive"] = sum(1 for _v in _st.values() if (_v or {}).get("alive"))
    except Exception:
        pass
    try:
        _fs = fleet_status() or {}
        _res = _fs.get("cvorovi") or _fs.get("results") or _fs.get("nodes") or {}
        _on = [k for k, v in _res.items() if isinstance(v, dict) and v.get("ok")]
        out["remote_online"] = _fs.get("online", len(_on))
        out["remote_total"] = _fs.get("ukupno", len(_res))
        out["fails"] = list(_fs.get("fails") or [])
    except Exception:
        pass
    try:
        import gama_telemetry as _TM
        out["tel"] = _TM.summary(since_hours=24) or {}
    except Exception:
        out["tel"] = {}
    try:
        import shutil as _shd
        _du = _shd.disk_usage(WORKDIR)
        out["disk_total_gb"] = round(_du.total / (1024.0 ** 3), 1)
        out["disk_free_gb"] = round(_du.free / (1024.0 ** 3), 1)
        out["disk_pct"] = round(100.0 * _du.used / max(1, _du.total), 1)
    except Exception:
        pass
    try:
        import subprocess as _sp
        _jr = _sp.run(["journalctl", "-u", "gama-harness", "--since", "24 hours ago", "--no-pager"],
                      capture_output=True, timeout=12)
        _lines = [l for l in (_jr.stdout or b"").decode("utf-8", "replace").splitlines()
                  if "Started gama-harness" in l or "Starting gama-harness" in l]
        out["restarts_24h"] = len([l for l in _lines if "Started" in l])
        if _lines:
            out["last_start"] = _lines[-1].strip()[:120]
    except Exception:
        pass
    return out


