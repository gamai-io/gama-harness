"""Extracted from gama_harness (gama_review_run); live harness context resolved at call time."""


def review_run(harness, args):
    """REVIEW_RUN_V1: gama_review.py (diff -> P0/P1/P2) as subprocess, without shell=True."""
    h = harness
    WORKDIR = h.WORKDIR
    _data_root = h._data_root
    _re = h._re
    _review_repo_default = h._review_repo_default
    _wire_ok = h._wire_ok
    json = h.json
    log = h.log
    os = h.os
    subprocess = h.subprocess
    sys = h.sys
    time = h.time
    _a = args if isinstance(args, dict) else {}
    _t0 = time.time()
    _repo = _wire_ok(_a.get("repo") or _review_repo_default(), must_dir=True)
    try:
        log("REVIEW_REPO_V1: repo=%s (izvor=%s)" % (_repo, "args" if _a.get("repo") else "auto"))
    except Exception:
        pass
    if not _repo:
        return {"ok": False, "err": "repository not allowed or does not exist: %s" % str(_a.get("repo"))[:200],
                "findings": [], "ms": 0, "exit_code": None}
    _base = str(_a.get("base") or "HEAD").strip() or "HEAD"
    if not _re.match(r"^[A-Za-z0-9._/@^~\-]{1,120}$", _base):
        return {"ok": False, "err": "base is not a valid ref", "findings": [], "ms": 0, "exit_code": None}
    _fo = str(_a.get("fail_on") or "none").strip().upper().replace(" ", "")
    _fo = {"P0,P1": "P0,P1", "P0": "P0", "P1": "P1", "NONE": "none"}.get(_fo, "none")
    try:
        _tmo = int(_a.get("timeout") or 150)
    except Exception:
        _tmo = 150
    _tmo = max(10, min(600, _tmo))
    _patch = None
    if _a.get("patch"):
        _patch = _wire_ok(_a.get("patch"))
        if not _patch or os.path.isdir(_patch):
            return {"ok": False, "err": "patch file not allowed: %s" % str(_a.get("patch"))[:200],
                    "findings": [], "ms": 0, "exit_code": None}
    _tmpd = os.path.join(_data_root(), "out")
    try:
        os.makedirs(_tmpd, exist_ok=True)
    except Exception:
        _tmpd = "/tmp"
    _json_out = os.path.join(_tmpd, "review_%d_%d.json" % (int(time.time()), os.getpid()))
    _cmd = [sys.executable, os.path.join(WORKDIR, "gama_review.py"),
            "--repo", _repo, "--base", _base, "--fail-on", _fo,
            "--timeout", str(min(300, _tmo)), "--json", _json_out, "--quiet"]
    if _patch:
        _cmd += ["--patch", _patch]
    try:
        _p = subprocess.run(_cmd, capture_output=True, text=True, timeout=_tmo,
                            cwd=WORKDIR, errors="replace")
        _rc, _so, _se = _p.returncode, _p.stdout or "", _p.stderr or ""
    except subprocess.TimeoutExpired:
        return {"ok": False, "err": "timeout (%ss)" % _tmo, "repo": _repo, "findings": [], "coverage": None,
                "degraded": True, "ms": int((time.time() - _t0) * 1000),
                "exit_code": 124, "timeout": True}
    except Exception as _e:
        return {"ok": False, "err": "gama_review: %s" % str(_e)[:200], "findings": [],
                "coverage": None, "degraded": True,
                "ms": int((time.time() - _t0) * 1000), "exit_code": None}
    _rep = None
    try:
        with open(_json_out, "r", encoding="utf-8") as _f:
            _rep = json.load(_f)
    except Exception:
        _rep = None
    try:
        os.remove(_json_out)
    except Exception:
        pass
    if not isinstance(_rep, dict):
        return {"ok": False, "err": "gama_review did not return JSON: %s" % str(_se or _so)[-300:],
                "findings": [], "coverage": None, "degraded": True,
                "ms": int((time.time() - _t0) * 1000), "exit_code": _rc}
    _fnd = _rep.get("findings") or []
    _cov = _rep.get("coverage")
    _no_diff = (not _fnd) and (_cov in (0, 0.0, None) or str(_cov) == "0")
    if _no_diff and _rep.get("ok"):
        return {"ok": False, "err": "no diff for review (coverage=0)", "findings": [],
                "count": 0, "coverage": _cov, "degraded": True,
                "ms": int((time.time() - _t0) * 1000), "exit_code": _rc,
                "repo": _repo, "base": _base}
    return {"ok": bool(_rep.get("ok")), "findings": _fnd, "count": len(_fnd),
            "summary": _rep.get("summary"), "coverage": _rep.get("coverage"),
            "degraded": bool(_rep.get("degraded")),
            "ms": int(_rep.get("elapsed_ms") or int((time.time() - _t0) * 1000)),
            "wall_ms": int((time.time() - _t0) * 1000), "exit_code": _rc,
            "gate": _rep.get("gate"), "reviewers": _rep.get("reviewers"),
            "base": _base, "repo": _repo, "patch": _patch}


