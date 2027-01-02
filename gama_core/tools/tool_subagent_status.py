"""Extracted from gama_harness (gama_tool_subagent_status); live harness context resolved at call time."""


def tool_subagent_status(harness, args):
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _bg_subs_ensure_loaded = h._bg_subs_ensure_loaded
    _no_limit = h._no_limit
    _subagent_hist_list = h._subagent_hist_list
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    try:
        _bg_subs_ensure_loaded()
        _a = args if isinstance(args, dict) else {}
        if _a.get("resume") or str(_a.get("action") or "") == "resume":
            try:
                _rq_fn = getattr(h, "resume_queued_bg", None)
                if not callable(_rq_fn):
                    from gama_core.agent.subagent_tools import resume_queued_bg as _rq_fn
                if not callable(_rq_fn):
                    return {"ok": False, "err": "resume unavailable",
                            "resumed": [], "skipped": [], "total_queued": 0}
                try:
                    return _rq_fn(h, limit=_a.get("limit"))
                except TypeError:
                    return _rq_fn(h)
            except Exception as _re:
                return {"ok": False, "err": "subagent_status resume: %s" % str(_re)[:150],
                        "resumed": [], "skipped": [], "total_queued": 0}
        _id = str(_a.get("id") or "").strip()
        if _a.get("list") or _a.get("action") == "list" or not _id:
            try:
                with _ACTIVE_SUBS_LOCK:
                    _act = [dict(v) for v in _ACTIVE_SUBS.values()]
            except Exception:
                _act = []
            try:
                with _BG_SUBS_LOCK:
                    _bgs = [dict(v) for v in _BG_SUBS.values()][-50:]
            except Exception:
                _bgs = []
            for _bx in _bgs:
                if isinstance(_bx, dict) and str(_bx.get("status") or "") == "queued":
                    _bx["resumable"] = bool(
                        (isinstance(_bx.get("queue_spec"), dict) and _bx.get("queue_spec"))
                        or (isinstance(_bx.get("job_spec"), dict) and _bx.get("job_spec")))
            try:
                _curst = str(_CUR_SID_V.get() or "")
                _isadm = False
                try:
                    _isadm = bool(_superadmin(_curst) or _no_limit() or _token_admin_ok())
                except Exception:
                    _isadm = False
                if _curst and not _isadm:
                    _act = [x for x in _act if str(x.get("parent_sid") or "") == _curst]
                    _bgs = [x for x in _bgs if str(x.get("parent_sid") or "") == _curst or str(x.get("parent_sid") or "") == ""]
            except Exception:
                pass
            try:  # include persisted finished subagents (merged into background for UI cards)
                _hist_l = _subagent_hist_list()
                _curh = str(_CUR_SID_V.get() or "")
                _isadmh = False
                try:
                    _isadmh = bool(_superadmin(_curh) or _no_limit() or _token_admin_ok())
                except Exception:
                    _isadmh = False
                if _curh and not _isadmh:
                    _hist_l = [x for x in _hist_l if str(x.get("parent_sid") or "") == _curh]
                _seen_h = {str(x.get("sub_sid") or x.get("id") or "") for x in _bgs}
                for _hx in _hist_l:
                    _hsid = str(_hx.get("sub_sid") or _hx.get("id") or "")
                    if _hsid and _hsid not in _seen_h:
                        _bgs.append(_hx); _seen_h.add(_hsid)
            except Exception:
                pass
            return {"ok": True, "list": True, "active": _act, "background": _bgs,
                    "running": sum(1 for x in _act if x.get("status") == "running")}
        with _BG_SUBS_LOCK:
            _r = _BG_SUBS.get(_id)
        if not _r:
            with _ACTIVE_SUBS_LOCK:
                for _x in _ACTIVE_SUBS.values():
                    if _id in (_x.get("sub_sid"), _x.get("id"), _x.get("bg_id")):
                        _r = dict(_x); break
        if not _r:
            for _hx in _subagent_hist_list(limit=200):
                if _id in (str(_hx.get("sub_sid") or ""), str(_hx.get("id") or ""), str(_hx.get("bg_id") or "")):
                    _r = dict(_hx); break
        if not _r:
            return {"ok": False, "err": "no background subagent: %s" % _id[:80]}
        try:
            _curst2 = str(_CUR_SID_V.get() or "")
            _isadm2 = bool(_superadmin(_curst2) or _no_limit() or _token_admin_ok())
            if _curst2 and not _isadm2 and str(_r.get("parent_sid") or "") != _curst2:
                return {"ok": False, "err": "forbidden: subagent belongs to another session"}
        except Exception:
            pass
        _out = dict(_r)
        _out["say"] = str(_out.get("say") or "")[:2000]
        _rok = _out.pop("ok", None)
        _res = {"ok": True, "call_ok": True, "result_ok": _rok, "subagent": _out}
        _res.update(_out)
        if _rok is not None:
            _res["result_ok"] = _rok
        return _res
    except Exception as e:
        return {"ok": False, "err": "subagent_status: %s" % str(e)[:150]}


