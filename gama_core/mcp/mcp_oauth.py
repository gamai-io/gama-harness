"""Extracted from gama_harness (_mcp_oauth) into gama_core.mcp.mcp_oauth; live harness context resolved at call time."""


def _mcp_oauth(harness, args=None):
    """CORE_E_MCP_OAUTH_V1: status/start/complete/refresh via gama_mcp_oauth (no secret leakage)."""
    h = harness
    args = args or {}
    act = str(args.get("action") or "status").strip().lower()
    srv = str(args.get("server") or "").strip() or None
    try:
        import gama_mcp_oauth as MO
    except Exception as e:
        return {"ok": False, "err": "mcp_oauth: %s" % str(e)[:200]}
    try:
        if act == "status":
            return MO.status(server=srv)
        if act == "start":
            if not srv:
                return {"ok": False, "err": "mcp_oauth start: server je obavezan"}
            return MO.start(srv)
        if act == "complete":
            if not srv:
                return {"ok": False, "err": "mcp_oauth complete: server je obavezan"}
            _oerr = str(args.get("error") or "").strip()
            if _oerr:
                return MO.complete(srv, "", str(args.get("state") or ""), error=_oerr,
                                   error_description=args.get("error_description"))
            if not str(args.get("code") or "").strip():
                return {"ok": False, "err": "mcp_oauth complete: code je obavezan"}
            return MO.complete(srv, str(args.get("code")), str(args.get("state") or ""))
        if act == "refresh":
            if not srv:
                return {"ok": False, "err": "mcp_oauth refresh: server je obavezan"}
            if bool(args.get("force")):
                MO.access_token(srv, force_refresh=True)
            return MO.refresh(srv)
        if act == "invalidate":  # OAuth 401: drop refused access_token in place, keep refresh_token
            if not srv:
                return {"ok": False, "err": "mcp_oauth invalidate: server je obavezan"}
            return MO.invalidate(srv, keep_refresh=bool(args.get("keep_refresh", True)))
        return {"ok": False, "err": "mcp_oauth: unknown action %r (status|start|complete|refresh|invalidate)" % act}
    except Exception as e:
        return {"ok": False, "err": "mcp_oauth %s: %s" % (act, str(e)[:200])}

