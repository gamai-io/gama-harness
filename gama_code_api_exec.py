"""Extracted from gama_harness (gama_code_api_exec); live harness context resolved at call time."""


def code_api_exec(harness, info, method, raw_path, body=None):
    """OPENCODE_API_V1: gated internal API for code_mode scripts. Returns (http_status, payload)."""
    h = harness
    SESSIONS = h.SESSIONS
    SESSIONS_LOCK = h.SESSIONS_LOCK
    SESS_META = h.SESS_META
    _clear_gw_cache = h._clear_gw_cache
    _code_api_cancel = h._code_api_cancel
    _code_api_jobs_view = h._code_api_jobs_view
    _health_ident = h._health_ident
    _mcp_is_mgr = h._mcp_is_mgr
    _nt4_mcp_admin = h._nt4_mcp_admin
    _nt4_mcp_mgr = h._nt4_mcp_mgr
    _policy_load = h._policy_load
    _redact_secrets = h._redact_secrets
    _sess_can_access = h._sess_can_access
    _sessions_rows = h._sessions_rows
    _sid_ok = h._sid_ok
    urllib = h.urllib
    try:
        import gama_code_api as _CA
    except Exception:
        return 500, {"ok": False, "err": "gama_code_api module unavailable"}
    _m_in = str(method or "GET")
    _p_in = str(raw_path or "")
    if _p_in.startswith(("opencode://", "gama://")):
        _vok, _vp, _verr = _CA.virtual_url_to_path(_p_in)
        if not _vok:
            return 400, {"ok": False, "denied": "invalid_path", "err": _verr or "invalid path"}
        _p_in = _vp
    _okn, _m, _cpath, _query, _nerr = _CA.normalize_request(_m_in, _p_in)
    if not _okn:
        return 400, {"ok": False, "denied": "invalid_request", "err": _nerr or "invalid request"}
    _sid = str((info or {}).get("sid") or "")
    _mode = "default"
    try:
        import gama_permission_modes as _PM
        _mode = _PM.current_mode(_sid)
    except Exception:
        pass
    try:
        _rules = _policy_load().get("rules") or []
    except Exception:
        _rules = []
    _chk = _CA.check(_m, _cpath, _rules, mode=_mode)
    if not _chk.get("allow"):
        return 403, {"ok": False, "denied": "gama_api", "effect": _chk.get("effect") or "deny",
                     "rule": _chk.get("rule") or "", "method": _m, "path": _cpath,
                     "err": _chk.get("reason") or "gama_api denied"}
    try:
        _qa = urllib.parse.parse_qs(_query or "")
    except Exception:
        _qa = {}

    def _q1(k, d=""):
        try:
            v = _qa.get(k) or []
            return str(v[0]) if v else d
        except Exception:
            return d

    _otok = str((info or {}).get("owner_tok") or "")
    if _m == "GET" and _cpath == "/health":
        try:
            return 200, {"ok": True, **_health_ident()}
        except Exception:
            return 200, {"ok": True}
    if _m == "GET" and _cpath == "/sessions":
        try:
            _rows = _sessions_rows(True, _otok)
            return 200, {"ok": True, "count": len(_rows), "total": len(_rows), "sessions": _rows[:200]}
        except Exception as _e:
            return 500, {"ok": False, "err": "sessions: %s" % str(_e)[:160]}
    if _m == "GET" and _cpath == "/session":
        _sidq = _q1("sid")
        if not _sid_ok(_sidq):
            return 400, {"ok": False, "err": "invalid sid"}
        try:
            if _sid and _sidq != _sid:
                return 403, {"ok": False, "err": "session access denied (code token is scoped to its sid)"}
            if not _sess_can_access(_sidq, _otok, True):
                return 403, {"ok": False, "err": "session access denied"}
            with SESSIONS_LOCK:
                _msgs = list(SESSIONS.get(_sidq) or [])
            _out = []
            for _msg in _msgs[-50:]:
                if not isinstance(_msg, dict):
                    continue
                _row = {"role": str(_msg.get("role") or ""),
                        "content": _redact_secrets(str(_msg.get("content") or ""))[:8000]}
                if _msg.get("tool_calls"):
                    _row["tool_calls"] = True
                _out.append(_row)
            return 200, {"ok": True, "sid": _sidq, "count": len(_out),
                         "meta": {k: v for k, v in (SESS_META.get(_sidq) or {}).items()
                                  if k in ("ts", "name", "n", "parent", "model")},
                         "messages": _out}
        except Exception as _e:
            return 500, {"ok": False, "err": "session: %s" % str(_e)[:160]}
    if _m == "GET" and _cpath in ("/jobs", "/bgjobs"):
        try:
            _v = _code_api_jobs_view(info)
            _jidq = _q1("id")
            if _jidq:
                _all = _v["jobs"] + _v["subagents"] + _v["processes"] + _v["agent_jobs"]
                _hit = [x for x in _all if str(x.get("id") or "") == _jidq]
                if not _hit:
                    return 404, {"ok": False, "err": "no job: %s" % _jidq[:60]}
                return 200, {"ok": True, "job": _hit[0], "findings": _hit}
            return 200, {"ok": True, **_v}
        except Exception as _e:
            return 500, {"ok": False, "err": "jobs: %s" % str(_e)[:160]}
    if _m == "GET" and _cpath.startswith("/jobs/") and _cpath.count("/") == 2:
        _jid = urllib.parse.unquote(_cpath.split("/", 2)[2])
        try:
            _v = _code_api_jobs_view(info)
            _all = _v["jobs"] + _v["subagents"] + _v["processes"] + _v["agent_jobs"]
            _hit = [x for x in _all if str(x.get("id") or "") == _jid]
            if not _hit:
                return 404, {"ok": False, "err": "no job: %s" % _jid[:60]}
            return 200, {"ok": True, "job": _hit[0], "findings": _hit}
        except Exception as _e:
            return 500, {"ok": False, "err": "job: %s" % str(_e)[:160]}
    if _m == "POST" and (_cpath == "/jobs/cancel" or (_cpath.startswith("/jobs/") and _cpath.endswith("/cancel"))):
        _jidc = str(((body or {}).get("id") if isinstance(body, dict) else "") or "").strip()
        if not _jidc and _cpath.startswith("/jobs/"):
            _parts = [p for p in _cpath.split("/") if p]
            if len(_parts) >= 3 and _parts[2] == "cancel":
                _jidc = urllib.parse.unquote(_parts[1])
        _out = _code_api_cancel(_jidc, info)
        return (200 if _out.get("ok") else 404), _out
    if _m == "GET" and _cpath == "/mcp/servers":
        try:
            return 200, _nt4_mcp_admin({"action": "list"})
        except Exception as _e:
            return 500, {"ok": False, "err": "mcp/servers: %s" % str(_e)[:160]}
    if _m == "GET" and _cpath == "/mcp/tools":
        _srv = _q1("server")
        try:
            if _srv:
                return 200, _nt4_mcp_admin({"action": "tools", "server": _srv})
            _mgr = _nt4_mcp_mgr(2.0)
            if not _mcp_is_mgr(_mgr):
                return 200, {"ok": False, "err": "MCP manager is not available"}
            _names = []
            for _d in (_mgr.defs() or [])[:500]:
                _nm = str(((_d.get("function") or {}).get("name")) or "")
                if _nm:
                    _names.append(_nm)
            return 200, {"ok": True, "tools": _names, "count": len(_names)}
        except Exception as _e:
            return 500, {"ok": False, "err": "mcp/tools: %s" % str(_e)[:160]}
    if _m == "GET" and _cpath == "/mcp/resources":
        try:
            _mgr = _nt4_mcp_mgr(2.0)
            if not _mcp_is_mgr(_mgr):
                return 200, {"ok": False, "err": "MCP manager is not available"}
            _res = _mgr.resources_list(timeout=10)
            return 200, _res if isinstance(_res, dict) else {"ok": True, "resources": _res}
        except Exception as _e:
            return 500, {"ok": False, "err": "mcp/resources: %s" % str(_e)[:160]}
    if _m == "POST" and _cpath in ("/mcp/servers/restart", "/mcp/servers/disconnect",
                                   "/mcp/servers/enable", "/mcp/servers/disable"):
        _srv = str(((body or {}).get("server") or (body or {}).get("name") or "") if isinstance(body, dict) else "").strip()
        if not _srv:
            _srv = _q1("server")
        if not _srv:
            return 400, {"ok": False, "err": "server is required"}
        _act = _cpath.rsplit("/", 1)[-1]
        if _act in ("enable", "disable", "restart"):
            try:
                _r = _nt4_mcp_admin({"action": _act, "server": _srv})
                return 200, _r
            except Exception as _e:
                return 500, {"ok": False, "err": "mcp %s: %s" % (_act, str(_e)[:160])}
        try:
            _mgr = _nt4_mcp_mgr(2.0)
            if not _mcp_is_mgr(_mgr):
                return 200, {"ok": False, "err": "MCP manager is not available"}
            _disc = getattr(_mgr, "disconnect", None)
            if not callable(_disc):
                return 200, {"ok": False, "err": "disconnect not supported"}
            _okd = bool(_disc(_srv))
            try:
                _clear_gw_cache()
            except Exception:
                pass
            return 200, {"ok": _okd, "server": _srv, "disconnected": _okd,
                         "err": "" if _okd else "unknown server: %s" % _srv}
        except Exception as _e:
            return 500, {"ok": False, "err": "mcp disconnect: %s" % str(_e)[:160]}
    return 404, {"ok": False, "err": "unknown gama_api endpoint: %s %s" % (_m, _cpath),
                 "method": _m, "path": _cpath}


