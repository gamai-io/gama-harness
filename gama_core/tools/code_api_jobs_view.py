"""Extracted from gama_harness (gama_code_api_jobs_view); live harness context resolved at call time."""


def code_api_jobs_view(harness, info):
    """OPENCODE_API_V1: background jobs/subagents/processes visible to this code_mode token."""
    h = harness
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_proc_state = h._nt_proc_state
    job_list = h.job_list
    _sid = str((info or {}).get("sid") or "")
    _otok = str((info or {}).get("owner_tok") or "")

    def _mine(_s):
        _s = str(_s or "")
        if not _sid:
            return True
        return _s == _sid

    _jobs = []
    try:
        with _BG_LOCK:
            for _k, _v in list(_BG_JOBS.items()):
                if _mine((_v or {}).get("sid")):
                    _jobs.append({"id": _k, "kind": "chat", "sid": (_v or {}).get("sid"),
                                  "state": (_v or {}).get("state"), "ts": (_v or {}).get("ts"),
                                  "err": str((_v or {}).get("err") or "")[:200]})
    except Exception:
        pass
    _subs = []
    try:
        with _BG_SUBS_LOCK:
            for _k, _v in list(_BG_SUBS.items()):
                if _mine((_v or {}).get("parent_sid") or _v.get("sid")):
                    _subs.append({"id": _k, "kind": "subagent", "status": (_v or {}).get("status"),
                                  "parent_sid": (_v or {}).get("parent_sid"), "sub_sid": (_v or {}).get("sub_sid"),
                                  "description": str((_v or {}).get("description") or "")[:120],
                                  "persistent": bool((_v or {}).get("persistent")),
                                  "ts": (_v or {}).get("ts"), "ok": (_v or {}).get("ok")})
    except Exception:
        pass
    _procs = []
    try:
        with _PROCS_LOCK:
            for _pid, _v in list(_PROCS.items()):
                if _mine((_v or {}).get("sid")):
                    _procs.append({"id": str(_pid), "kind": "process", "pid": _pid,
                                   "sid": (_v or {}).get("sid"),
                                   "state": _nt_proc_state(_v), "cmd": str((_v or {}).get("cmd") or "")[:160],
                                   "persistent": bool((_v or {}).get("persistent")),
                                   "ts": (_v or {}).get("t0")})
    except Exception:
        pass
    _agent_jobs = []
    try:
        for _j in (job_list().get("jobs") or []):
            if _mine(_j.get("sid")):
                _agent_jobs.append({"id": str(_j.get("id") or ""), "kind": "job",
                                    "sid": _j.get("sid"), "state": _j.get("status"),
                                    "preview": str(_j.get("preview") or "")[:120],
                                    "engine": _j.get("engine")})
    except Exception:
        pass
    return {"jobs": _jobs, "subagents": _subs, "processes": _procs, "agent_jobs": _agent_jobs}


