"""Extracted from gama_harness (gama_mcp_call); live harness context resolved at call time."""


def mcp_call(harness, name, args):
    h = harness
    CONFIG = h.CONFIG
    MCP_URL = h.MCP_URL
    _cur_user = h._cur_user
    _db_from_text = h._db_from_text
    _local_sql = h._local_sql
    _profile_gate_blocked = h._profile_gate_blocked
    _self_restart_block = h._self_restart_block
    _sql_guard = h._sql_guard
    exec_tool = h.exec_tool
    json = h.json
    log = h.log
    os = h.os
    requests = h.requests
    _pgm0 = _profile_gate_blocked(name, args if isinstance(args, dict) else {})
    if _pgm0:
        return _pgm0
    try:
        _nm0 = str(name or "")
        if _nm0 in ("shell", "bash", "sh", "exec"):
            _c0 = str((args or {}).get("cmd") or (args or {}).get("command") or "")
            if _c0.strip() and not (args or {}).get("_native_hand"):
                _a3 = dict(args or {})
                _a3["_native_hand"] = 1
                return exec_tool(_nm0, _a3)
        if _nm0 == "hc":
            _c0 = str((args or {}).get("cmd") or (args or {}).get("command") or "")
            _srb0 = _self_restart_block(_c0)
            if _srb0:
                log("NATIVE_HAND_FIRST_V1: blokiran hc self-restart %s" % _c0[:120])
                return {"ok": False, "err": _srb0, "blocked": "self_restart"}
            if not (args or {}).get("_native_hc"):
                _a2 = dict(args or {}); _a2["_native_hc"] = 1
                return exec_tool("hc", _a2)
    except Exception as _e0:
        log("NATIVE_HAND_FIRST_V1: %s" % str(_e0)[:120], "error")
    try:
        if str(name) == "vision" and isinstance(args, dict):
            _p = args.get("path") or args.get("image") or args.get("file") or ""
            if _p and os.path.exists(_p):
                return exec_tool("vision", args)
    except Exception:
        pass
    if name == "sql" and isinstance(args, dict):
        _okq, _qerr = _sql_guard(args.get("query"))
        if not _okq:
            return {"ok": False, "err": "SQL odbijen: " + _qerr}
        _ls = _local_sql(args.get("query"), str(args.get("db") or "").strip().lower() or _db_from_text(_cur_user()) or "appdb")
        if _ls is not None:
            if isinstance(_ls, dict) and _ls.get("ok") is False:
                return _ls  # LOCAL_SQL_FAIL_V1: stvarni status, ne lazno ok
            return {"ok": True, "result": _ls}
    try:
        r = requests.post(MCP_URL + "/call", json={"name": name, "arguments": args or {}},
                          headers={"X-Token": str(os.environ.get("GAMA_HC_TOKEN") or CONFIG.get("hc_tok") or "")}, timeout=int(os.environ.get("GAMA_MCP_TIMEOUT", "300")))
        j = r.json() or {}
        res = j.get("result")
        if isinstance(res, str):
            try:
                res = json.loads(res)
            except Exception:
                res = {"text": res}
        if not isinstance(res, dict):
            res = {"result": res}
        _st = res.get("status") if isinstance(res, dict) else None
        _ir = res.get("result") if isinstance(res, dict) else None
        _inner_err = (isinstance(_st, int) and _st >= 400) or (isinstance(res, dict) and (res.get("detail") or res.get("error"))) or (isinstance(_ir, dict) and (_ir.get("error") or _ir.get("detail")))
        if not j.get("ok") or _inner_err:
            res["ok"] = False
            if _inner_err and not res.get("err"):
                res["err"] = str(res.get("detail") or res.get("error") or ("http %s" % _st))[:200]
        elif "ok" not in res:
            res["ok"] = True
        try:
            log("mcp_call %s args=%s ok=%s err=%s" % (name, json.dumps(args, ensure_ascii=False)[:200], res.get("ok"), str(res.get("err") or res.get("text") or "")[:150]))
        except Exception:
            pass
        return res
    except Exception as e:
        return {"ok": False, "err": "mcp_call: %s" % str(e)[:150]}


