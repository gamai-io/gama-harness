"""Extracted from gama_harness (_app_workspace_ensure) into gama_core.runtime.app_workspace_ensure; live harness context resolved at call time."""


def _app_workspace_ensure(harness, text, sid=None):
    """APP_WORKSPACE_V1: deterministic safe workspace for application builds."""
    h = harness
    _APP_WS_BY_SID = h._APP_WS_BY_SID
    _CUR_SID_V = h._CUR_SID_V
    _folda = h._folda
    _fs_ok = h._fs_ok
    _sid_last_dir_set = h._sid_last_dir_set
    log = h.log
    os = h.os
    try:
        import hashlib as _hlw, re as _rew
        _s = str(sid or (_CUR_SID_V.get() or "") or "default")[:80]
        _t = str(text or "")
        _ws = _APP_WS_BY_SID.get(_s)
        if _ws and os.path.isdir(_ws):
            try:
                _sid_last_dir_set(_ws)
            except Exception:
                pass
            return _ws
        _mp = _rew.search(r"(?<![\w:/.-])(/(?:tmp|root|opt)/[\w./@+-]+)", _t)
        if _mp:
            _p0 = _mp.group(1).rstrip("/.,;:")
            if _p0.endswith((".py", ".js", ".html", ".css", ".json", ".md", ".txt", ".tsx", ".jsx")):
                _p0 = os.path.dirname(_p0)
            if _fs_ok(_p0, create=True):
                _ws = _p0
        if not _ws or not _fs_ok(_ws, create=True):
            _root = str(os.environ.get("GAMA_APP_WORKSPACE") or "/tmp/apps")
            _slug = _rew.sub(r"[^a-z0-9]+", "-", _folda(_t.lower())[:40]).strip("-") or "app"
            _h = _hlw.sha1((_t + "|" + _s).encode("utf-8", "replace")).hexdigest()[:8]
            _ws = os.path.join(_root, "%s-%s" % (_slug[:24], _h))
            try:
                os.makedirs(_ws, exist_ok=True)
            except Exception:
                pass
        _APP_WS_BY_SID[_s] = _ws
        try:
            _sid_last_dir_set(_ws)
        except Exception:
            pass
        try:
            log("APP_WORKSPACE_V1: sid=%s ws=%s" % (_s[:30], _ws))
        except Exception:
            pass
        return _ws
    except Exception:
        return ""

