"""Extracted from gama_harness (gama_review_gate_v2); live harness context resolved at call time."""


def review_gate_v2(harness, text, out):
    """REVIEW_GATE_V2: code changes -> gama_review.py pipeline. Returns True if the gate ran."""
    h = harness
    WORKDIR = h.WORKDIR
    _RG2_ASYNC_LAST = h._RG2_ASYNC_LAST
    _RG2_ASYNC_LOCK = h._RG2_ASYNC_LOCK
    _RG2_ASYNC_SEM = h._RG2_ASYNC_SEM
    _RG2_PATCH_DIR = h._RG2_PATCH_DIR
    _gate_fail = h._gate_fail
    _gate_git_diff = h._gate_git_diff
    _gate_touched_paths = h._gate_touched_paths
    _profile = h._profile
    _rg2_autofix = h._rg2_autofix
    _rg2_compact = h._rg2_compact
    _rg2_is_code = h._rg2_is_code
    _rg2_mode = h._rg2_mode
    _rg2_patch_from_changes = h._rg2_patch_from_changes
    _rg2_run_bounded = h._rg2_run_bounded
    _rg2_timeout = h._rg2_timeout
    _rg2_turn_changes = h._rg2_turn_changes
    _traj_tests_after_last_change = h._traj_tests_after_last_change
    log = h.log
    os = h.os
    threading = h.threading
    time = h.time
    try:
        _mode = _rg2_mode()
    except Exception:
        _mode = "warn"
    if _mode == "off" or not isinstance(out, dict):
        return False
    if str(out.get("mode") or "") == "plan":
        return False
    if _profile() == "general" and str(os.environ.get("GAMA_REVIEW_GENERAL", "0")).lower() not in ("1", "true", "on", "yes"):
        out["review"] = {"verdict": "skipped", "findings": [], "degraded": False, "ms": 0,
                         "mode": _mode, "pipeline": "gama_review.py", "source": "general_profile",
                         "reason": "general_fast"}
        return True
    _t0 = time.time()
    # review gate is redundant verification; skip it (save ~15s) and record the reason.
    try:
        if _traj_tests_after_last_change(out):
            out["review"] = {"verdict": "skipped", "findings": [], "degraded": False, "ms": 0,
                             "mode": _mode, "pipeline": "gama_review.py", "source": "tests_passed",
                             "reason": "tests_passed_after_last_change"}
            out["review_gate"] = "skipped"
            log("REVIEW_GATE_V2 skipped(tests_passed_after_last_change) mode=%s" % _mode)
            return True
    except Exception:
        pass
    _files = _rg2_turn_changes()
    _src = "manifest"
    if _files:
        _patch = _rg2_patch_from_changes(_files)
        _file_map = {}
        for _f in _files:
            _file_map[_f["path"].lstrip("/")] = _f["path"]
            _file_map[_f["path"]] = _f["path"]
    else:
        _paths = [_p for _p in _gate_touched_paths(out) if _rg2_is_code(_p)]
        if not _paths:
            return False
        _patch = _gate_git_diff(_paths)
        _src = "git"
        _file_map = {}
        for _p in _paths:
            _file_map[_p.lstrip("/")] = _p
            _file_map[_p] = _p
    if not str(_patch or "").strip():
        out["review"] = {"verdict": "skipped", "findings": [], "degraded": False,
                         "ms": int((time.time() - _t0) * 1000), "mode": _mode,
                         "pipeline": "gama_review.py", "source": _src,
                         "reason": "no diff"}
        return True
    _pf = ""
    try:
        os.makedirs(_RG2_PATCH_DIR, exist_ok=True)
        _pf = os.path.join(_RG2_PATCH_DIR, "reviewv2_%d_%d.patch" % (int(time.time()), os.getpid()))
        with open(_pf, "w", encoding="utf-8") as _fh:
            _fh.write(_patch)
    except Exception as _we:
        out["review"] = {"verdict": "degraded", "findings": [], "degraded": True,
                         "ms": int((time.time() - _t0) * 1000), "mode": _mode,
                         "pipeline": "gama_review.py", "source": _src,
                         "err": "patch: %s" % str(_we)[:160]}
        return True
    _pf_keep = False  # REVIEW_GATE_V2_ASYNC_PATCH_FIX: async thread owns patch cleanup
    try:  # REVIEW_GATE_V2_CAP: sinhroni review max 15s (ne blokira /chat do 120s)
        try:
            _cap = float(os.environ.get("GAMA_REVIEW_PIPELINE_SYNC_CAP", "15") or 15)
        except Exception:
            _cap = 15.0
        _cap = max(3.0, min(30.0, _cap))
        _tmo = max(3, min(int(_rg2_timeout()), int(_cap)))
        # REVIEW_GATE_ASYNC_WARN_V1: warn = ne blokira odgovor -> review u pozadini.
        _async_ok = False
        try:
            _async_ok = (_mode != "enforce") and (
                str(os.environ.get("GAMA_REVIEW_ASYNC_WARN", "1")).strip().lower()
                not in ("0", "false", "off", "no"))
        except Exception:
            _async_ok = False
        if _async_ok:
            if _RG2_ASYNC_SEM.acquire(blocking=False):
                def _rg2_bg(_pf=_pf, _src=_src, _mode=_mode, _cap=_cap, _tmo=_tmo):
                    try:
                        _r = _rg2_run_bounded({"repo": WORKDIR, "patch": _pf, "base": "HEAD",
                                               "fail_on": "none", "timeout": _tmo}, _cap)
                        _fnd = _rg2_compact((_r.get("findings") or []) if isinstance(_r, dict) else [])
                        _sev = {_s: sum(1 for _f in _fnd if _f["severity"] == _s) for _s in ("P0", "P1", "P2")}
                        try:
                            with _RG2_ASYNC_LOCK:
                                _RG2_ASYNC_LAST["last"] = {"ts": time.time(), "source": _src,
                                                           "findings": len(_fnd), "sev": _sev,
                                                           "degraded": bool(isinstance(_r, dict) and _r.get("degraded")),
                                                           "timeout": bool(isinstance(_r, dict) and _r.get("_timeout"))}
                        except Exception:
                            pass
                        log("REVIEW_GATE_V2_ASYNC done src=%s findings=%d P0=%d P1=%d P2=%d degraded=%s timeout=%s" % (
                            _src, len(_fnd), _sev["P0"], _sev["P1"], _sev["P2"],
                            bool(isinstance(_r, dict) and _r.get("degraded")),
                            bool(isinstance(_r, dict) and _r.get("_timeout"))))
                    except Exception as _bge:
                        log("REVIEW_GATE_V2_ASYNC err: %s" % str(_bge)[:160], "warn")
                    finally:
                        try:
                            os.remove(_pf)
                        except Exception:
                            pass
                        try:
                            _RG2_ASYNC_SEM.release()
                        except Exception:
                            pass
                threading.Thread(target=_rg2_bg, daemon=True).start()
                _pf_keep = True
                out["review"] = {"verdict": "pending", "findings": [], "degraded": False, "ms": 0,
                                 "mode": _mode, "pipeline": "gama_review.py", "source": _src,
                                 "async": True}
                out["review_gate"] = "warn_async"
                log("REVIEW_GATE_V2_ASYNC: warn review u pozadini (ne blokira odgovor) src=%s" % _src)
                return True
            out["review"] = {"verdict": "skipped", "findings": [], "degraded": False, "ms": 0,
                             "mode": _mode, "pipeline": "gama_review.py", "source": _src,
                             "reason": "async_busy"}
            out["review_gate"] = "skipped"
            try:
                os.remove(_pf)
            except Exception:
                pass
            log("REVIEW_GATE_V2_ASYNC: busy -> skipped (ne cekamo)")
            return True
        _res = _rg2_run_bounded({"repo": WORKDIR, "patch": _pf, "base": "HEAD",
                                 "fail_on": ("P0" if _mode == "enforce" else "none"),
                                 "timeout": _tmo}, _cap)
    finally:
        if not _pf_keep:
            try:
                os.remove(_pf)
            except Exception:
                pass
    if isinstance(_res, dict) and _res.get("_timeout"):
        out["review"] = {"verdict": "skipped", "findings": [], "degraded": False,
                         "ms": int((time.time() - _t0) * 1000), "mode": _mode,
                         "pipeline": "gama_review.py", "source": _src,
                         "reason": "skipped(timeout)", "timeout_s": _cap}
        out["review_gate"] = "skipped"
        log("REVIEW_GATE_V2 skipped(timeout) cap=%.1fs src=%s" % (_cap, _src), "warn")
        return True
    _fnd = _rg2_compact(_res.get("findings") or [], _file_map)
    _sev = {_s: sum(1 for _f in _fnd if _f["severity"] == _s) for _s in ("P0", "P1", "P2")}
    _degraded = bool(_res.get("degraded") or _res.get("timeout") or (_res.get("err") and not _fnd))
    if _degraded and not _fnd:
        _verdict = "degraded"
    elif _sev["P0"]:
        _verdict = "block" if _mode == "enforce" else "warn"
    elif _fnd:
        _verdict = "warn"
    else:
        _verdict = "pass"
    _ms = int(_res.get("ms") or _res.get("wall_ms") or int((time.time() - _t0) * 1000))
    _rev = {"verdict": _verdict, "findings": _fnd, "degraded": _degraded, "ms": _ms,
            "mode": _mode, "pipeline": "gama_review.py", "source": _src,
            "summary": _sev, "files": [str(_f["path"]) for _f in _files][:10]}
    if _res.get("err"):
        _rev["err"] = str(_res.get("err"))[:200]
    out["review"] = _rev
    # compatibility with old REVIEW_GATE_V1 fields (informational)
    out["review_gate"] = {"pass": "pass", "warn": "block", "block": "block",
                          "degraded": "unavailable", "skipped": "skipped"}.get(_verdict, _verdict)
    if _fnd:
        out["review_findings"] = "; ".join(
            "%s %s:%s %s" % (_f["severity"], os.path.basename(_f.get("path") or _f["file"]),
                             _f["line"], _f["issue"]) for _f in _fnd[:8])[:1200]
    log("REVIEW_GATE_V2 %s mode=%s src=%s files=%d findings=%d degraded=%s ms=%d" % (
        _verdict, _mode, _src, len(_files), len(_fnd), _degraded, _ms))
    if _verdict == "block":
        out["ok"] = False
        out["verified"] = False
        _gate_fail(out, "review_block")
        _p0 = "\n".join("- %s:%s %s" % (_f.get("path") or _f["file"], _f["line"], _f["issue"])
                        for _f in _fnd if _f["severity"] == "P0")
        out["say"] = (str(out.get("say") or "").rstrip()
                      + "\n\n\u26a0\ufe0f Review gate (P0):\n" + (_p0 or "P0 nalaz")[:1200]).strip()
    _af = _rg2_autofix(_fnd, _file_map)
    if _af:
        _rev["autofix"] = _af
    return True


