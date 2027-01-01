"""Extracted from gama_harness (gama_agents_status); live harness context resolved at call time."""


def agents_status(harness, ):
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _AGENTS = h._AGENTS
    _AGENTS_LOCK = h._AGENTS_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _agents_pending_approvals = h._agents_pending_approvals
    _external_profile = h._external_profile
    _nt_proc_state = h._nt_proc_state
    _secret_scrub = h._secret_scrub
    _stop_flagged = h._stop_flagged
    job_list = h.job_list
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    now = time.time()
    approvals = _agents_pending_approvals()
    try:
        _ttl = float(os.environ.get("GAMA_AGENT_IDLE_TTL", "900"))
    except Exception:
        _ttl = 900.0
    with _AGENTS_LOCK:
        items = [dict(v) for v in _AGENTS.values()]
    out, seen = [], set()
    for it in items:
        sid = str(it.get("sid") or "default")
        seen.add(sid)
        _appr = sid in approvals
        _stopped = (not _appr) and (bool(_stop_flagged(sid)) or bool(stop_requested(sid)))
        blocked = _appr  # STOPPED_STATUS_V1: user Stop is idle, not "waiting for approval"
        state = "blocked" if blocked else ("idle" if _stopped else str(it.get("state") or "idle"))
        if state == "working" and (now - float(it.get("ts") or now)) > _ttl:
            state = "idle"
        out.append({"sid": sid, "state": state,
                    "since": int(float(it.get("since") or now)),
                    "tool": str(it.get("tool") or ""),
                    "last_ms": int(it.get("last_ms") or 0),
                    "path": str(it.get("path") or "")})
    for sid in approvals:
        if sid not in seen:
            out.append({"sid": sid, "state": "blocked", "since": int(now),
                        "tool": "", "last_ms": 0, "path": ""})
    counts = {"working": 0, "blocked": 0, "idle": 0}
    for it in out:
        counts[it["state"]] = counts.get(it["state"], 0) + 1
    try:
        with _ACTIVE_SUBS_LOCK:
            _subs = [dict(v) for v in _ACTIVE_SUBS.values() if v.get("status") == "running"]
        with _BG_SUBS_LOCK:
            _subs += [dict(v) for k, v in _BG_SUBS.items()
                      if v.get("status") == "running" and not any(s.get("bg_id") == k for s in _subs)]
    except Exception:
        _subs = []
    try:
        if _external_profile():
            _subs = [{"id": str(x.get("id") or x.get("sub_sid") or ""),
                      "sub_sid": str(x.get("sub_sid") or ""),
                      "parent_sid": str(x.get("parent_sid") or ""),
                      "status": str(x.get("status") or ""),
                      "role": str(x.get("role") or ""),
                      "description": str(x.get("description") or "")[:80],
                      "ts": float(x.get("ts") or 0)} for x in _subs if isinstance(x, dict)]
    except Exception:
        _subs = []
    _procs_r = []
    try:
        with _PROCS_LOCK:
            _psnap = [dict(r) for r in _PROCS.values() if _nt_proc_state(r) == "running"][-12:]
        for _r in _psnap:
            _procs_r.append({"pid": int(_r.get("pid") or 0),
                             "cmd": _secret_scrub(str(_r.get("cmd") or ""))[:120],
                             "sid": str(_r.get("sid") or ""),
                             "age_s": int(now - float(_r.get("t0") or now))})
    except Exception:
        _procs_r = []
    _jobs_r = []
    try:
        for _j in (job_list().get("jobs") or []):
            if str(_j.get("status") or "") == "running":
                _jobs_r.append({"id": str(_j.get("id") or ""), "sid": str(_j.get("sid") or ""),
                                "preview": str(_j.get("preview") or "")[:80],
                                "engine": str(_j.get("engine") or ""), "status": "running"})
    except Exception:
        _jobs_r = []
    return {"ok": True, "agents": out, "counts": counts, "subagents": _subs,
            "processes": _procs_r, "jobs": _jobs_r, "ts": int(now)}


