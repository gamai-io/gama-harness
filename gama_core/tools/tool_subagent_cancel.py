"""Extracted from gama_harness (gama_tool_subagent_cancel); live harness context resolved at call time."""


def tool_subagent_cancel(harness, args):
    """SUBAGENT_CANCEL_V1: cancel/stop a running background OR synchronous subagent (own sid stop flag)."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _bg_subs_ensure_loaded = h._bg_subs_ensure_loaded
    _bg_subs_save = h._bg_subs_save
    _cancel_sid_io = h._cancel_sid_io
    _no_limit = h._no_limit
    _stop_flag_set = h._stop_flag_set
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    stop_apply = h.stop_apply
    try:
        _bg_subs_ensure_loaded()
        _a = args if isinstance(args, dict) else {}
        _id = str(_a.get("id") or _a.get("sub_id") or _a.get("sub_sid") or _a.get("bg_id") or "").strip()
        _all = bool(_a.get("all"))
        targets = []
        with _ACTIVE_SUBS_LOCK:
            _act = [dict(v) for v in _ACTIVE_SUBS.values()]
        with _BG_SUBS_LOCK:
            _bgs = {k: dict(v) for k, v in _BG_SUBS.items()}
        try:
            _curc = str(_CUR_SID_V.get() or "")
            _isadmc = bool(_superadmin(_curc) or _no_limit() or _token_admin_ok())
        except Exception:
            _curc, _isadmc = "", False
        def _own(x):
            _ps = str(x.get("parent_sid") or "")
            if _isadmc:
                return True
            if not _curc or not _ps:
                return False  # SUBAGENT_CANCEL_OWN_V3: strict owner session + parent_sid
            return bool(_ps == _curc)
        if _all:
            targets = [x for x in _act if x.get("status") == "running" and _own(x)]
            for k, v in _bgs.items():
                if v.get("status") in ("running", "queued") and _own(v) and not any(t.get("bg_id") == k for t in targets):
                    targets.append({"sub_sid": v.get("sub_sid") or "", "bg_id": k, "id": k})
        elif _id:
            for x in _act:
                if x.get("status") == "running" and _own(x) and _id in (x.get("sub_sid"), x.get("id"), x.get("bg_id")):
                    targets.append(x)
            if not targets and _id in _bgs and _bgs[_id].get("status") in ("running", "queued") and _own(_bgs[_id]):
                targets.append({"sub_sid": _bgs[_id].get("sub_sid") or "", "bg_id": _id, "id": _id})
        else:
            targets = [x for x in _act if x.get("status") == "running" and _own(x)]
        cancelled = []
        for t in targets:
            _sid = str(t.get("sub_sid") or "")
            _bgid = str(t.get("bg_id") or "")
            if _sid:
                try:
                    stop_apply(sid=_sid)
                except Exception:
                    pass
                try:
                    _stop_flag_set(_sid)
                except Exception:
                    pass
                try:
                    _cancel_sid_io(_sid)
                except Exception:
                    pass
                try:
                    from gama_core.agent.cancel_token import cancel_sid as _ct_cancel_sid
                    _ct_cancel_sid(_sid, "cancelled")
                except Exception:
                    pass
            if _bgid:
                with _BG_SUBS_LOCK:
                    if _bgid in _BG_SUBS:
                        _BG_SUBS[_bgid].update({"status": "cancelled", "ok": False, "cancelled": True, "err": "cancelled"})
            with _ACTIVE_SUBS_LOCK:
                for _k, _v in list(_ACTIVE_SUBS.items()):
                    if (_sid and _k == _sid) or (_bgid and _v.get("bg_id") == _bgid) or (_id and _v.get("id") == _id):
                        _v.update({"status": "cancelled", "ok": False, "cancelled": True})
            cancelled.append({"id": _bgid or _sid or _id, "sub_sid": _sid, "cancelled": True})
        try:
            _bg_subs_save()
        except Exception:
            pass
        return {"ok": bool(cancelled), "cancelled": cancelled, "count": len(cancelled),
                "err": "" if cancelled else "nema aktivnog subagenta za id '%s'" % _id[:80]}
    except Exception as e:
        return {"ok": False, "err": "subagent_cancel: %s" % str(e)[:150]}


