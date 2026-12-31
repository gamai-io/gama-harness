"""Extracted from gama_harness (gama_nt3_sched_exec); live harness context resolved at call time."""


def nt3_sched_exec_job(harness, _j, _preclaimed=False):
    """SCHED_EXEC_V2: run one job action under its saved toolset; optional timeout_s; return (ok, text, ms)."""
    h = harness
    _MISSING = h._MISSING
    _NT3_SCHED_ACTIVE = h._NT3_SCHED_ACTIVE
    _NT3_SCHED_ACTIVE_LOCK = h._NT3_SCHED_ACTIVE_LOCK
    _TOOLSET_V = h._TOOLSET_V
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _nt3_sched_log = h._nt3_sched_log
    exec_tool = h.exec_tool
    run_agent = h.run_agent
    threading = h.threading
    time = h.time
    try:
        _name = str((_j or {}).get("name") or "")
    except Exception as _ne:
        return False, "invalid job: %s" % str(_ne)[:200], 0
    _t0 = time.time()
    with _NT3_SCHED_ACTIVE_LOCK:
        if not _preclaimed:
            if _name in _NT3_SCHED_ACTIVE:
                return False, "already running", 0
            _NT3_SCHED_ACTIVE.add(_name)
    _box = {}
    def _runner():
        _r = None
        try:
            _r = None
            _tok_jt = None
            _PPjob = None
            _tok_pp_job = None
            try:
                import gama_permission_profiles as _PPjob
                if isinstance(_j.get("profile"), dict):
                    _tok_pp_job = _PPjob.set_active_profile(_j.get("profile"))
            except Exception:
                _PPjob = None
            _prev_raw_jt = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
            try:
                if "tools" in _j:
                    _jt = _j.get("tools")
                    _jt_names = set(str(x) for x in _jt) if isinstance(_jt, (list, tuple)) and _jt else {"__none__"}
                    _tok_jt = _TOOLSET_V.set(set(_jt_names))
                    try:
                        _TOOLSPEC_TLS.raw = sorted(_jt_names)
                    except Exception:
                        pass
                try:
                    if _j.get("tool"):
                        _r = exec_tool(str(_j.get("tool")), _j.get("args") if isinstance(_j.get("args"), dict) else {})
                    else:
                        _r = run_agent(str(_j.get("text") or ""), sid="schedule-%s" % _name, max_steps=12)
                except Exception as _e:
                    _r = {"ok": False, "err": str(_e)[:200]}
            finally:
                if _tok_jt is not None:
                    try:
                        _TOOLSET_V.reset(_tok_jt)
                    except Exception:
                        pass
                try:
                    if _prev_raw_jt is _MISSING:
                        try:
                            delattr(_TOOLSPEC_TLS, "raw")
                        except Exception:
                            pass
                    else:
                        _TOOLSPEC_TLS.raw = _prev_raw_jt
                except Exception:
                    pass
                try:
                    if _PPjob is not None and _tok_pp_job is not None:
                        _PPjob.reset_active_profile(_tok_pp_job)
                except Exception:
                    pass
            with _NT3_SCHED_ACTIVE_LOCK:
                _NT3_SCHED_ACTIVE.discard(_name)
            _box["r"] = _r
        except Exception as _e:
            _r = {"ok": False, "err": str(_e)[:200]}
        finally:
            with _NT3_SCHED_ACTIVE_LOCK:
                _NT3_SCHED_ACTIVE.discard(_name)
            _box["r"] = _r
    _th = threading.Thread(target=_runner, daemon=True, name="sched-job-%s" % _name)
    _th.start()
    _to_s = 0.0
    try:
        _to_s = float(_j.get("timeout_s") or 0)
    except Exception:
        _to_s = 0.0
    if _to_s > 0:
        _th.join(_to_s)
        if _th.is_alive():
            _r = {"ok": False, "err": "timeout after %ss" % int(_to_s), "timeout": True}
        else:
            _r = _box.get("r")
    else:
        _th.join()
        _r = _box.get("r")
    _ok = bool((_r or {}).get("ok")) if isinstance(_r, dict) else False
    try:  # SCHED_TOOLSET_TRUTH_V1: a job without a toolset must not report "ok"
        if isinstance(_r, dict):
            _rt = (_r.get("trajectory") or []) if isinstance(_r.get("trajectory"), list) else []
            _den = [t for t in _rt if isinstance(t, dict) and str(t.get("blocked") or "") in ("toolset", "denied")]
            if _den and not any(isinstance(t, dict) and t.get("ok") for t in _rt):
                _ok = False
                _r = dict(_r)
                _r["ok"] = False
                _r["err"] = "toolset_denied: posao nema dozvoljene alate (dodaj tools pri zakazivanju)"
    except Exception:
        pass
    _txt = ""
    if isinstance(_r, dict):
        _txt = str(_r.get("say") or _r.get("text") or _r.get("answer") or _r.get("out") or _r.get("err") or "")
    _ms = int((time.time() - _t0) * 1000)
    _nt3_sched_log("JOB %s ok=%s ms=%d %s" % (_name, _ok, _ms, _txt[:300].replace("\n", " ")))
    try:
        import gama_inbox as _IB3
        _IB3.queue("⏱ schedule %s: %s" % (_name, _txt[:400] or ("ok" if _ok else "fail")), kind="schedule")
    except Exception:
        pass
    return _ok, _txt, _ms


