"""Extracted from gama_harness (gama_job_api); live harness context resolved at call time."""


def job_pool(harness, ):
    h = harness
    _JOB_POOL = h._JOB_POOL
    os = h.os
    if _JOB_POOL[0] is None:
        import concurrent.futures as _jcf
        _JOB_POOL[0] = _jcf.ThreadPoolExecutor(max_workers=max(4, int(os.environ.get("GAMA_JOB_POOL", "16") or 16)), thread_name_prefix="gamajob")
    return _JOB_POOL[0]


def job_save(harness, ):
    """Write the registry atomically, mode 600. Called ONLY while JOBS_LOCK is held."""
    h = harness
    JOBS_FILE = h.JOBS_FILE
    _JOBS = h._JOBS
    json = h.json
    log = h.log
    os = h.os
    threading = h.threading
    try:
        tmp = "%s.tmp.%d.%d" % (JOBS_FILE, os.getpid(), threading.get_ident())
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(_JOBS, f, ensure_ascii=False)
        os.replace(tmp, JOBS_FILE)
        try:
            os.chmod(JOBS_FILE, 0o600)
        except Exception:
            pass
    except Exception as e:
        log("JOB_SAVE_V1: %s" % str(e)[:140], "warn")


def job_ensure_loaded(harness, ):
    h = harness
    JOBS_FILE = h.JOBS_FILE
    _JOBS = h._JOBS
    _JOBS_LOADED = h._JOBS_LOADED
    json = h.json
    log = h.log
    os = h.os
    time = h.time
    if _JOBS_LOADED[0]:
        return
    try:
        if not os.path.exists(JOBS_FILE):
            return
        with open(JOBS_FILE, "r", encoding="utf-8") as f:
            d = json.load(f) or {}
        if isinstance(d, dict):
            n = 0
            for k, v in d.items():
                if isinstance(v, dict):
                    _JOBS[str(k)] = v
                    n += 1
            log("JOB_LOAD_V1: ucitano %d" % n)
    except Exception as e:
        log("JOB_LOAD_V1: %s" % str(e)[:140], "warn")
        try:
            if os.path.exists(JOBS_FILE):
                os.replace(JOBS_FILE, "%s.corrupt.%d" % (JOBS_FILE, int(time.time())))
        except Exception:
            pass
    _JOBS_LOADED[0] = True


def job_purge(harness, ):
    """TTL 30min + max 50 (oldest first). Return the number removed; called ONLY while JOBS_LOCK is held."""
    h = harness
    _JOBS = h._JOBS
    _JOB_MAX = h._JOB_MAX
    _JOB_TTL = h._JOB_TTL
    time = h.time
    now = time.time()
    n = 0
    for k in [k for k, v in _JOBS.items()
              if str(v.get("status") or "") not in ("running", "queued") and (now - float(v.get("ts") or 0)) > _JOB_TTL]:
        _JOBS.pop(k, None)
        n += 1
    if len(_JOBS) > _JOB_MAX:
        _old = sorted(_JOBS.items(), key=lambda kv: float(kv[1].get("ts") or 0))[:len(_JOBS) - _JOB_MAX]
        for k, _v in _old:
            _JOBS.pop(k, None)
            n += 1
    return n


def job_preview(harness, text, n=120):
    h = harness
    try:
        return " ".join(str(text or "").split())[:n]
    except Exception:
        return ""


