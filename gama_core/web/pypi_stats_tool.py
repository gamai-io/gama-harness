"""Extracted from gama_harness (_pypi_stats_tool) into gama_core.web.pypi_stats_tool; live harness context resolved at call time."""


def _pypi_stats_tool(harness, args):
    """PYPI_STATS_TOOL_V1: nasi PyPI paketi downloadi (cache 6h, inace skripta)."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    sys = h.sys
    time = h.time
    try:
        _days = int((args or {}).get("days") or 5)
    except Exception:
        _days = 5
    _md = "workspace/_pypi_stats_last5.md" if _days == 5 else ("workspace/_pypi_stats_last%d.md" % _days)
    try:
        if os.path.isfile(_md) and (time.time() - os.path.getmtime(_md)) < 6 * 3600:
            _txt = open(_md, encoding="utf-8").read()
            return {"ok": True, "days": _days, "cached": True, "say": _txt[:5000], "text": _txt[:8000]}
    except Exception:
        pass
    try:
        import subprocess as _sp
        _r = _sp.run([sys.executable, os.path.join(WORKDIR, "gama_pypi_stats.py"), "--days", str(_days)],
                     capture_output=True, text=True, timeout=90)
        _txt = (_r.stdout or "").strip()
        if _r.returncode == 0 and _txt:
            try:
                with open(_md, "w", encoding="utf-8") as _f:
                    _f.write(_txt)
            except Exception:
                pass
            return {"ok": True, "days": _days, "cached": False, "say": _txt[:5000], "text": _txt[:8000]}
        return {"ok": False, "err": "pypi_stats: " + str((_r.stderr or _r.stdout) or "nema izlaza")[:300], "days": _days}
    except Exception as _e:
        return {"ok": False, "err": "pypi_stats: %s" % str(_e)[:200], "days": _days}

