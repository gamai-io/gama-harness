"""Extracted from gama_harness (gama_nt3_sched_tick); live harness context resolved at call time."""


def nt3_sched_tick(harness):
    """NATIVE_TOOLS_3_V1: execute due jobs (run_agent or exec_tool), write log+inbox."""
    h = harness
    WORKDIR = h.WORKDIR
    _MCPM = h._MCPM
    _MCPM_SENTINEL = h._MCPM_SENTINEL
    _NT3_SCHED = h._NT3_SCHED
    _NT3_SCHED_ACTIVE = h._NT3_SCHED_ACTIVE
    _NT3_SCHED_ACTIVE_LOCK = h._NT3_SCHED_ACTIVE_LOCK
    _NT3_SCHED_LOCK = h._NT3_SCHED_LOCK
    _cron_next = h._cron_next
    _nt3_load = h._nt3_load
    _nt3_save = h._nt3_save
    _nt3_sched_event_match = h._nt3_sched_event_match
    _nt3_sched_exec_job = h._nt3_sched_exec_job
    _nt3_sched_log = h._nt3_sched_log
    os = h.os
    time = h.time
    try:
        import fcntl as _fc
        _lf = open(os.path.join(WORKDIR, "_sched.lock"), "w")
        _fc.flock(_lf, _fc.LOCK_EX | _fc.LOCK_NB)
    except Exception:
        return {"ok": False, "err": "scheduler busy (another instance is running)"}
    with _NT3_SCHED_LOCK:
        _d = _nt3_load(_NT3_SCHED, {"jobs": {}})
        _jobs = _d.get("jobs") if isinstance(_d.get("jobs"), dict) else {}
        _now = time.time()
        _due = []
        _mcp_events = []
        try:
            _mgr0 = _MCPM[0] if isinstance(_MCPM, list) and _MCPM else None
            if _mgr0 and _mgr0 is not _MCPM_SENTINEL and hasattr(_mgr0, "drain_notifications"):
                _mcp_events = _mgr0.drain_notifications() or []
        except Exception:
            _mcp_events = []
        for _name, _j in list(_jobs.items()):
            if not isinstance(_j, dict) or not _j.get("enabled", True):
                continue
            _st = str(_j.get("status") or "active").lower()
            if _st in ("done", "cancelled"):
                continue
            if _st == "running":
                try:
                    _rs = float(_j.get("run_started") or 0)
                except Exception:
                    _rs = 0.0
                if _rs and (_now - _rs) < 3600:
                    continue
            _event_due = False
            if _j.get("event") and _mcp_events:
                for _ev in _mcp_events:
                    if _nt3_sched_event_match(_j.get("event"), _ev):
                        _event_due = True
                        break
            _is_event_only = bool(_j.get("event")) and not bool(_j.get("timer", False))
            _timer_due = False
            if not _is_event_only:
                try:
                    _nxt = float(_j.get("next_ts") or 0)
                except Exception:
                    _nxt = 0.0
                if _nxt <= _now:
                    _timer_due = True
            if not (_timer_due or _event_due):
                continue
            with _NT3_SCHED_ACTIVE_LOCK:
                if _name in _NT3_SCHED_ACTIVE:
                    continue
            _j["status"] = "running"
            _j["run_started"] = _now
            if _timer_due:
                if _j.get("once"):
                    pass
                elif _j.get("cron"):
                    _nx = _cron_next(str(_j.get("cron")), _now)
                    _j["next_ts"] = _nx if _nx else (_now + 3600)
                else:
                    _j["next_ts"] = _now + max(60, int(_j.get("every_s") or 60))
            _jobs[_name] = _j
            _due.append(dict(_j))
        if _due:
            _d["jobs"] = _jobs
            _nt3_save(_NT3_SCHED, _d)
    for _j in _due:
        _name = str(_j.get("name") or "")
        _ok, _txt, _ms = _nt3_sched_exec_job(_j)
        with _NT3_SCHED_LOCK:
            _d2 = _nt3_load(_NT3_SCHED, {"jobs": {}})
            _j2 = (_d2.get("jobs") or {}).get(_name)
            if isinstance(_j2, dict):
                _j2["last_run"] = time.time()
                _j2["last_ok"] = _ok
                _j2["last_out"] = _txt[:1000]
                _j2["run_count"] = int(_j2.get("run_count") or 0) + 1
                _hist = _j2.get("history") if isinstance(_j2.get("history"), list) else []
                _hist.append({"at": time.time(), "ok": _ok, "ms": _ms, "out": _txt[:300], "manual": False})
                _j2["history"] = _hist[-10:]
                if _j2.get("once"):
                    # SCHED_ONESHOT_V1: jednokratni posao se NE ponavlja.
                    _j2["status"] = "done"
                    _j2["enabled"] = False
                    _j2["done_at"] = time.time()
                    _j2["next_ts"] = 0.0
                    _nt3_sched_log("SCHED_ONESHOT_V1: %s done ok=%s" % (_name, _ok))
                else:
                    _j2["status"] = "active"
                _d2["jobs"][_name] = _j2
                _nt3_save(_NT3_SCHED, _d2)


