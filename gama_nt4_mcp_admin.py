"""Extracted from gama_harness (gama_nt4_mcp_admin); live harness context resolved at call time."""


def nt4_mcp_admin(harness, args):
    """NATIVE_TOOLS_4_V1: list|tools|restart|disable|enable."""
    h = harness
    _NT4_LCK = h._NT4_LCK
    _NT4_MCP_DIS = h._NT4_MCP_DIS
    _NT4_MCP_RS = h._NT4_MCP_RS
    _clear_gw_cache = h._clear_gw_cache
    _mcp_is_mgr = h._mcp_is_mgr
    _mcp_reset = h._mcp_reset
    _nt4_json_save = h._nt4_json_save
    _nt4_mcp_apply_disabled = h._nt4_mcp_apply_disabled
    _nt4_mcp_disabled = h._nt4_mcp_disabled
    _nt4_mcp_mgr = h._nt4_mcp_mgr
    _nt4_mcp_state = h._nt4_mcp_state
    time = h.time
    _act = str(args.get("action") or "list").strip().lower()
    _srv = str(args.get("server") or "").strip()
    if _act not in ("list", "tools", "restart", "disable", "enable"):
        return {"ok": False, "err": "action must be list|tools|restart|disable|enable"}
    _mgr = _nt4_mcp_mgr(6.0)
    if not _mcp_is_mgr(_mgr):
        return {"ok": False, "err": "MCP manager is not available"}
    _nt4_mcp_apply_disabled(_mgr)
    if _act == "list":
        _st = _nt4_mcp_state(_mgr)
        return {"ok": True, "servers": _st, "count": len(_st),
                "alive": sum(1 for x in _st if x.get("alive")),
                "tools": sum(int(x.get("tools") or 0) for x in _st),
                "disabled": _nt4_mcp_disabled()}
    if _act == "tools":
        if not _srv:
            return {"ok": False, "err": "server je obavezan"}
        _c = _mgr.servers.get(_srv)
        if _c is None:
            return {"ok": False, "err": "unknown server: %s" % _srv,
                    "servers": [x.get("name") for x in _nt4_mcp_state(_mgr)]}
        _tl = []
        for _t in (getattr(_c, "tools", None) or []):
            if isinstance(_t, dict):
                _tl.append({"name": _t.get("name"), "description": str(_t.get("description") or "")[:160]})
        return {"ok": True, "server": _srv, "tools": _tl, "count": len(_tl)}
    if _act in ("disable", "enable"):
        if not _srv:
            return {"ok": False, "err": "server je obavezan"}
        with _NT4_LCK["mcp"]:
            _dis = _nt4_mcp_disabled()
            if _act == "disable":
                if _srv not in _dis:
                    _dis.append(_srv)
            else:
                _dis = [x for x in _dis if x != _srv]
            if not _nt4_json_save(_NT4_MCP_DIS, {"disabled": _dis}, 0o600):
                return {"ok": False, "err": "cannot write _mcp_disabled.json"}
        _dropped = _nt4_mcp_apply_disabled(_mgr)
        _reloaded = False
        if _act == "enable":
            # MCP_ENABLE_RELOAD_V1: enable must rebuild the manager so the removed server restarts
            try:
                _mcp_reset("mcp_enable")
                _m2e = _nt4_mcp_mgr(6.0)
                if _mcp_is_mgr(_m2e):
                    _nt4_mcp_apply_disabled(_m2e)
                    _reloaded = True
            except Exception:
                _reloaded = False
        _clear_gw_cache()
        return {"ok": True, "action": _act, "server": _srv, "disabled": _dis,
                "dropped_now": int(_dropped), "reloaded": _reloaded}
    # restart
    with _NT4_LCK["mcp"]:
        _now = time.time()
        if _now - float(_NT4_MCP_RS["ts"] or 0) < 60.0:
            return {"ok": False, "err": "restart is allowed 1x/60s (wait %ds)" % int(60 - (_now - _NT4_MCP_RS["ts"]))}
        if not _srv:
            return {"ok": False, "err": "server je obavezan"}
        _c = _mgr.servers.get(_srv)
        if _c is None:
            return {"ok": False, "err": "unknown server: %s" % _srv}
        _was = bool(getattr(_c, "proc", None) is not None and _c.proc.poll() is None)
        if not _was:
            return {"ok": False, "err": "server is not alive (restart requires a live server)", "server": _srv}
        _NT4_MCP_RS["ts"] = _now
    try:
        _mcp_reset("mcp_admin")
    except Exception as _e:
        return {"ok": False, "err": "reset: %s" % str(_e)[:160]}
    _alive = False
    _end = time.time() + 45.0
    _m2 = None
    while time.time() < _end:
        _m2 = _nt4_mcp_mgr(2.0)
        if _mcp_is_mgr(_m2):
            _nt4_mcp_apply_disabled(_m2)
            _st = {x.get("name"): x for x in _nt4_mcp_state(_m2)}
            if (_st.get(_srv) or {}).get("alive"):
                _alive = True
                break
        time.sleep(1.0)
    _st2 = _nt4_mcp_state(_m2) if _mcp_is_mgr(_m2) else []
    _clear_gw_cache()
    return {"ok": _alive, "server": _srv, "restarted": True, "alive": _alive,
            "servers": _st2, "count": len(_st2),
            "alive_total": sum(1 for x in _st2 if x.get("alive")),
            "tools": sum(int(x.get("tools") or 0) for x in _st2),
            "err": "" if _alive else "server nije ozivio u 45s"}


