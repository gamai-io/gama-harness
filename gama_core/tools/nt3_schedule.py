"""Extracted from gama_harness (gama_nt3_schedule); live harness context resolved at call time."""


def nt3_schedule(harness, args):
    """NATIVE_TOOLS_3_V1: add|list|remove|pause|resume (max 10, no destructive texts)."""
    h = harness
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _CUR_SID_V = h._CUR_SID_V
    _DANGER_TOOL_NAMES = h._DANGER_TOOL_NAMES
    _GATE_DESTR = h._GATE_DESTR
    _NT3_ID_RE = h._NT3_ID_RE
    _NT3_MAX_SCHED = h._NT3_MAX_SCHED
    _NT3_SCHED = h._NT3_SCHED
    _NT3_SCHED_ACTIVE = h._NT3_SCHED_ACTIVE
    _NT3_SCHED_ACTIVE_LOCK = h._NT3_SCHED_ACTIVE_LOCK
    _NT3_SCHED_LOCK = h._NT3_SCHED_LOCK
    _NT3_SCHED_STARTED = h._NT3_SCHED_STARTED
    _NT_DESTR = h._NT_DESTR
    _cron_next = h._cron_next
    _cron_parse = h._cron_parse
    _folda = h._folda
    _nt3_load = h._nt3_load
    _nt3_parse_at = h._nt3_parse_at
    _nt3_save = h._nt3_save
    _nt3_sched_ensure = h._nt3_sched_ensure
    _nt3_sched_exec_job = h._nt3_sched_exec_job
    _toolset_allowed = h._toolset_allowed
    _toolset_current = h._toolset_current
    json = h.json
    log = h.log
    threading = h.threading
    time = h.time
    _act = str(args.get("action") or "list").strip().lower()
    if _act == "update":
        _act = "edit"
    if _act not in ("add", "list", "remove", "pause", "resume", "run_now", "edit"):
        return {"ok": False, "err": "action must be add|list|remove|pause|resume|run_now|edit"}
    _nt3_sched_ensure()
    _name = str(args.get("name") or "").strip()
    if _act != "list" and not _NT3_ID_RE.match(_name or ""):
        return {"ok": False, "err": "name je obavezan (A-Za-z0-9._-), do 64 znaka"}
    if _act == "add":
        _text = str(args.get("text") or "").strip()
        _tool = str(args.get("tool") or "").strip()
        if not _text and not _tool:
            return {"ok": False, "err": "text ili tool je obavezan"}
        if _text and (_GATE_DESTR.search(_text) or _NT_DESTR.search(_text)):
            return {"ok": False, "err": "ACTION_GATE: destructive text is not allowed in schedule"}
        if _tool:  # SCHED_ALIAS_GATE_V1: alias (write/gama-local_bash) ne smije zaobici blacklistu
            try:
                _tool_c = _ALIAS_TOOLS.get(str(_tool), str(_tool))
            except Exception:
                _tool_c = str(_tool)
            if _tool_c in _DANGER_TOOL_NAMES:
                return {"ok": False, "err": "ACTION_GATE: tool '%s' (canonical '%s') is not allowed in schedule"
                                            % (_tool, _tool_c)}
        # and apply at execution time, otherwise an agent with tools=["schedule"] schedules mail/sql_write and bypasses the allowlist.
        _cur_ts = _toolset_current()
        _sched_tools = None
        if _cur_ts is not None:
            _sched_tools = sorted(str(n) for n in _cur_ts if str(n) != "__none__")
            if _tool and not _toolset_allowed(_tool):
                return {"ok": False, "denied": "toolset",
                        "err": "TOOLSET_V1: tool '%s' is not allowed for this request; it cannot be scheduled." % _tool,
                        "allowed": _sched_tools}
        _cron = str(args.get("cron") or "").strip()
        if _cron:
            if _cron_parse(_cron) is None:
                return {"ok": False, "err": "cron must have 5 fields (min hour dom mon dow), e.g. '0 9 * * 1'"}
            _next_cron = _cron_next(_cron)
            if _next_cron is None:
                return {"ok": False, "err": "cron has no next occurrence (check the fields)"}
        _at = str(args.get("at") or "").strip()
        _next = _nt3_parse_at(_at) if _at else None
        if _at and _next is None:
            return {"ok": False, "err": "at is not an ISO time (e.g. 2026-10-21T10:00:00)"}
        _every_raw = args.get("every_s")
        _has_every = (_every_raw is not None) and (str(_every_raw).strip() != "")
        try:
            _every = max(60, int(_every_raw or 60))
        except Exception:
            _every = 60
        # SCHED_ONESHOT_V1 (2026-10-21, T3_final #1): at without every_s = ONE-SHOT; every_s = recurring.
        _event = str(args.get("event") or "").strip()
        _timer = bool(_cron or _at or _has_every) or (not _event)
        _once = bool(_at) and not _has_every and not _cron
        if _cron:
            _next = _next_cron
            _once = False
        if _event and not _timer:
            _next = 0.0
            _once = False
        elif _next is None:
            _next = time.time() + _every
        _sig_src = _text or ("%s %s" % (_tool, json.dumps(args.get("args") or {}, sort_keys=True)))
        _sig = "%s|%s|%s|%s" % (_folda(_sig_src.lower())[:400], _at,
                                 "once" if _once else "every:%d" % _every, _event)
        try:
            import gama_permission_modes as _PMsch
            _sched_profile = _PMsch.child_profile_for_sid(str(_CUR_SID_V.get() or ""), kind="subagent")
        except Exception:
            _sched_profile = None
        _job = {"name": _name, "id": _name, "text": _text[:4000], "tool": _tool,
                "profile": _sched_profile,
                "cron": _cron or None,
                "args": args.get("args") if isinstance(args.get("args"), dict) else {},
                "event": _event or None, "timer": bool(_timer),
                "every_s": (0 if _once else (_every if _timer else 0)), "at": _at, "next_ts": float(_next),
                "enabled": True, "once": _once, "status": "active", "sig": _sig,
                "created": time.time(), "run_started": None,
                "last_run": None, "last_ok": None, "last_out": "",
                "run_count": 0, "history": [],
                "timeout_s": (max(0, min(7200, int(args.get("timeout_s") or 0))) or None)}
        if _sched_tools is not None:
            _job["tools"] = list(_sched_tools)
        with _NT3_SCHED_LOCK:
            _d = _nt3_load(_NT3_SCHED, {"jobs": {}})
            _jobs = _d.get("jobs") if isinstance(_d.get("jobs"), dict) else {}
            if not bool(args.get("replace")):
                _nowd = time.time()
                for _ek, _ej in list(_jobs.items()):
                    if not isinstance(_ej, dict):
                        continue
                    if str(_ej.get("status") or "active").lower() in ("done", "cancelled"):
                        continue
                    try:
                        if (_nowd - float(_ej.get("created") or 0)) > 60:
                            continue
                    except Exception:
                        continue
                    if str(_ej.get("sig") or "") == _sig:
                        log("SCHED_DEDUP_V1: isti posao unutar 60s -> %s" % _ek)
                        return {"ok": True, "dedup": True, "id": _ek, "name": _ek, "job": _ej,
                                "count": len(_jobs),
                                "next_in_s": int(float(_ej.get("next_ts") or 0) - time.time())}
            if _name in _jobs and not bool(args.get("replace")):
                return {"ok": False, "err": "job '%s' already exists (add replace:true)" % _name}
            if _name not in _jobs and len(_jobs) >= _NT3_MAX_SCHED:
                # SCHED_PURGE_V1: prvo ocisti zavrsene/istekle jednokratne, pa tek onda odbij
                _nowp = time.time()
                _removed = []
                for _pk, _pj in list(_jobs.items()):
                    if not isinstance(_pj, dict):
                        continue
                    _st = str(_pj.get("status") or "").lower()
                    try:
                        _nt = float(_pj.get("next_ts") or 0)
                    except Exception:
                        _nt = 0.0
                    if _st in ("done", "cancelled") or (bool(_pj.get("once")) and _nt and _nt < (_nowp - 60)):
                        _jobs.pop(_pk, None)
                        _removed.append(_pk)
                if _removed:
                    try:
                        log("SCHED_PURGE_V1: uklonjeno %d zavrsenih/isteklih prije add" % len(_removed))
                    except Exception:
                        pass
                    _d["jobs"] = _jobs
                    _nt3_save(_NT3_SCHED, _d)
                if len(_jobs) >= _NT3_MAX_SCHED:
                    return {"ok": False, "err": "max %d jobs; remove some" % _NT3_MAX_SCHED}
            _jobs[_name] = _job
            _d["jobs"] = _jobs
            _nt3_save(_NT3_SCHED, _d)
        return {"ok": True, "dedup": False, "id": _name, "job": _job, "count": len(_jobs),
                "next_in_s": int(_job["next_ts"] - time.time())}
    if _act in ("edit", "update"):  # SCHED_EDIT_V1: edit in place, keep history/state
        with _NT3_SCHED_LOCK:
            _d = _nt3_load(_NT3_SCHED, {"jobs": {}})
            _jobs = _d.get("jobs") if isinstance(_d.get("jobs"), dict) else {}
            _old = _jobs.get(_name)
        if not isinstance(_old, dict):
            return {"ok": False, "err": "unknown job: %s" % _name}
        _text = str(args.get("text") if "text" in args else (_old.get("text") or "")).strip()
        if "tool" in args:
            _tool = str(args.get("tool") or "").strip()
        elif ("text" in args) and _text:
            _tool = ""  # editing text switches the job to agent text mode
        else:
            _tool = str(_old.get("tool") or "").strip()
        if not _text and not _tool:
            return {"ok": False, "err": "text ili tool je obavezan"}
        if _text and (_GATE_DESTR.search(_text) or _NT_DESTR.search(_text)):
            return {"ok": False, "err": "ACTION_GATE: destructive text is not allowed in schedule"}
        if _tool:
            try:
                _tool_c = _ALIAS_TOOLS.get(str(_tool), str(_tool))
            except Exception:
                _tool_c = str(_tool)
            if _tool_c in _DANGER_TOOL_NAMES:
                return {"ok": False, "err": "ACTION_GATE: tool '%s' (canonical '%s') is not allowed in schedule" % (_tool, _tool_c)}
        _cur_ts = _toolset_current()
        _sched_tools = _old.get("tools")
        if _cur_ts is not None:
            _sched_tools = sorted(str(n) for n in _cur_ts if str(n) != "__none__")
            if _tool and not _toolset_allowed(_tool):
                return {"ok": False, "denied": "toolset", "err": "TOOLSET_V1: tool '%s' is not allowed for this request; it cannot be scheduled." % _tool}
        _sched_changed = any(k in args for k in ("cron", "at", "every_s"))
        _event_new = str(args.get("event") if "event" in args else (_old.get("event") or "")).strip()
        _job = dict(_old)
        _job.update({"text": _text[:4000], "tool": _tool,
                     "args": args.get("args") if isinstance(args.get("args"), dict) else (_old.get("args") or {})})
        if _sched_tools is not None:
            _job["tools"] = list(_sched_tools)
        _job["event"] = _event_new or None
        if _sched_changed:
            _cron = str(args.get("cron") if "cron" in args else (_old.get("cron") or "")).strip()
            if _cron and _cron_parse(_cron) is None:
                return {"ok": False, "err": "cron must have 5 fields (min hour dom mon dow)"}
            if "at" in args:
                _at = str(args.get("at") or "").strip()
            elif ("every_s" in args) or ("cron" in args):
                _at = ""  # rescheduling by interval/cron must not reuse an old past 'at'
            else:
                _at = str(_old.get("at") or "").strip()
            _next = _nt3_parse_at(_at) if _at else None
            if _at and _next is None:
                return {"ok": False, "err": "at is not an ISO time"}
            _every_raw = args.get("every_s") if "every_s" in args else None
            _has_every = (_every_raw is not None) and (str(_every_raw).strip() != "")
            try:
                _every = max(60, int(_every_raw or 60))
            except Exception:
                _every = 60
            _once = bool(_at) and not _has_every and not _cron
            if _cron:
                _next = _cron_next(_cron)
                if _next is None:
                    return {"ok": False, "err": "cron has no next occurrence"}
                _once = False
            _timer_new = bool(_cron or _at or _has_every) or (not _event_new)
            if _event_new and not _timer_new:
                _next = 0.0
                _once = False
            elif _next is None:
                _next = time.time() + _every
            _job.update({"cron": _cron or None, "at": _at, "timer": bool(_timer_new),
                         "every_s": (0 if _once else (_every if _timer_new else 0)),
                         "once": _once, "next_ts": float(_next)})
        elif ("event" in args) and (not _event_new) and (not _old.get("timer", True)):
            _job["timer"] = True
            _job["every_s"] = max(60, int(_old.get("every_s") or 60))
            _job["next_ts"] = time.time() + _job["every_s"]
        if "timeout_s" in args:
            try:
                _raw_to = args.get("timeout_s")
                if isinstance(_raw_to, bool):
                    raise ValueError("bool")
                _to_v = int(_raw_to or 0)
            except Exception:
                return {"ok": False, "err": "timeout_s must be an integer (seconds)"}
            if _to_v < 0:
                return {"ok": False, "err": "timeout_s must be >= 0"}
            _job["timeout_s"] = max(0, min(7200, _to_v)) or None
        _sig_src = _text or ("%s %s" % (_tool, json.dumps(_job.get("args") or {}, sort_keys=True)))
        _job["sig"] = "%s|%s|%s" % (_folda(_sig_src.lower())[:400], _job.get("at") or "",
                                    "once" if _job.get("once") else "every:%d" % int(_job.get("every_s") or 0))
        _job["updated"] = time.time()
        with _NT3_SCHED_LOCK:
            _d = _nt3_load(_NT3_SCHED, {"jobs": {}})
            if _name not in (_d.get("jobs") or {}):
                return {"ok": False, "err": "unknown job: %s" % _name}
            _d["jobs"][_name] = _job
            _nt3_save(_NT3_SCHED, _d)
        return {"ok": True, "id": _name, "name": _name, "action": _act, "job": _job,
                "count": len(_d.get("jobs") or {})}

    if _act == "run_now":  # SCHED_RUN_NOW_V1: execute now without moving next_ts/schedule (atomic active claim)
        with _NT3_SCHED_LOCK:
            _d0 = _nt3_load(_NT3_SCHED, {"jobs": {}})
            _j0 = (_d0.get("jobs") or {}).get(_name)
            if not isinstance(_j0, dict):
                return {"ok": False, "err": "unknown job: %s" % _name}
            with _NT3_SCHED_ACTIVE_LOCK:
                if _name in _NT3_SCHED_ACTIVE:
                    return {"ok": False, "name": _name, "busy": True, "err": "job '%s' is already running" % _name}
                if str(_j0.get("status") or "active").lower() == "running":
                    try:
                        _rs0 = float(_j0.get("run_started") or 0)
                    except Exception:
                        _rs0 = 0.0
                    if _rs0 and (time.time() - _rs0) < 3600:
                        return {"ok": False, "name": _name, "busy": True, "err": "job '%s' is already running" % _name}
                _NT3_SCHED_ACTIVE.add(_name)
            _jj = dict(_j0)
            _jj["name"] = _name
            _prev_st = str(_j0.get("status") or "active")
            _j0["status"] = "running"
            _j0["run_started"] = time.time()
            _d0["jobs"][_name] = _j0
            _nt3_save(_NT3_SCHED, _d0)
        def _run_manual():
            try:
                _ok, _txt, _ms = _nt3_sched_exec_job(_jj, _preclaimed=True)
            except Exception as _rme:
                _ok, _txt, _ms = False, str(_rme)[:200], 0
                with _NT3_SCHED_ACTIVE_LOCK:
                    _NT3_SCHED_ACTIVE.discard(_name)
            with _NT3_SCHED_LOCK:
                _d2 = _nt3_load(_NT3_SCHED, {"jobs": {}})
                _j2 = (_d2.get("jobs") or {}).get(_name)
                if isinstance(_j2, dict):
                    _j2["last_run"] = time.time()
                    _j2["last_ok"] = _ok
                    _j2["last_out"] = _txt[:1000]
                    _j2["run_count"] = int(_j2.get("run_count") or 0) + 1
                    _hist = _j2.get("history") if isinstance(_j2.get("history"), list) else []
                    _hist.append({"at": time.time(), "ok": _ok, "ms": _ms, "out": _txt[:300], "manual": True})
                    _j2["history"] = _hist[-10:]
                    if str(_j2.get("status") or "").lower() == "running":
                        _j2["status"] = _prev_st if _prev_st not in ("running",) else "active"
                    _d2["jobs"][_name] = _j2
                    _nt3_save(_NT3_SCHED, _d2)
        try:
            threading.Thread(target=_run_manual, daemon=True, name="sched-now-%s" % _name).start()
        except Exception as _rte:
            with _NT3_SCHED_ACTIVE_LOCK:
                _NT3_SCHED_ACTIVE.discard(_name)
            return {"ok": False, "err": "could not start job thread: %s" % str(_rte)[:120]}
        return {"ok": True, "name": _name, "action": "run_now", "started": True, "job": _jj}

    if _act == "list":
        with _NT3_SCHED_LOCK:
            _jobs = (_nt3_load(_NT3_SCHED, {"jobs": {}}).get("jobs") or {})
        _out = []
        for _k, _v in (_jobs or {}).items():
            if not isinstance(_v, dict):
                continue
            _it = dict(_v)
            _it["in_s"] = int(float(_v.get("next_ts") or 0) - time.time())
            _out.append(_it)
        _out.sort(key=lambda x: float(x.get("next_ts") or 0))
        return {"ok": True, "count": len(_out), "running": bool(_NT3_SCHED_STARTED[0]), "jobs": _out}
    # remove / pause / resume
    with _NT3_SCHED_LOCK:
        _d = _nt3_load(_NT3_SCHED, {"jobs": {}})
        _jobs = _d.get("jobs") if isinstance(_d.get("jobs"), dict) else {}
        if _name not in _jobs:
            return {"ok": False, "err": "unknown job: %s" % _name}
        if _act == "remove":
            _jobs.pop(_name, None)
        else:
            _jobs[_name]["enabled"] = (_act == "resume")
        _d["jobs"] = _jobs
        _nt3_save(_NT3_SCHED, _d)
    return {"ok": True, "name": _name, "action": _act,
            "enabled": bool((_jobs.get(_name) or {}).get("enabled", True)) if _act != "remove" else False,
            "count": len(_jobs)}


