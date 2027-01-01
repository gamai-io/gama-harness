"""Extracted from gama_harness (gama_stop_apply); live harness context resolved at call time."""


def stop_apply(harness, sid="", scope="", token="", body=None):
    """STOP_APPLY_V2 (2026-10-22): sid -> per-sid; without sid -> per-client; global ONLY scope=global.

    Returns {ok, scope, sid, stopped, aborted, file}. Does not raise exceptions.
    """
    h = harness
    STOP_PATH = h.STOP_PATH
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _OC_ACTIVE_SID = h._OC_ACTIVE_SID
    _STOP_SID_CLIENT = h._STOP_SID_CLIENT
    _STOP_SID_CLIENT_LOCK = h._STOP_SID_CLIENT_LOCK
    _cancel_sid_io = h._cancel_sid_io
    _emit_stop_event = h._emit_stop_event
    _sid_lock_reset = h._sid_lock_reset
    _stop_client_file = h._stop_client_file
    _stop_client_key = h._stop_client_key
    _stop_file = h._stop_file
    _stop_flag_set = h._stop_flag_set
    _task_state_save = h._task_state_save
    abort_active_oc = h.abort_active_oc
    os = h.os
    time = h.time
    _sid = str(sid or "").strip()
    _scope = str(scope or "").strip().lower()
    _tok = str(token or "")
    _file = ""
    try:
        if _sid:
            _file = _stop_file(_sid)
            _scope = "sid"
        elif _scope == "global":
            _file = STOP_PATH
            _scope = "global"
        else:
            _file = _stop_client_file(_tok)
            if not _file:
                return {"ok": False, "err": "sid ili scope=global (ili klijentski token) je obavezan",
                        "scope": "", "sid": "", "stopped": False, "aborted": False}
            _scope = "client"
        with open(_file, "w", encoding="utf-8") as _f:
            _f.write(str(int(time.time())))
        if _sid:
            try:
                _task_state_save(_sid, "", "stopped")
            except Exception:
                pass
            _stop_flag_set(_sid)  # CRITICAL_STOP_FLAG_V1
            _sid_lock_reset(_sid)  # STOP_LOCK_RESET_V1
            try:
                _cancel_sid_io(_sid)
            except Exception:
                pass
            try:  # STOP_CHILDREN_V1: propagate stop to running subagents
                with _ACTIVE_SUBS_LOCK:
                    _kids = [str(v.get("sub_sid") or "") for v in _ACTIVE_SUBS.values()
                             if str(v.get("status") or "") == "running" and str(v.get("parent_sid") or "") == _sid]
                for _ks in _kids:
                    if _ks:
                        try:
                            _stop_flag_set(_ks)
                        except Exception:
                            pass
                        try:
                            _stop_file(_ks)
                            with open(_stop_file(_ks), "w", encoding="utf-8") as _kf:
                                _kf.write(str(int(time.time())))
                        except Exception:
                            pass
                        try:
                            _cancel_sid_io(_ks)
                        except Exception:
                            pass
            except Exception:
                pass
        _emit_stop_event(_sid)
    except Exception as _e:
        return {"ok": False, "err": str(_e)[:160], "scope": _scope, "sid": _sid,
                "stopped": False, "aborted": False}
    _ab = False
    try:
        _act_sid = str(_OC_ACTIVE_SID[0] or "")
        _act_key = ""
        if _act_sid:
            with _STOP_SID_CLIENT_LOCK:
                _act_key = _STOP_SID_CLIENT.get(_act_sid) or ""
        if _scope == "global":
            _ab = abort_active_oc()
        elif _sid and _act_sid == _sid:
            _ab = abort_active_oc(_sid)
        elif _scope == "client" and _act_key and _act_key == _stop_client_key(_tok):
            _ab = abort_active_oc(_sid)
    except Exception:
        _ab = False
    return {"ok": True, "scope": _scope, "sid": _sid, "stopped": True,
            "aborted": bool(_ab), "file": os.path.basename(_file)}


