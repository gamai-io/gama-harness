"""Extracted from gama_harness (_compact_active_work) into gama_core.runtime.compact_active_work; live harness context resolved at call time."""


def _compact_active_work(harness, sid):
    """OPENCODE_27_COMPACT_V1: active subagents + background jobs/processes recorded in compaction checkpoints."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_proc_state = h._nt_proc_state
    job_list = h.job_list
    _sid = str(sid or "")
    _subs = []
    _jobs = []
    _procs = []
    try:
        with _ACTIVE_SUBS_LOCK:
            for _v in _ACTIVE_SUBS.values():
                if str(_v.get("parent_sid") or "") == _sid and str(_v.get("status") or "") == "running":
                    _subs.append({"id": str(_v.get("bg_id") or _v.get("id") or _v.get("sub_sid") or ""),
                                  "sub_sid": str(_v.get("sub_sid") or ""),
                                  "role": str(_v.get("role") or ""),
                                  "description": str(_v.get("description") or "")[:120],
                                  "status": "running", "kind": "subagent"})
        with _BG_SUBS_LOCK:
            for _k, _v in _BG_SUBS.items():
                if str(_v.get("parent_sid") or "") == _sid and str(_v.get("status") or "") == "running":
                    if not any(x.get("id") == str(_k) or (x.get("sub_sid") and x.get("sub_sid") == _v.get("sub_sid")) for x in _subs):
                        _subs.append({"id": str(_k), "sub_sid": str(_v.get("sub_sid") or ""),
                                      "role": str(_v.get("role") or ""),
                                      "description": str(_v.get("description") or "")[:120],
                                      "status": "running", "kind": "subagent_bg"})
    except Exception:
        pass
    try:
        with _BG_LOCK:
            for _k, _v in _BG_JOBS.items():
                if str(_v.get("sid") or "") == _sid and str(_v.get("state") or "") in ("running", "queued"):
                    _jobs.append({"id": str(_k), "kind": "chat", "state": _v.get("state")})
        for _j in (job_list().get("jobs") or []):
            if str(_j.get("sid") or "") == _sid and str(_j.get("status") or "") in ("running", "queued"):
                if not any(x.get("id") == str(_j.get("id")) for x in _jobs):
                    _jobs.append({"id": str(_j.get("id") or ""), "kind": "job",
                                  "state": _j.get("status"), "preview": str(_j.get("preview") or "")[:100]})
    except Exception:
        pass
    try:
        with _PROCS_LOCK:
            for _pid, _v in _PROCS.items():
                if str(_v.get("sid") or "") == _sid and _nt_proc_state(_v) == "running":
                    _procs.append({"pid": _pid, "cmd": str(_v.get("cmd") or "")[:160],
                                   "persistent": bool(_v.get("persistent"))})
    except Exception:
        pass
    return {"subagents": _subs[:20], "jobs": _jobs[:20], "processes": _procs[:20]}

