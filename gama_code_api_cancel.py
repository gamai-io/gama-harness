"""Extracted from gama_harness (gama_code_api_cancel); live harness context resolved at call time."""


def code_api_cancel(harness, _jid, info):
    """OPENCODE_API_V1: cancel background job / subagent / process by id (scoped to token sid)."""
    h = harness
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _bg_subs_save = h._bg_subs_save
    _nt_process = h._nt_process
    _stop_file = h._stop_file
    _stop_flag_set = h._stop_flag_set
    emit_event = h.emit_event
    job_cancel = h.job_cancel
    job_get = h.job_get
    stop_apply = h.stop_apply
    time = h.time
    _id = str(_jid or "").strip()
    if not _id:
        return {"ok": False, "err": "id is required"}
    _sid = str((info or {}).get("sid") or "")
    _otok = str((info or {}).get("owner_tok") or "")

    def _mine(_s):
        _s = str(_s or "")
        if not _sid:
            return True
        return _s == _sid

    _rec = None
    try:
        with _BG_SUBS_LOCK:
            _rec = dict(_BG_SUBS.get(_id) or {})
    except Exception:
        _rec = {}
    if _rec and not _mine(_rec.get("parent_sid")):
        return {"ok": False, "err": "job belongs to another session"}
    if _rec:
        if str(_rec.get("status") or "") not in ("running", "queued", "starting"):
            return {"ok": True, "id": _id, "kind": "subagent", "status": _rec.get("status"),
                    "note": "already finished"}
        try:
            with _BG_SUBS_LOCK:
                if _id in _BG_SUBS:
                    _BG_SUBS[_id].update({"status": "cancelled", "ok": False, "cancelled": True,
                                          "err": "cancelled via gama_api"})
            _ssid = str(_rec.get("sub_sid") or "")
            if _ssid:
                try: stop_apply(sid=_ssid)
                except Exception: pass
                try: _stop_flag_set(_ssid)
                except Exception: pass
            try: _bg_subs_save()
            except Exception: pass
        except Exception as _e:
            return {"ok": False, "err": "cancel subagent: %s" % str(_e)[:160]}
        return {"ok": True, "id": _id, "kind": "subagent", "status": "cancelled", "sub_sid": _ssid}
    try:
        with _BG_LOCK:
            _bg = _BG_JOBS.get(_id)
            _bgc = dict(_bg) if isinstance(_bg, dict) else None
    except Exception:
        _bgc = None
    if _bgc:
        if not _mine(_bgc.get("sid")):
            return {"ok": False, "err": "job belongs to another session"}
        if str(_bgc.get("state") or "") not in ("running", "queued"):
            return {"ok": True, "id": _id, "kind": "chat", "status": _bgc.get("state"), "note": "already finished"}
        try:
            with _BG_LOCK:
                if _id in _BG_JOBS:
                    _BG_JOBS[_id].update({"state": "cancelled", "err": "cancelled via gama_api",
                                          "ts_done": time.time()})
            _bsid = str(_bgc.get("sid") or "")
            if _bsid:
                try: open(_stop_file(_bsid), "w", encoding="utf-8").write(str(int(time.time())))
                except Exception: pass
            try: emit_event({"type": "bg_done", "job_id": _id, "sid": _bsid, "ok": False, "cancelled": True})
            except Exception: pass
        except Exception as _e:
            return {"ok": False, "err": "cancel job: %s" % str(_e)[:160]}
        return {"ok": True, "id": _id, "kind": "chat", "status": "cancelled", "sid": _bsid}
    try:
        _jg = job_get(_id)
    except Exception:
        _jg = None
    if isinstance(_jg, dict) and _jg.get("ok"):
        if not _mine(_jg.get("sid")):
            return {"ok": False, "err": "job belongs to another session"}
        try:
            _jr = job_cancel(_id)
            _jr.setdefault("kind", "job")
            return _jr
        except Exception as _e:
            return {"ok": False, "err": "cancel job: %s" % str(_e)[:160]}
    try:
        _pid = int(_id[4:] if _id.startswith("pid:") else (_id[5:] if _id.startswith("proc:") else _id))
    except Exception:
        _pid = None
    if _pid is not None:
        try:
            with _PROCS_LOCK:
                _pr = _PROCS.get(_pid)
                _prc = dict(_pr) if isinstance(_pr, dict) else None
        except Exception:
            _prc = None
        if not _prc:
            return {"ok": False, "err": "no such process: %s" % _id}
        if not _mine(_prc.get("sid")):
            return {"ok": False, "err": "process belongs to another session"}
        try:
            _rr = _nt_process({"action": "kill", "pid": _pid})
            if isinstance(_rr, dict):
                _rr.setdefault("kind", "process")
                _rr.setdefault("id", str(_pid))
            return _rr if isinstance(_rr, dict) else {"ok": False, "err": "kill failed"}
        except Exception as _e:
            return {"ok": False, "err": "cancel process: %s" % str(_e)[:160]}
    return {"ok": False, "err": "unknown job id: %s" % _id[:80]}