def job_create(harness, text, sid, max_steps=40, model=None, profile=None, tools=None):
    h = harness
    JOBS_LOCK = h.JOBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _JOBS = h._JOBS
    _job_ensure_loaded = h._job_ensure_loaded
    _job_pool = h._job_pool
    _job_preview = h._job_preview
    _job_purge = h._job_purge
    _job_save = h._job_save
    _job_worker = h._job_worker
    _profile_default = h._profile_default
    _profile_norm = h._profile_norm
    _truncate = h._truncate
    log = h.log
    os = h.os
    time = h.time
    _job_ensure_loaded()
    text = str(text or "")
    sid = str(sid or "job")
    jid = os.urandom(4).hex()
    now = time.time()
    _tspec = tools if tools is not None else None  # TOOLSET_JOB_V1 (2026-11-06): prenesi allowlistu u job
    try:
        import gama_permission_modes as _PMjob
        _job_perm_prof = _PMjob.child_profile_for_sid(str(_CUR_SID_V.get() or ""), kind="subagent")
    except Exception:
        _job_perm_prof = None
    with JOBS_LOCK:
        _JOBS[jid] = {"id": jid, "status": "queued", "sid": sid,
                      "perm_profile": _job_perm_prof,
                      "text": _job_preview(text, 4000), "model": (str(model) if model else ""),
                      "profile": _profile_norm(profile) or _profile_default(),
                      "max_steps": int(max_steps or 40), "ts": now, "created": now, "cancel": False,
                      "tools": _tspec}
        _job_purge()
        _job_save()
        log("JOB_API_V1: create id=%s sid=%s steps=%s profile=%s tools=%s" % (
            jid, sid[:60], max_steps, _profile_norm(profile) or _profile_default(),
            _truncate(str(_tspec), 80) if _tspec is not None else "-"))
    try:
        _job_pool().submit(_job_worker, jid, text, sid, max_steps, model, _profile_norm(profile) or _profile_default(), _tspec, _job_perm_prof)
    except Exception as e:
        with JOBS_LOCK:
            _j = _JOBS.get(jid)
            if _j:
                _j.update({"status": "failed", "error": "pool: %s" % str(e)[:160], "finished": time.time()})
                _job_save()
        return {"ok": False, "err": "pool: %s" % str(e)[:160], "id": jid}
    return {"ok": True, "id": jid, "status": "queued"}


def job_worker(harness, jid, text, sid, max_steps, model, profile=None, tools=None, perm_profile=None):
    h = harness
    JOBS_LOCK = h.JOBS_LOCK
    _JOBS = h._JOBS
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _job_save = h._job_save
    _run_agent_bounded = h._run_agent_bounded
    _set_profile = h._set_profile
    _tel_log_chat = h._tel_log_chat
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    _tel_t0 = time.time()
    try:
        _set_profile(profile)  # GAMA_PROFILE_V1: profil u pozadinskom job threadu
    except Exception:
        pass
    try:
        _TOOLSPEC_TLS.raw = tools if tools is not None else None
    except Exception:
        pass
    with JOBS_LOCK:
        j = _JOBS.get(jid)
        if not j:
            return
        if j.get("cancel"):
            j.update({"status": "cancelled", "finished": time.time(), "ms": 0})
            _job_save()
            return
        j.update({"status": "running", "started": time.time()})
        _job_save()
    _PPjw = None
    _tok_pp_job = None
    try:
        import gama_permission_profiles as _PPjw
        if isinstance(perm_profile, dict):
            _tok_pp_job = _PPjw.set_active_profile(perm_profile)
    except Exception:
        _PPjw = None
    out = {}
    err = ""
    try:
        out = _run_agent_bounded(text, sid, int(max_steps or 40), model,
                                 timeout=int(os.environ.get("GAMA_JOB_TIMEOUT", "3600"))) or {}
    except Exception as e:
        err = str(e)[:300]
        out = {"ok": False, "say": "Error: %s" % err, "engine": "error", "steps": 0}
    finally:
        try:
            if _PPjw is not None and _tok_pp_job is not None:
                _PPjw.reset_active_profile(_tok_pp_job)
        except Exception:
            pass
    _cancelled = False
    try:
        with JOBS_LOCK:
            _cancelled = bool((_JOBS.get(jid) or {}).get("cancel"))
    except Exception:
        pass
    if not _cancelled:
        try:
            _cancelled = bool(stop_requested(sid))
        except Exception:
            _cancelled = False
    res = {"ok": bool(out.get("ok")),
           "say": str(out.get("say") or "")[:8000],
           "engine": out.get("engine") or out.get("fastpath") or "agent",
           "steps": int(out.get("steps") or 0),
           "verified": bool(out.get("verified")),
           "error": err or ("" if out.get("ok") else str(out.get("say") or "")[:200]),
           "ts": time.time()}
    with JOBS_LOCK:
        j = _JOBS.get(jid)
        if not j:
            return
        j.update({"result": res, "finished": time.time(), "ms": int((time.time() - _tel_t0) * 1000),
                  "status": ("cancelled" if (_cancelled or j.get("cancel")) else ("done" if res["ok"] else "failed"))})
        _job_save()
        log("JOB_API_V1: %s id=%s ok=%s steps=%s ms=%s" % (j.get("status"), jid, res["ok"], res["steps"], j.get("ms")))
    try:
        _tel_log_chat(jid, sid, "job", _tel_t0, out)  # TELEMETRY: source="job"
    except Exception:
        pass


