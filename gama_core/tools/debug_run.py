"""Extracted from gama_harness (_debug_run) into gama_core.tools.debug_run; live harness context resolved at call time."""


def _debug_run(harness, args):
    """DEBUG_RUN_V1: run script under gama_debug (breakpoints/watch/locals/stack)."""
    h = harness
    _nt_in_roots = h._nt_in_roots
    json = h.json
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    __file__ = h.__file__
    a = args or {}
    path = str(a.get("path") or "")
    rp = _nt_in_roots(path)
    if not rp or not os.path.isfile(rp):
        return {"ok": False, "err": "path not allowed or does not exist: %s" % path[:200]}
    dbg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gama_debug.py")
    if not os.path.isfile(dbg):
        return {"ok": False, "err": "gama_debug.py not found"}
    bps = a.get("breakpoints") if a.get("breakpoints") is not None else a.get("bp")
    if isinstance(bps, str):
        bps = [x for x in bps.replace(",", " ").split() if x]
    bps = bps or []
    watch = a.get("watch") or []
    if isinstance(watch, str):
        watch = [x for x in watch.replace(",", " ").split() if x]
    try:
        max_hits = max(1, min(100, int(a.get("max_hits") or 10)))
    except Exception:
        max_hits = 10
    try:
        tmo = max(5, min(120, int(a.get("timeout") or 30)))
    except Exception:
        tmo = 30
    argv = [sys.executable, dbg, rp, "--json", "--bp", ",".join(str(x) for x in bps),
            "--watch", ",".join(str(x) for x in watch), "--max-hits", str(max_hits)]
    extra = a.get("args") or []
    if isinstance(extra, list) and extra:
        argv += ["--"] + [str(x) for x in extra]
    try:
        pr = subprocess.run(argv, capture_output=True, text=True, timeout=tmo,
                            cwd=os.path.dirname(rp) or None)
        out = (pr.stdout or "").strip()
        try:
            d = json.loads(out)
        except Exception:
            d = {"ok": False, "err": "debug json parse: %s" % ((out or pr.stderr or "")[:300])}
        if pr.returncode != 0 and d.get("ok"):
            d["ok"] = False
        d["rc"] = pr.returncode
        return d
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "debug timeout (%ds)" % tmo, "timeout": True}
    except Exception as e:
        return {"ok": False, "err": "debug_run: %s" % str(e)[:200]}

