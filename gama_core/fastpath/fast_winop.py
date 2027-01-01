"""Extracted from gama_harness (_fast_winop) into gama_core.fastpath.fast_winop; live harness context resolved at call time."""


def _fast_winop(harness, text, sid=None):
    h = harness
    _APP_ALIAS = h._APP_ALIAS
    _parse_winops = h._parse_winops
    _sess_deque = h._sess_deque
    emit_gama = h.emit_gama
    fleet_hc = h.fleet_hc
    ops = _parse_winops(text)
    if not ops or len(ops) > 4:
        return None
    if all(o[0] == "open" for o in ops) and len(ops) == 1:
        return None  # obicno otvaranje ide normalno
    traj = []
    lines = []
    for verb, app, mac in ops:
        if verb == "open":
            r = fleet_hc(mac, "open %s" % app, timeout=90)
            if not r.get("ok"):
                _ra = _APP_ALIAS.get(app.strip().lower(), app)
                r = fleet_hc(mac, "run %s" % _ra, timeout=90)
        else:
            r = fleet_hc(mac, "%s %s" % (verb, app), timeout=90)
        ok = bool(r.get("ok"))
        traj.append({"tool": "hc", "args": {"machine": mac, "cmd": (verb + " " + app) if verb != "open" else ("run " + app)}, "ok": ok,
                     "result": str(r.get("out"))[:120]})
        lines.append("- %s %s na %s: %s" % (verb, app, mac, "OK" if ok else "NIJE USPJELO"))
    say = "Izvršeno na remote:\n" + "\n".join(lines)
    try:
        emit_gama("🖐 winop fastpath")
        hist = _sess_deque(sid); hist.append({"role": "user", "content": text}); hist.append({"role": "assistant", "content": say})
    except Exception:
        pass
    return {"ok": True, "say": say, "steps": len(ops), "fastpath": "winop", "trajectory": traj}

