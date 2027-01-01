"""Extracted from gama_harness (_sc_p1_screenshot) into gama_core.media.sc_p1_screenshot; live harness context resolved at call time."""


def _sc_p1_screenshot(harness, t, raw=None):
    h = harness
    _SC_P1_ASK_RE = h._SC_P1_ASK_RE
    _SC_P1_RE = h._SC_P1_RE
    _re = h._re
    _sc_call = h._sc_call
    _sc_node_pick = h._sc_node_pick
    _sc_shot_file = h._sc_shot_file
    if not _SC_P1_RE.search(t):
        return None
    if _SC_P1_ASK_RE.search(t):
        return None
    _node = _sc_node_pick(t)
    _imper = bool(_re.search(r"\b(?:de|daj|napravi|snimi|uslikaj|posalji|posali|uzmi|treba|hocu|zelim)\b", t))
    if not _imper:
        _imper = bool(_re.fullmatch(r"\s*(?:skrin\w*|screenshot|screen\s?shot|snimak\s+ekrana|snimi\s+ekran)\s*", t))
    if not (_node or _imper):
        return None
    _node = _node or "workstation"
    _fp = ""
    for _cmd in ("screenshot", "shot_fast", "screenshot_b64"):
        try:
            _r = _sc_call("hc", {"machine": _node, "cmd": _cmd})
        except Exception:
            _r = None
        if isinstance(_r, dict) and _r.get("ok") is not False:
            _fp = _sc_shot_file(_r, _node)
            if _fp:
                break
    if not _fp:
        return None
    return {"say": "**Screenshot — %s**\n\n[FILE: %s]" % (_node, _fp),
            "file": _fp, "node": _node}