def job_get(harness, jid):
    h = harness
    JOBS_LOCK = h.JOBS_LOCK
    _JOBS = h._JOBS
    _job_ensure_loaded = h._job_ensure_loaded
    _job_preview = h._job_preview
    _job_purge = h._job_purge
    _job_save = h._job_save
    _job_ensure_loaded()
    jid = str(jid or "")
    with JOBS_LOCK:
        if _job_purge():
            _job_save()
        j = _JOBS.get(jid)
        if not j:
            return None
        out = {"ok": True, "id": jid, "status": j.get("status"), "sid": j.get("sid"),
               "ms": j.get("ms"), "preview": _job_preview(j.get("text"), 120)}
        if j.get("result"):
            out["result"] = j.get("result")
        if j.get("error"):
            out["error"] = j.get("error")
        return out


def job_list(harness, ):
    h = harness
    JOBS_LOCK = h.JOBS_LOCK
    _JOBS = h._JOBS
    _JOB_KEEP_LIST = h._JOB_KEEP_LIST
    _job_ensure_loaded = h._job_ensure_loaded
    _job_preview = h._job_preview
    _job_purge = h._job_purge
    _job_save = h._job_save
    _job_ensure_loaded()
    with JOBS_LOCK:
        if _job_purge():
            _job_save()
        items = sorted(_JOBS.values(), key=lambda j: float(j.get("ts") or 0), reverse=True)[:_JOB_KEEP_LIST]
        return {"ok": True, "count": len(_JOBS), "jobs": [
            {"id": j.get("id"), "status": j.get("status"), "sid": j.get("sid"),
             "preview": _job_preview(j.get("text"), 120), "ms": j.get("ms"),
             "engine": (j.get("result") or {}).get("engine")}
            for j in items]}


def job_cancel(harness, jid):
    h = harness
    JOBS_LOCK = h.JOBS_LOCK
    _JOBS = h._JOBS
    _job_ensure_loaded = h._job_ensure_loaded
    _job_save = h._job_save
    _stop_file = h._stop_file
    log = h.log
    time = h.time
    _job_ensure_loaded()
    jid = str(jid or "")
    with JOBS_LOCK:
        j = _JOBS.get(jid)
        if not j:
            return {"ok": False, "err": "no job", "id": jid}
        st = str(j.get("status") or "")
        if st in ("done", "failed", "cancelled"):
            return {"ok": True, "id": jid, "status": st, "note": "vec zavrsen"}
        j["cancel"] = True
        j["status"] = "cancelled"
        _job_save()
        sid = str(j.get("sid") or "")
    try:
        if sid:
            open(_stop_file(sid), "w", encoding="utf-8").write(str(int(time.time())))
    except Exception as e:
        log("JOB_CANCEL_V1: stop fajl: %s" % str(e)[:120], "warn")
    log("JOB_API_V1: cancel id=%s sid=%s" % (jid, sid[:60]))
    return {"ok": True, "id": jid, "status": "cancelled", "sid": sid}


