"""Extracted from gama_harness (_sc_p2_open_app) into gama_core.sessions.sc_p2_open_app; live harness context resolved at call time."""


def _sc_p2_open_app(harness, t, raw=None):
    h = harness
    _APP_ALIAS = h._APP_ALIAS
    _SC_P2_RE = h._SC_P2_RE
    _sc_call = h._sc_call
    _sc_node_pick = h._sc_node_pick
    _m = _SC_P2_RE.search(t)
    if not _m:
        return None
    _app = _m.group(1)
    _prog = _APP_ALIAS.get(_app, _app)
    _node = _sc_node_pick(t) or "workstation"
    try:
        _r = _sc_call("hc", {"machine": _node, "cmd": "run %s" % _prog})
    except Exception:
        return None
    if not isinstance(_r, dict) or _r.get("ok") is False:
        return None
    return {"say": "Otvara se **%s** na `%s`." % (_app, _node), "app": _app, "node": _node}

