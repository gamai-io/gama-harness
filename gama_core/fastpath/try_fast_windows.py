"""Extracted from gama_harness (try_fast_windows) into gama_core.fastpath.try_fast_windows; live harness context resolved at call time."""


def try_fast_windows(harness, text):
    """ROUT05_WINDOWS_V1 (2026-10-21): 'windows / window list (on) <machine>' -> HC windows, timeout 10s.
    Before this the query went to fast-chat ("I can't know that") or hung for 180s."""
    h = harness
    IS_SELF_localnode = h.IS_SELF_localnode
    _SELF_HOSTNAME = h._SELF_HOSTNAME
    _canon_node_name = h._canon_node_name
    _fastpath_off = h._fastpath_off
    _folda = h._folda
    _is_local_target = h._is_local_target
    _re = h._re
    _windows_names = h._windows_names
    fleet_hc = h.fleet_hc
    hc = h.hc
    node_hits = h.node_hits
    time = h.time
    if _fastpath_off():
        return None
    try:
        t = _folda(str(text or "").lower())
        if not _re.search(r'\b(prozor\w*|windows|winlist|lista prozora|otvoreni prozori)\b', t):
            return None
        if _re.search(r'\b(otvori|zatvori|aktiviraj|fokusiraj|prikazi|prika\u017ei|klikni|ukucaj|snimi)\b', t):
            return None
        _hits = node_hits(text)
        node = _canon_node_name(_hits[0] if _hits else (("localnode" if IS_SELF_localnode else _SELF_HOSTNAME) or "localnode"))
        _t0 = time.time()
        try:
            if _is_local_target(node):
                r = hc("windows", timeout=10)
            else:
                r = fleet_hc(node, "windows", timeout=10)
        except Exception as _we:
            return {"ok": False, "node": node, "fastpath": "windows", "engine": "hc",
                    "say": "Windows on **%s**: error (%s)" % (node, str(_we)[:100]),
                    "windows": [], "err": str(_we)[:120]}
        _names = _windows_names(r)
        _err = str((r or {}).get("err") or "") if isinstance(r, dict) else ""
        if not _names and (_err or not bool((r or {}).get("ok", True))):
            _emsg = _err or "bez odgovora (timeout 10s)"
            return {"ok": False, "node": node, "fastpath": "windows", "engine": "hc",
                    "say": "Prozori na **%s**: %s" % (node, _emsg[:160]),
                    "windows": [], "err": _emsg[:160], "ms": int((time.time() - _t0) * 1000)}
        if _names:
            say = "**Prozori na %s** (%d):\n" % (node, len(_names)) + "\n".join("- %s" % n for n in _names[:25])
        else:
            say = "Na **%s** nema otvorenih prozora." % node
        return {"ok": True, "node": node, "fastpath": "windows", "engine": "hc",
                "say": say, "windows": _names[:25], "ms": int((time.time() - _t0) * 1000),
                "trajectory": [{"tool": "hc", "args": {"host": node, "cmd": "windows"}, "ok": True}]}
    except Exception:
        return None

