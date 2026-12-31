"""Extracted from gama_harness (gama_lsp_req); live harness context resolved at call time."""


def lsp_req(harness, tool, args, timeout=None):
    """Call serena.<tool> via MCP gateway with hard deadline. Returns (ok, data, ms, err)."""
    h = harness
    _LSP_DEAD_UNTIL = h._LSP_DEAD_UNTIL
    _LSP_TMO = h._LSP_TMO
    _mcp_bridge = h._mcp_bridge
    _threading = h._threading
    json = h.json
    os = h.os
    time = h.time
    if _mcp_bridge is None:
        return False, None, 0, "MCP gateway nije aktivan (serena nedostupna)"
    if time.time() < _LSP_DEAD_UNTIL[0]:
        return False, None, 0, "serena cooldown (fallback AST/grep)"
    import queue as _qmod
    tmo = int(timeout or _LSP_TMO)
    t0 = time.time()
    _q = _qmod.Queue()

    def _w():
        try:
            _q.put(_mcp_bridge.call("serena." + tool, args, route="auto", no_cache=True))
        except Exception as _e:
            _q.put({"_err": str(_e)[:200]})

    try:
        _th = _threading.Thread(target=_w, daemon=True)
        _th.start()
        _th.join(tmo)
    except Exception as _e:
        return False, None, int((time.time() - t0) * 1000), "thread: %s" % str(_e)[:150]
    if _th.is_alive():
        try:
            _LSP_DEAD_UNTIL[0] = time.time() + float(os.environ.get("GAMA_LSP_COOLDOWN", "600") or 600)
        except Exception:
            pass
        return False, None, int((time.time() - t0) * 1000), "timeout %ss (serena.%s)" % (tmo, tool)
    r = _q.get() if not _q.empty() else {}
    try:
        ms = int((r or {}).get("ms") or int((time.time() - t0) * 1000))
    except Exception:
        ms = int((time.time() - t0) * 1000)
    if (r or {}).get("_err"):
        return False, None, ms, "gateway: %s" % str(r.get("_err"))[:200]
    res = (r or {}).get("result")
    if isinstance(res, dict):
        _txt = res.get("text")
        if res.get("ok") is False:
            return False, None, ms, str(_txt or res.get("err") or "serena greska")[:6000]
        if isinstance(_txt, str):
            try:
                return True, json.loads(_txt), ms, ""
            except Exception:
                return True, {"text": _txt}, ms, ""
        return True, res, ms, ""
    if isinstance(res, str):
        try:
            return True, json.loads(res), ms, ""
        except Exception:
            return True, {"text": res}, ms, ""
    return False, None, ms, "prazan odgovor serena.%s" % tool


