"""Extracted from gama_harness (usage_stats) into gama_core.runtime.usage_stats; live harness context resolved at call time."""


def usage_stats(harness, args):
    """USAGE_STATS_V1: gama_stats.py (JSON) — usage/cost po engine/model/day/tool."""
    h = harness
    WORKDIR = h.WORKDIR
    json = h.json
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    time = h.time
    _a = args if isinstance(args, dict) else {}
    try:
        _days = int(_a.get("days") or 1)
    except Exception:
        _days = 1
    _days = max(1, min(365, _days))
    _by = str(_a.get("by") or "engine").strip().lower().replace(" ", "")
    _dims = [d for d in _by.split(",") if d]
    _valid = ("day", "model", "engine", "tool")
    if not _dims or any(d not in _valid for d in _dims):
        return {"ok": False, "err": "--by must be %s" % "|".join(_valid), "by": _by}
    _cmd = [sys.executable, os.path.join(WORKDIR, "gama_stats.py"),
            "--days", str(_days), "--by", ",".join(_dims), "--json"]
    _t0 = time.time()
    try:
        _p = subprocess.run(_cmd, capture_output=True, text=True, timeout=60,
                            cwd=WORKDIR, errors="replace")
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "timeout", "days": _days, "by": _dims, "ms": 60000}
    except Exception as _e:
        return {"ok": False, "err": "gama_stats: %s" % str(_e)[:200], "days": _days, "by": _dims}
    try:
        _out = json.loads(_p.stdout or "")
    except Exception:
        _out = None
    if not isinstance(_out, dict):
        return {"ok": False,
                "err": "gama_stats did not return JSON (rc=%s): %s" % (
                    _p.returncode, str(_p.stderr or _p.stdout or "")[-300:]),
                "exit_code": _p.returncode, "days": _days, "by": _dims,
                "ms": int((time.time() - _t0) * 1000)}
    _out = dict(_out)
    _out["ok"] = True
    _out["days"] = _days
    _out["by"] = _dims
    _out["exit_code"] = _p.returncode
    _out["ms"] = int((time.time() - _t0) * 1000)
    return _out