def agents_view(harness, limit=50, hide_bench=True, is_loopback=True, token=""):
    """AGENTS_VIEW_V1 (22.12.2026): Antigravity-style roster: all parallel sessions + live state.
    Merges /agents/status (working/blocked/idle) with _sessions_rows (title, last message, ts)."""
    h = harness
    _sess_can_access = h._sess_can_access
    _sessions_rows = h._sessions_rows
    _token_admin_ok = h._token_admin_ok
    agents_status = h.agents_status
    time = h.time
    try:
        _lim = max(1, min(200, int(limit or 50)))
    except Exception:
        _lim = 50
    try:
        _st = agents_status()
    except Exception:
        _st = {"ok": True, "agents": [], "counts": {"working": 0, "blocked": 0, "idle": 0}}
    try:  # AGENTS_VIEW_SCOPE_V1: filter live agents by session access for non-admin
        if not (is_loopback or _token_admin_ok(str(token or ""))):
            _st["agents"] = [a for a in (_st.get("agents") or [])
                             if isinstance(a, dict) and _sess_can_access(str(a.get("sid") or ""), str(token or ""), False)]
    except Exception:
        pass
    _live = {}
    for _a in (_st.get("agents") or []):
        if isinstance(_a, dict) and _a.get("sid"):
            _live[str(_a["sid"])] = _a
    try:
        _rows = _sessions_rows(is_loopback, token)
    except Exception:
        _rows = []
    _by = {}
    for _r in _rows:
        _sid = str(_r.get("sid") or "")
        if _sid:
            _by[_sid] = dict(_r)
    for _sid, _la in _live.items():
        if _sid not in _by:
            _by[_sid] = {"sid": _sid, "ts": int(_la.get("since") or 0), "n": 0,
                         "title": "", "last": "", "bench": False, "name": ""}
    _out = []
    for _sid, _r in _by.items():
        _la = _live.get(_sid)
        _state = str((_la or {}).get("state") or "idle")
        if _state not in ("working", "blocked", "idle"):
            _state = "idle"
        _bench = bool(_r.get("bench"))
        if hide_bench and _bench and _state == "idle":
            continue
        _out.append({
            "sid": _sid,
            "name": str(_r.get("name") or ""),
            "title": str(_r.get("title") or ""),
            "last": str(_r.get("last") or ""),
            "n": int(_r.get("n") or 0),
            "ts": int(_r.get("ts") or 0),
            "bench": _bench,
            "state": _state,
            "live": _sid in _live,
            "tool": str((_la or {}).get("tool") or ""),
            "since": int((_la or {}).get("since") or 0),
            "last_ms": int((_la or {}).get("last_ms") or 0),
            "path": str((_la or {}).get("path") or ""),
        })
    _rank = {"blocked": 0, "working": 1, "idle": 2}
    _out.sort(key=lambda x: (_rank.get(x["state"], 3), -(x.get("ts") or 0)))
    _counts = {"blocked": 0, "working": 0, "idle": 0}
    for _x in _out:
        _counts[_x["state"]] = _counts.get(_x["state"], 0) + 1
    return {"ok": True, "agents": _out[:_lim], "count": len(_out[:_lim]), "total": len(_out),
            "counts": _counts, "ts": int(time.time())}


def agents_wait(harness, sid="", state="blocked", timeout=30.0):
    h = harness
    agents_status = h.agents_status
    time = h.time
    try:
        timeout = max(0.0, min(300.0, float(timeout)))
    except Exception:
        timeout = 30.0
    want = str(state or "").strip().lower()
    sid = str(sid or "").strip()
    t0 = time.time()
    while True:
        st = agents_status()
        for a in st["agents"]:
            if want and str(a.get("state")) != want:
                continue
            if sid and str(a.get("sid")) != sid:
                continue
            return {"ok": True, "matched": True, "agent": a,
                    "waited_ms": int((time.time() - t0) * 1000)}
        if (time.time() - t0) >= timeout:
            return {"ok": True, "matched": False, "agent": None, "timeout": True,
                    "waited_ms": int((time.time() - t0) * 1000)}
        time.sleep(0.5)


