"""Extracted from gama_harness (gama_fast_gui); live harness context resolved at call time."""


def fast_gui(harness, node, app, txt):
    h = harness
    APP_ALIASES = h.APP_ALIASES
    _node_titles = h._node_titles
    _verify_branch = h._verify_branch
    emit_gama = h.emit_gama
    fleet_hc = h.fleet_hc
    time = h.time
    try:
        emit_gama("🔧 hc %s: open %s" % (node, app))
    except Exception:
        pass
    _known = bool(APP_ALIASES.get((app or "").lower()))
    pre = None if _known else _node_titles(node)
    app_used = app

    def _reverify():
        try:
            _al = APP_ALIASES.get((app_used or "").lower(), [app_used]) or [app_used]
            _ts = [t.lower() for t in _node_titles(node)]
            return any(any(a and a in t for a in _al) for t in _ts)
        except Exception:
            return False

    r = _verify_branch(node, "open " + app, fleet_hc(node, "open " + app, timeout=60), pre)
    if not r.get("ok"):
        for alt in ("run " + app, "run " + app + ".exe"):
            ra = fleet_hc(node, alt, timeout=60)
            if ra.get("ok"):
                app_used = app
                r = {"ok": True, "verified": _reverify(), "err": ra.get("err"), "via": alt}
                break
    if not r.get("ok"):
        _lmap = {"zbroj": ["xcalc", "galculator", "gnome-calculator", "kcalc"],
                 "calculator": ["xcalc", "galculator", "gnome-calculator", "kcalc"],
                 "kalkulator": ["xcalc", "galculator", "gnome-calculator", "kcalc"],
                 "notepad": ["mousepad", "gedit", "leafpad"], "paint": ["mspaint", "kolourpaint"]}
        for _c in _lmap.get((app or "").lower(), []):
            ra = fleet_hc(node, "run " + _c, timeout=60)
            if ra.get("ok"):
                app_used = _c
                r = {"ok": True, "verified": _reverify(), "err": ra.get("err"), "via": "run " + _c}
                break
    typed = False
    if txt and r.get("verified"):
        try:
            fleet_hc(node, "activate " + app_used, timeout=30)
            time.sleep(0.6)
            typed = bool(fleet_hc(node, "type " + txt, timeout=60).get("ok"))
        except Exception:
            pass
    v = " [verified]" if r.get("verified") else (" [NEVERIFIED]" if "verify_windows" in r else "")
    if r.get("ok"):
        say = "Otvoren %s @%s%s%s" % (app_used, node, v, ("; ukucano: " + txt) if typed else "")
    else:
        say = "Greska otvaranja %s @%s: %s" % (app, node, r.get("err"))
    return {"ok": bool(r.get("ok")), "say": say, "steps": 1, "fastpath": "gui",
            "trajectory": [{"tool": "hc:" + node, "args": {"cmd": "open " + app}, "ok": bool(r.get("ok"))}]}


