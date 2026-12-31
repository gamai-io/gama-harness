"""Extracted from gama_harness (gama_harbor_bridge_call); live harness context resolved at call time."""


def harbor_bridge_call(harness, name, args):
    """HARBOR_BRIDGE_V1: in Harbor/Terminal-Bench mode, fs/run tools go through a
    loopback bridge to the task container (environment.exec), not to the host FS.
    Fail-closed: if the sid is in bridge mode and the URL is not found -> error, never host fallback."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _HARBOR_BRIDGE_BY_SID = h._HARBOR_BRIDGE_BY_SID
    _HARBOR_BRIDGE_TOOLS = h._HARBOR_BRIDGE_TOOLS
    _HARBOR_BRIDGE_V = h._HARBOR_BRIDGE_V
    _cur_sid_any = h._cur_sid_any
    _harbor_bridge_active = h._harbor_bridge_active
    json = h.json
    os = h.os
    urllib = h.urllib
    try:
        _mode = _harbor_bridge_active()
        _url = str(_HARBOR_BRIDGE_V.get() or "").strip()
        if not _url:
            try:
                _sid_hb = str(_cur_sid_any() or _CUR_SID_V.get() or "")
                _url = str(_HARBOR_BRIDGE_BY_SID.get(_sid_hb, "") or "")
            except Exception:
                _url = ""
        if not _url:
            if _mode:
                return {"ok": False, "denied": "harbor_bridge_lost", "gate": "harbor_bridge_lost",
                        "err": "HARBOR_BRIDGE_LOST: bridge URL not found for this sid;"
                               "odbitak host fallbacka (benchmark izolacija).", "tool": str(name),
                        "node": "harbor"}
            return None
        if str(name) not in _HARBOR_BRIDGE_TOOLS:
            return None
        _a = dict(args or {}) if isinstance(args, dict) else {}
        # HARBOR_TOOL_TIMEOUT_SYNC_V1: run/shell timeout must not exceed the harness tool
        # timeouta (GAMA_HARBOR_TOOL_TIMEOUT_S, default 300) — inace loop napusti nit na 300s,
        # and the process in the container continues as an orphan (evidence: mcmc RStan install 600s x2).
        if str(name) in ("run", "shell", "bash", "test_run"):
            try:
                _hlim = float(os.environ.get("GAMA_HARBOR_TOOL_TIMEOUT_S", "300") or 300)
            except Exception:
                _hlim = 300.0
            try:
                _want = float(_a.get("timeout") or 240)
            except Exception:
                _want = 240.0
            _eff = max(5.0, min(_want, max(5.0, _hlim)))
            _a["timeout"] = int(_eff) if float(_eff).is_integer() else _eff
        _body = json.dumps({"name": str(name), "args": _a}).encode("utf-8")
        _req = urllib.request.Request(_url.rstrip("/") + "/tool", data=_body,
                                      headers={"Content-Type": "application/json"})
        try:
            _at = float(_a.get("timeout") or 180)
        except Exception:
            _at = 180.0
        _tmo = min(630.0, max(10.0, _at + 30.0))
        with urllib.request.urlopen(_req, timeout=_tmo) as _r:
            return json.loads(_r.read().decode("utf-8", "replace"))
    except Exception as e:
        return {"ok": False, "err": "HARBOR_BRIDGE: %s" % str(e)[:200], "tool": str(name), "node": "harbor"}


