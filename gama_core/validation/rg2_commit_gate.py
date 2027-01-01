"""Extracted from gama_harness (_rg2_commit_gate) into gama_core.validation.rg2_commit_gate; live harness context resolved at call time."""


def _rg2_commit_gate(harness, repo):
    """REVIEW_GATE_V2 before git commit: returns dict (blocked=True when enforce + P0), or None."""
    h = harness
    _rg2_compact = h._rg2_compact
    _rg2_mode = h._rg2_mode
    _rg2_timeout = h._rg2_timeout
    log = h.log
    review_run = h.review_run
    time = h.time
    try:
        _mode = _rg2_mode()
    except Exception:
        _mode = "warn"
    if _mode == "off":
        return None
    _t0 = time.time()
    try:
        _res = review_run({"repo": repo, "base": "HEAD",
                           "fail_on": ("P0" if _mode == "enforce" else "none"),
                           "timeout": _rg2_timeout()})
    except Exception as _e:
        return {"verdict": "degraded", "findings": [], "degraded": True,
                "ms": int((time.time() - _t0) * 1000), "mode": _mode,
                "err": str(_e)[:160], "blocked": False}
    _fnd = _rg2_compact(_res.get("findings") or [])
    _p0 = [_f for _f in _fnd if _f["severity"] == "P0"]
    _verdict = ("block" if (_p0 and _mode == "enforce") else
                ("warn" if _fnd else ("degraded" if _res.get("degraded") else "pass")))
    _rev = {"verdict": _verdict, "findings": _fnd,
            "degraded": bool(_res.get("degraded")), "ms": int(_res.get("ms") or 0),
            "mode": _mode, "pipeline": "gama_review.py", "blocked": bool(_p0 and _mode == "enforce")}
    log("REVIEW_GATE_V2 commit %s repo=%s findings=%d blocked=%s" % (
        _verdict, repo, len(_fnd), _rev["blocked"]))
    return _rev

