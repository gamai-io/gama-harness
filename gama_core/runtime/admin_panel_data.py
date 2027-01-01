"""Extracted from gama_harness (_admin_panel_data) into gama_core.runtime.admin_panel_data; live harness context resolved at call time."""


def _admin_panel_data(harness):
    """ADMIN_PANEL_V1 (2026-11-11): sazetak za GET /admin/panel (admin scope)."""
    h = harness
    CONFIG = h.CONFIG
    DEAD_UNTIL = h.DEAD_UNTIL
    SESSIONS = h.SESSIONS
    TOOLS = h.TOOLS
    _approvals_public = h._approvals_public
    _approvals_read = h._approvals_read
    _external_profile = h._external_profile
    _health_ident = h._health_ident
    all_tools = h.all_tools
    job_list = h.job_list
    threading = h.threading
    time = h.time
    _now = time.time()
    _b0 = vars(harness).get("_BOOT_TS")
    _jl = {}
    try:
        _jl = job_list() or {}
    except Exception:
        _jl = {}
    _jobs = _jl.get("jobs") if isinstance(_jl.get("jobs"), list) else []
    _jcount = int(_jl.get("count") or len(_jobs))
    # ADMIN_JOBS_REDACT_V1: ne izlazi args/result/tijela u panel
    _safe_jobs = []
    for _j in _jobs[:20]:
        if isinstance(_j, dict):
            _safe_jobs.append({k: v for k, v in _j.items()
                               if k not in ("args", "result", "out", "err", "body",
                                            "prompt", "text", "content")})
        else:
            _safe_jobs.append(_j)
    _jobs = _safe_jobs
    _ap = []
    try:
        _d = _approvals_read()
        for _it in (_d.get("items") or {}).values():
            if (isinstance(_it, dict) and not _it.get("used")
                    and not _it.get("approved")
                    and int(_it.get("expires") or 0) > int(_now)):
                _ap.append(_approvals_public(_it))
    except Exception:
        _ap = []
    try:
        _sess = len(SESSIONS)
    except Exception:
        _sess = 0
    try:
        _threads = int(threading.active_count())
    except Exception:
        _threads = 0
    try:
        _dead = len([k for k, v in DEAD_UNTIL.items() if v > _now])
    except Exception:
        _dead = 0
    try:
        import gama_engines as _GE
        _en = len(getattr(_GE, "E", {}) or {})
    except Exception:
        _en = 0
    _st = {"service": "gama-harness", "model": CONFIG.get("model"),
           "tools": (len(all_tools()) if _external_profile() else len(TOOLS)), "engines": _en, "jobs": _jcount,
           "sessions": _sess, "threads": _threads,
           "providers_dead": _dead, "ts": int(_now)}
    return {"ok": True, **_health_ident(),
            "uptime_s": (int(_now - _b0) if _b0 else None), "stats": _st,
            "jobs": _jobs[:20], "approvals_pending": _ap, "sessions": _sess,
            "threads": _threads,
            "providers_dead": _dead}

