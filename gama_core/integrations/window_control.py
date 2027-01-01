"""Extracted from gama_harness (_window_control) into gama_core.integrations.window_control; live harness context resolved at call time."""


def _window_control(harness, op, title="", node=""):
    h = harness
    _canon_node_name = h._canon_node_name
    _is_local_target = h._is_local_target
    _window_control = h._window_control
    _window_local = h._window_local
    fleet_hc = h.fleet_hc
    time = h.time
    try:
        t = str(title or "").strip()
        _n = _canon_node_name(str(node or "").strip())
        _remote = bool(_n and not _is_local_target(_n))
        _op = str(op or "").strip().lower()
        if _op == "list":
            if _remote:
                return fleet_hc(_n, "windows", timeout=60)
            r = _window_local("list")
            out = str((r or {}).get("out") or "")
            wins = []
            for ln in out.splitlines():
                if "|" in ln:
                    i, _, ti = ln.partition("|")
                    if ti.strip():
                        wins.append({"id": i.strip(), "title": ti.strip()})
            return {"ok": True, "windows": wins, "node": _n or "local"}
        if not t:
            return {"ok": False, "err": "title/prog je obavezan"}
        if _op == "open":
            if _remote:
                return fleet_hc(_n, "open " + t, timeout=60)
            r = _window_local("open", t)
            time.sleep(0.6)
            l = _window_control("list")
            return {"ok": True, "ran": True, "node": _n or "local", "windows": l.get("windows") or [],
                    "out": str((r or {}).get("out") or "")[:200], "err": (r or {}).get("err")}
        if _remote:
            return fleet_hc(_n, _op + " " + t, timeout=60)
        r = _window_local(_op, t)
        ok = bool((r or {}).get("ok", True))
        return {"ok": ok, "op": _op, "title": t, "out": str((r or {}).get("out") or "").strip()[:300],
                "err": (r or {}).get("err")}
    except Exception as e:
        return {"ok": False, "err": "window: %s" % str(e)[:160]}

