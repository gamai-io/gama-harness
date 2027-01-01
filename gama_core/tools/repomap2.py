"""Extracted from gama_harness (_repomap2) into gama_core.tools.repomap2; live harness context resolved at call time."""


def _repomap2(harness, path=None, query="", budget=4000, timeout=30.0):
    """Run gama_repomap2.py --json. Returns a normalized dict or None (fallback signal)."""
    h = harness
    WORKDIR = h.WORKDIR
    _RM2_MOD = h._RM2_MOD
    json = h.json
    log = h.log
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    time = h.time
    root = str(path or os.path.join(WORKDIR))
    if not os.path.isfile(_RM2_MOD):
        return None
    _t0 = time.time()
    try:
        _pr = subprocess.run([sys.executable, "-u", _RM2_MOD, "--root", root,
                              "--query", str(query or ""), "--budget", str(int(budget or 4000)),
                              "--json"],
                             capture_output=True, text=True, timeout=float(timeout))
    except Exception as _e:
        log("REPOMAP2_V1 greska: %s" % str(_e)[:140], "warning")
        return None
    if _pr.returncode != 0:
        log("REPOMAP2_V1 rc=%s err=%s" % (_pr.returncode, str(_pr.stderr or "")[:160]), "warning")
        return None
    try:
        _d = json.loads(_pr.stdout or "{}")
    except Exception as _e:
        log("REPOMAP2_V1 json: %s" % str(_e)[:140], "warning")
        return None
    if not isinstance(_d, dict) or "map" not in _d:
        return None
    return {"ok": True, "map": _d.get("map") or "",
            "top": _d.get("top_symbols") or [],
            "files": int(_d.get("files_included") or 0),
            "included": _d.get("included") or [],
            "tokens": int(_d.get("used_tokens_est") or 0),
            "ms": int(_d.get("ms") or int((time.time() - _t0) * 1000)),
            "root": _d.get("root") or root, "query": _d.get("query") or query,
            "budget": int(_d.get("budget_tokens") or budget),
            "symbols": int(_d.get("symbols_total") or 0),
            "scanned": int(_d.get("files_scanned") or 0),
            "has_harness": bool(_d.get("includes_gama_harness_py")),
            "engine": "repomap2"}

