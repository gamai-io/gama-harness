"""Extracted from gama_harness (gama_subagent_tools); live harness context resolved at call time."""
import threading as _cthreading

_BG_QUEUE = {}
_BG_QUEUE_LOCK = _cthreading.RLock()
_BG_QSEQ = [0]


def _next_queue_seq():
    with _BG_QUEUE_LOCK:
        _BG_QSEQ[0] += 1
        return _BG_QSEQ[0]


def _cancel_token_sid(sid, reason="cancelled"):
    try:
        from gama_core.agent.cancel_token import cancel_sid as _cs
        _cs(sid, reason)
    except Exception:
        pass


def tool_subagent_bg(harness, args):
    """SUBAGENT_BG_V1: start sub-agent in background, return id immediately (queue when over limit)."""
    h = harness
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER_V = h._CUR_USER_V
    _MISSING = h._MISSING
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _SUBAGENT_BG_MAX = h._SUBAGENT_BG_MAX
    _SUBAGENT_MAX_DEPTH = h._SUBAGENT_MAX_DEPTH
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _SUB_DEPTH = h._SUB_DEPTH
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _bg_subs_ensure_loaded = h._bg_subs_ensure_loaded
    _bg_subs_notify = h._bg_subs_notify
    _bg_subs_save = h._bg_subs_save
    _external_profile = h._external_profile
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _no_limit = h._no_limit
    _plan_mode_set = h._plan_mode_set
    _profile = h._profile
    _push_notify_async = h._push_notify_async
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _superadmin = h._superadmin
    _threading = h._threading
    _token_admin_ok = h._token_admin_ok
    emit_event = h.emit_event
    log = h.log
    time = h.time
    tool_subagent = h.tool_subagent
    try:
        _bg_subs_ensure_loaded()
        _a = args if isinstance(args, dict) else {}
        _desc_bg = str(_a.get("description") or "").strip()[:160]
        _bt0 = str(_a.get("task") or "").strip()
        _bp0 = str(_a.get("prompt") or "").strip()
        _t = _bt0
        if _bp0 and _bp0 not in _t:
            _t = (_t + "\n\n" + _bp0).strip() if _t else _bp0
        if not _t:
            return {"ok": False, "err": "task/prompt je obavezan"}
        try:
            _ext_bg = bool(_external_profile())
            _pf_bg0 = False if _ext_bg else bool(_superadmin(str(_CUR_SID_V.get() or "")) or _no_limit() or _token_admin_ok())
            _md_bg0 = _SUBAGENT_MAX_DEPTH if _ext_bg else (max(_SUBAGENT_MAX_DEPTH, 2) if _pf_bg0 else _SUBAGENT_MAX_DEPTH)
            _d_bg = int(getattr(_SUB_DEPTH, "d", 0) or 0)
            if str(_CUR_SID_V.get() or "").startswith("sub-"):
                _d_bg = max(_d_bg, 1)
            if _d_bg >= _md_bg0:
                return {"ok": False, "guard": "recursion", "err": "subagent_bg max depth %d dostignut" % _md_bg0}
        except Exception:
            pass
        _ms = max(1, min(_SUBAGENT_MAX_STEPS, int(_a.get("max_steps") or _SUBAGENT_MAX_STEPS)))
        try:
            _pdepth_bg = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _pdepth_bg = 0
        try:
            _pspec_bg = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _pspec_bg = _MISSING
        _bg_ta = _a.get("tools_allow")
        _bg_td = _a.get("tools_deny")
        _bg_sb = str(_a.get("sandbox") or "auto")
        _bg_iso = str(_a.get("isolation") or "none")
        _id = "bg_%d_%s" % (int(time.time() * 1000), __import__("uuid").uuid4().hex[:8])
        _PPbg0 = None
        _bg_active_prof = None
        try:
            _bg_sid = str(_CUR_SID_V.get() or "")
            _bg_tok = str(_CUR_TOKEN_V.get() or "")
            _bg_prof = getattr(_PROFILE_V, "val", None) or _profile()
            _bg_user = str(_CUR_USER_V.get() or "")
            _bg_model = _model_override_get()
            _bg_planmode = str(_PLAN_MODE_V.get() or "")
            _bg_pspec_live = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _bg_sid, _bg_tok, _bg_prof, _bg_user = "", "", None, ""
            _bg_model, _bg_planmode = None, ""
            _bg_pspec_live = _MISSING
        try:
            import gama_permission_profiles as _PPbg0
            _bg_active_prof = _PPbg0.get_active_profile()
        except Exception:
            _PPbg0 = None
        _bg_child_prof = None
        try:
            import gama_permission_modes as _PMbg2
            _bg_child_prof = _PMbg2.child_profile_for_sid(_bg_sid, parent_profile=_bg_active_prof, kind="subagent")
        except Exception:
            _bg_child_prof = _bg_active_prof
        _payload = {
            "id": _id, "task": _t, "desc": _desc_bg, "max_steps": _ms,
            "tools_allow": _bg_ta, "tools_deny": _bg_td, "sandbox": _bg_sb, "isolation": _bg_iso,
            "kind": str(_a.get("kind") or ""), "agent": str(_a.get("agent") or ""),
            "model_arg": _a.get("model"), "auto_merge": bool(_a.get("auto_merge")),
            "keep": bool(_a.get("keep")), "repo": _a.get("repo"),
            "parent_sid": _bg_sid, "parent_tok": _bg_tok, "prof": _bg_prof,
            "user": _bg_user, "model_override": _bg_model, "plan_mode": _bg_planmode,
            "pspec_live": _bg_pspec_live, "has_pspec_live": bool(_bg_pspec_live is not _MISSING),
            "parent_spec": _pspec_bg, "parent_depth": _pdepth_bg,
            "child_prof": _bg_child_prof, "persistent": bool(_a.get("persistent")),
        }
        _is_queued = False
        _qpos = 0
        with _BG_SUBS_LOCK:
            _run_n = sum(1 for v in _BG_SUBS.values()
                         if isinstance(v, dict) and str(v.get("status")) == "running")
            if _run_n >= _SUBAGENT_BG_MAX:
                _is_queued = True
                _qseq = _next_queue_seq()
                _now_q = time.time()
                _BG_SUBS[_id] = {"id": _id, "task": _t[:300], "description": _desc_bg,
                                 "status": "queued", "ts": _now_q, "parent_sid": _bg_sid,
                                 "ok": None, "say": "", "steps": None,
                                 "persistent": bool(_a.get("persistent")),
                                 "queue_seq": _qseq, "queued_ts": _now_q}
                with _BG_QUEUE_LOCK:
                    _BG_QUEUE[_id] = _payload
                try:
                    _qpos = sum(1 for v in _BG_SUBS.values()
                                if isinstance(v, dict) and str(v.get("status")) == "queued"
                                and float(v.get("queue_seq") or 0) <= float(_qseq))
                except Exception:
                    _qpos = 1
            else:
                _BG_SUBS[_id] = {"id": _id, "task": _t[:300], "description": _desc_bg,
                                 "status": "running", "ts": time.time(),
                                 "parent_sid": _bg_sid, "ok": None, "say": "", "steps": None,
                                 "persistent": bool(_a.get("persistent"))}
        _bg_subs_save()

        def _launch(_pl):
            _jid = _pl.get("id")

            def _run_inner():
                _t0 = time.time()
                try:
                    try:  # SUBAGENT_BG_CTX_V1
                        _CUR_SID_V.set(_pl.get("parent_sid") or "")
                        _CUR_TOKEN_V.set(_pl.get("parent_tok") or "")
                        _set_cur_sid(_pl.get("parent_sid") or "")
                        _set_profile(_pl.get("prof") or _profile() or "external")
                        _CUR_USER_V.set(_pl.get("user") or "")
                        if _pl.get("model_override"):
                            _model_override_set(_pl.get("model_override"))
                        if _pl.get("plan_mode"):
                            _plan_mode_set(_pl.get("plan_mode"))
                        try:
                            if _pl.get("has_pspec_live"):
                                _TOOLSPEC_TLS.raw = _pl.get("pspec_live")
                        except Exception:
                            pass
                    except Exception:
                        pass
                    try:
                        log("SUBAGENT_BG: start %s" % _jid)
                    except Exception:
                        pass
                    with _BG_SUBS_LOCK:
                        _pre_cancelled = bool((_BG_SUBS.get(_jid) or {}).get("status") == "cancelled")
                    if _pre_cancelled:
                        _r = {"ok": False, "cancelled": True, "err": "cancelled"}
                    else:
                        try:
                            _r = tool_subagent(_pl.get("task") or "", max_steps=_pl.get("max_steps"),
                                               tools_allow=_pl.get("tools_allow"), tools_deny=_pl.get("tools_deny"),
                                               sandbox=_pl.get("sandbox") or "auto",
                                               isolation=_pl.get("isolation") or "none",
                                               kind=_pl.get("kind") or "", agent=_pl.get("agent") or "",
                                               model=_pl.get("model_arg"),
                                               auto_merge=bool(_pl.get("auto_merge")),
                                               keep=bool(_pl.get("keep")), repo=_pl.get("repo"),
                                               _parent_spec=_pl.get("parent_spec"),
                                               _parent_depth=_pl.get("parent_depth") or 0,
                                               description=_pl.get("desc") or "", _bg_id=_jid)
                        except Exception as _e:
                            _r = {"ok": False, "err": str(_e)[:200]}
                    if not isinstance(_r, dict):
                        _r = {"ok": False, "err": str(_r)[:200]}
                    try:
                        log("SUBAGENT_BG: done %s ok=%s" % (_jid, bool(_r.get("ok"))))
                    except Exception:
                        pass
                    with _BG_SUBS_LOCK:
                        if _jid in _BG_SUBS:
                            if _BG_SUBS[_jid].get("status") == "cancelled" or _r.get("cancelled"):
                                _BG_SUBS[_jid].update({"status": "cancelled", "ok": False, "cancelled": True,
                                                       "say": str(_r.get("say") or "")[:4000],
                                                       "steps": _r.get("steps"), "ms": int((time.time() - _t0) * 1000),
                                                       "err": "cancelled"})
                            else:
                                _BG_SUBS[_jid].update({"status": "done", "ok": bool(_r.get("ok")),
                                                       "say": str(_r.get("say") or "")[:4000],
                                                       "steps": _r.get("steps"), "ms": int((time.time() - _t0) * 1000),
                                                       "err": str(_r.get("err") or "")[:300],
                                                       "usage": _r.get("usage"), "model": _r.get("model"),
                                                       "learnings": _r.get("learnings"),
                                                       "tools_restricted": _r.get("tools_restricted"),
                                                       "sub_sid": _r.get("sub_sid"), "engine": _r.get("engine")})
                    try:
                        _bg_subs_save()
                    except Exception:
                        pass
                    try:
                        with _BG_SUBS_LOCK:
                            _bg_rec = dict(_BG_SUBS.get(_jid) or {})
                        _bg_subs_notify(_bg_rec.get("parent_sid") or _r.get("parent_sid"), _jid, _bg_rec or _r)
                    except Exception:
                        pass
                    try:
                        emit_event({"type": "subagent_done", "sid": str(_r.get("parent_sid") or ""),
                                    "id": _jid, "sub_sid": _r.get("sub_sid") or "",
                                    "ok": bool(_r.get("ok")), "say": str(_r.get("say") or "")[:500]})
                    except Exception:
                        pass
                    try:  # WEBPUSH_SUBAGENT_DONE_V1
                        _push_notify_async("GAMACODE — subagent finished", str((_r or {}).get("say") or "")[:140],
                                           tag="sub-" + str(_jid),
                                           url="/ui?sid=" + str((_r or {}).get("parent_sid") or ""))
                    except Exception:
                        pass
                finally:
                    try:
                        _drain()
                    except Exception:
                        pass

            def _run():
                _tok_bg = None
                try:
                    import gama_permission_profiles as _PPm
                    if isinstance(_pl.get("child_prof"), dict):
                        _tok_bg = _PPm.set_active_profile(_pl.get("child_prof"))
                except Exception:
                    _tok_bg = None
                try:
                    return _run_inner()
                finally:
                    try:
                        if _tok_bg is not None:
                            import gama_permission_profiles as _PPm2
                            _PPm2.reset_active_profile(_tok_bg)
                    except Exception:
                        pass

            _threading.Thread(target=_run, daemon=True, name="subagent-bg").start()
            return True

        def _drain():
            try:
                while True:
                    _payload_q = None
                    with _BG_SUBS_LOCK:
                        with _BG_QUEUE_LOCK:
                            for _qk in list(_BG_QUEUE.keys()):
                                _qv = _BG_SUBS.get(_qk)
                                if not isinstance(_qv, dict) or str(_qv.get("status")) in ("cancelled", "done", "failed"):
                                    _BG_QUEUE.pop(_qk, None)
                        _rn = sum(1 for _v in _BG_SUBS.values()
                                  if isinstance(_v, dict) and str(_v.get("status")) == "running")
                        if _rn >= _SUBAGENT_BG_MAX:
                            break
                        _cands = []
                        with _BG_QUEUE_LOCK:
                            for _qk, _qv in list(_BG_SUBS.items()):
                                if not isinstance(_qv, dict) or str(_qv.get("status")) != "queued":
                                    continue
                                if _qk not in _BG_QUEUE:
                                    continue
                                try:
                                    _sq = float(_qv.get("queue_seq") or 0)
                                except Exception:
                                    _sq = 0.0
                                try:
                                    _ts = float(_qv.get("ts") or 0)
                                except Exception:
                                    _ts = 0.0
                                _cands.append((_sq, _ts, _qk))
                            if not _cands:
                                break
                            _cands.sort()
                            _pick = _cands[0][2]
                            _payload_q = _BG_QUEUE.pop(_pick, None)
                        if not isinstance(_payload_q, dict):
                            break
                        _rec = _BG_SUBS.get(_pick)
                        if not isinstance(_rec, dict) or str(_rec.get("status")) != "queued":
                            continue
                        _rec.update({"status": "running", "started_ts": time.time()})
                    try:
                        _launch(_payload_q)
                    except Exception as _le:
                        try:
                            log("SUBAGENT_BG: drain launch fail %s" % str(_le)[:120])
                        except Exception:
                            pass
                        _lid = str(_payload_q.get("id") or "")
                        try:
                            with _BG_SUBS_LOCK:
                                if _lid in _BG_SUBS and _BG_SUBS[_lid].get("status") == "running":
                                    _BG_SUBS[_lid].update({"status": "done", "ok": False, "err": "launch failed"})
                        except Exception:
                            pass
                        try:
                            _bg_subs_save()
                        except Exception:
                            pass
                        continue
                    try:
                        _bg_subs_save()
                    except Exception:
                        pass
            except Exception:
                pass

        if _is_queued:
            return {"ok": True, "id": _id, "status": "queued",
                    "queue_position": int(_qpos or 1),
                    "hint": "Queued (position %d); provjeri sa subagent_status id=%s" % (int(_qpos or 1), _id)}
        _launch(_payload)
        return {"ok": True, "id": _id, "status": "running",
                "hint": "Provjeri sa subagent_status id=%s" % _id}
    except Exception as e:
        return {"ok": False, "err": "subagent_bg: %s" % str(e)[:200]}


def tool_subagent_batch(harness, args):
    """SUBAGENT_BATCH_V1: multiple sub-agents in parallel (default concurrency 8, env GAMA_SUBAGENT_BATCH_MAX up to 16; queue up to GAMA_SUBAGENT_BATCH_QUEUE_MAX default 64)."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER_V = h._CUR_USER_V
    _MISSING = h._MISSING
    _PLAN_MODE_V = h._PLAN_MODE_V
    _PROFILE_V = h._PROFILE_V
    _SUBAGENT_MAX_DEPTH = h._SUBAGENT_MAX_DEPTH
    _SUBAGENT_MAX_STEPS = h._SUBAGENT_MAX_STEPS
    _SUB_DEPTH = h._SUB_DEPTH
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _deadline_mark = h._deadline_mark
    _external_profile = h._external_profile
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _no_limit = h._no_limit
    _plan_mode_set = h._plan_mode_set
    _profile = h._profile
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _stop_flag_set = h._stop_flag_set
    _superadmin = h._superadmin
    _token_admin_ok = h._token_admin_ok
    os = h.os
    time = h.time
    tool_subagent = h.tool_subagent
    try:
        _a = args if isinstance(args, dict) else {}
        try:
            _batch_max = max(2, min(16, int(os.environ.get("GAMA_SUBAGENT_BATCH_MAX", "8") or "8")))
        except Exception:
            _batch_max = 8
        try:
            _qenv = int(os.environ.get("GAMA_SUBAGENT_BATCH_QUEUE_MAX", "64") or "64")
        except Exception:
            _qenv = 64
        _queue_max = max(_batch_max, min(512, _qenv))
        _tasks = _a.get("tasks")
        if not isinstance(_tasks, list) or not _tasks:
            return {"ok": False,
                    "err": "tasks must be a non-empty list (max %d parallel (queue up to %d))" % (
                        _batch_max, _queue_max)}
        _requested_n = len(_tasks)
        try:
            _cur_is_sub = str(_CUR_SID_V.get() or "").startswith("sub-")
        except Exception:
            _cur_is_sub = False
        if _cur_is_sub:
            _batch_max = min(_batch_max, 2)  # child fanout concurrency cap (no task truncation)
            _queue_max = max(_batch_max, min(512, _qenv))
        _truncated_n = max(0, _requested_n - _queue_max)
        _tasks = _tasks[:_queue_max]
        try:
            _depth = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _depth = 0
        if _cur_is_sub:
            _depth = max(_depth, 1)
        try:
            _ext_bt = bool(_external_profile())
            _pf_b = False if _ext_bt else bool(_superadmin(str(_CUR_SID_V.get() or "")) or _no_limit() or _token_admin_ok())
        except Exception:
            _ext_bt = bool(_external_profile())
            _pf_b = False
        _maxd_b = _SUBAGENT_MAX_DEPTH if _ext_bt else (max(_SUBAGENT_MAX_DEPTH, 2) if _pf_b else _SUBAGENT_MAX_DEPTH)
        if _depth >= _maxd_b:
            return {"ok": False, "guard": "recursion",
                    "err": "SUBAGENT_BATCH max depth %d dostignut" % _maxd_b}
        _def_ms = max(2, min(_SUBAGENT_MAX_STEPS, int(_a.get("max_steps") or 12)))
        try:
            _pdepth_b = int(getattr(_SUB_DEPTH, "d", 0) or 0)
        except Exception:
            _pdepth_b = 0
        try:
            _pspec_b = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        except Exception:
            _pspec_b = _MISSING
        try:
            _batch_tmo = float(os.environ.get("GAMA_SUBAGENT_BATCH_TIMEOUT") or 1800)
        except Exception:
            _batch_tmo = 1800.0
        _batch_deadline = time.time() + _batch_tmo
        try:
            _pb_sid = str(_CUR_SID_V.get() or "")
            _pb_tok = str(_CUR_TOKEN_V.get() or "")
            _pb_prof = getattr(_PROFILE_V, "val", None) or _profile()
            _pb_user = str(_CUR_USER_V.get() or "")
            _pb_model = _model_override_get()
            _pb_planmode = str(_PLAN_MODE_V.get() or "")
        except Exception:
            _pb_sid, _pb_tok, _pb_prof, _pb_user = "", "", None, ""
            _pb_model, _pb_planmode = None, ""
        try:
            import gama_permission_profiles as _PPb0
            _pb_active_prof = _PPb0.get_active_profile()
        except Exception:
            _PPb0 = None
            _pb_active_prof = None
        try:
            import gama_permission_modes as _PMb1
            _pb_child_prof = _PMb1.child_profile_for_sid(_pb_sid, parent_profile=_pb_active_prof, kind="subagent")
        except Exception:
            _pb_child_prof = _pb_active_prof

        def _one_inner(_it):
            try:  # SUBAGENT_BATCH_CTX_V1 (20.12.2026): ThreadPoolExecutor cuva contextvars
                _CUR_SID_V.set(_pb_sid)
                _CUR_TOKEN_V.set(_pb_tok)
                _set_cur_sid(_pb_sid)
                _set_profile(_pb_prof or _profile() or "external")
                _CUR_USER_V.set(_pb_user)
                if _pb_model:
                    _model_override_set(_pb_model)
                if _pb_planmode:
                    _plan_mode_set(_pb_planmode)
            except Exception:
                pass
            if isinstance(_it, str):
                _t, _ms = _it, _def_ms
            elif isinstance(_it, dict):
                _t, _ms = str(_it.get("task") or ""), max(2, min(_SUBAGENT_MAX_STEPS, int(_it.get("max_steps") or _def_ms)))
            else:
                _t, _ms = str(_it), _def_ms
            _t0 = time.time()
            _allow = None
            _deny = None
            _sbx = "auto"
            _iso = "none"
            _am = False
            _kp = False
            _rp = None
            _bkind = ""
            _bagent = ""
            _bmodel = None
            if isinstance(_it, dict):
                if "tools_allow" in _it and _it.get("tools_allow") is not None:
                    _allow = _it.get("tools_allow")
                if _it.get("tools_deny") is not None:
                    _deny = _it.get("tools_deny")
                _sbx = str(_it.get("sandbox") or "auto")
                if str(_it.get("isolation") or "") == "worktree":
                    _iso = "worktree"
                _am = bool(_it.get("auto_merge"))
                _kp = bool(_it.get("keep"))
                _rp = _it.get("repo")
                _bkind = str(_it.get("kind") or "")
                _bagent = str(_it.get("agent") or "")
                _bmodel = _it.get("model")
                if _it.get("max_steps"):
                    _ms = max(2, min(12, int(_it.get("max_steps"))))
            try:
                _r = tool_subagent(_t, max_steps=_ms, tools_allow=_allow, tools_deny=_deny,
                                   sandbox=_sbx, isolation=_iso, auto_merge=_am, keep=_kp, repo=_rp,
                                   kind=_bkind, agent=_bagent, model=_bmodel,
                                   _parent_spec=_pspec_b, _parent_depth=_pdepth_b,
                                   _deadline_ts=_batch_deadline)
            except Exception as _e:
                _r = {"ok": False, "err": str(_e)[:200]}
            return {"task": _t[:200], "ok": bool(_r.get("ok")), "say": str(_r.get("say") or "")[:2200],
                    "err": str(_r.get("err") or "")[:300], "sub_sid": _r.get("sub_sid"),
                    "full_access": _r.get("full_access"), "tools_restricted": _r.get("tools_restricted"),
                    "learnings": _r.get("learnings"),
                    "steps": _r.get("steps"), "engine": _r.get("engine"),
                    "usage": _r.get("usage"), "ms": int((time.time() - _t0) * 1000)}

        def _one(_it):
            _tok_b = None
            try:
                if _PPb0 is not None and isinstance(_pb_child_prof, dict):
                    _tok_b = _PPb0.set_active_profile(_pb_child_prof)
            except Exception:
                _tok_b = None
            try:
                return _one_inner(_it)
            finally:
                try:
                    if _PPb0 is not None and _tok_b is not None:
                        _PPb0.reset_active_profile(_tok_b)
                except Exception:
                    pass
        import concurrent.futures as _cfb
        _t0 = time.time()
        _tout = _batch_tmo
        _res = []
        _ex = _cfb.ThreadPoolExecutor(max_workers=min(_batch_max, len(_tasks)))
        try:
            _fut_order = []
            for _t in _tasks:
                try:
                    _fut_order.append((_ex.submit(_one, _t), _t))
                except Exception as _se:
                    _fut_order.append((None, _t))
            _futs = {_f: _t for _f, _t in _fut_order if _f is not None}
            _done, _notdone = _cfb.wait(list(_futs.keys()), timeout=_tout)
            for _f, _t in _fut_order:
                if _f is None:
                    _res.append({"task": str(_t)[:200], "ok": False, "err": "submit failed", "say": ""})
                elif _f in _done:
                    try:
                        _res.append(_f.result())
                    except Exception as _e:
                        _res.append({"task": str(_t)[:200], "ok": False, "err": str(_e)[:120], "say": ""})
                else:
                    _res.append({"task": str(_t)[:200], "ok": False, "err": "timeout %ss" % int(_tout),
                                 "say": "", "steps": None})
            try:  # BATCH_TIMEOUT_CHILD_STOP_V1: stop still-running children
                _psid_b = str(_CUR_SID_V.get() or "")
                with _ACTIVE_SUBS_LOCK:
                    _kids_b = [k for k, v in _ACTIVE_SUBS.items()
                               if str(v.get("status") or "") == "running" and str(v.get("parent_sid") or "") == _psid_b]
                for _kb in _kids_b:
                    try:
                        _stop_flag_set(_kb)
                        _deadline_mark(_kb)
                    except Exception:
                        pass
                    try:
                        _cancel_token_sid(_kb, "cancelled")
                    except Exception:
                        pass
            except Exception:
                pass
        finally:
            try:
                _ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        _out_b = {"ok": any(x.get("ok") for x in _res), "count": len(_res),
                  "requested": _requested_n, "parallel": len(_tasks) > 1,
                  "queued": max(0, len(_tasks) - _batch_max),
                  "max_parallel": min(_batch_max, len(_tasks)),
                  "wall_ms": int((time.time() - _t0) * 1000), "results": _res}
        if _truncated_n:
            _out_b["truncated"] = _truncated_n
            _out_b["max_tasks"] = _queue_max
        return _out_b
    except Exception as e:
        return {"ok": False, "err": "subagent_batch: %s" % str(e)[:200]}


def subagent_wait_background(harness, sub_sid, start_ts=None, timeout_s=None, poll_s=0.25):
    """OPENCODE_27_WAIT_BG_V1: subagent waits for non-persistent background jobs it started before reporting."""
    h = harness
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _BG_SUBS = h._BG_SUBS
    _BG_SUBS_LOCK = h._BG_SUBS_LOCK
    _PROCS = h._PROCS
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_proc_state = h._nt_proc_state
    _stop_flagged = h._stop_flagged
    job_list = h.job_list
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    _sid = str(sub_sid or "")
    _since = float(start_ts or 0.0) - 0.05

    def _active():
        act = {"processes": [], "subagents": [], "jobs": []}
        try:
            with _PROCS_LOCK:
                for _pid, _r in list(_PROCS.items()):
                    if str(_r.get("sid") or "") != _sid:
                        continue
                    if float(_r.get("t0") or 0) < _since or _r.get("persistent"):
                        continue
                    if _nt_proc_state(_r) == "running":
                        act["processes"].append(int(_pid))
        except Exception:
            pass
        try:
            with _BG_SUBS_LOCK:
                for _k, _v in list(_BG_SUBS.items()):
                    if str(_v.get("parent_sid") or "") != _sid:
                        continue
                    if float(_v.get("ts") or 0) < _since or _v.get("persistent"):
                        continue
                    if str(_v.get("status") or "") in ("running", "queued", "starting"):
                        act["subagents"].append(str(_k))
        except Exception:
            pass
        try:
            with _BG_LOCK:
                for _k, _v in list(_BG_JOBS.items()):
                    if str(_v.get("sid") or "") != _sid:
                        continue
                    if float(_v.get("ts") or 0) < _since:
                        continue
                    if str(_v.get("state") or "") in ("running", "queued"):
                        act["jobs"].append(str(_k))
            for _j in (job_list().get("jobs") or []):
                if (str(_j.get("sid") or "") == _sid
                        and str(_j.get("status") or "") in ("running", "queued")):
                    if str(_j.get("id") or "") not in act["jobs"]:
                        act["jobs"].append(str(_j.get("id") or ""))
        except Exception:
            pass
        return act

    if timeout_s is None:
        try:
            timeout_s = float(os.environ.get("GAMA_SUBAGENT_WAIT_BG_S", "300") or 300)
        except Exception:
            timeout_s = 300.0
    try:
        timeout_s = max(0.0, float(timeout_s))
    except Exception:
        timeout_s = 300.0
    t0 = time.time()
    deadline = t0 + timeout_s
    waited = False
    while True:
        _act = _active()
        if not (_act["processes"] or _act["subagents"] or _act["jobs"]):
            break
        waited = True
        if time.time() >= deadline:
            break
        try:
            if stop_requested(_sid) or _stop_flagged(_sid):
                break
        except Exception:
            pass
        time.sleep(max(0.05, float(poll_s)))
    _pending = _active()
    _out = {"waited_s": round(time.time() - t0, 2), "waited": waited,
            "pending": len(_pending["processes"]) + len(_pending["subagents"]) + len(_pending["jobs"]),
            "items": []}
    _out["timed_out"] = bool(_out["pending"])
    try:
        with _PROCS_LOCK:
            _ps = [dict(_v, pid=_p) for _p, _v in _PROCS.items()
                   if str(_v.get("sid") or "") == _sid and float(_v.get("t0") or 0) >= _since]
        for _r in _ps:
            if _r.get("persistent"):
                _out["items"].append({"kind": "process", "pid": _r.get("pid"), "persistent": True,
                                      "status": "persistent_skipped",
                                      "cmd": str(_r.get("cmd") or "")[:120]})
                continue
            _tail = ""
            try:
                if _r.get("log") and os.path.isfile(str(_r["log"])):
                    with open(str(_r["log"]), encoding="utf-8", errors="replace") as _f:
                        _tail = _f.read()[-240:]
            except Exception:
                _tail = ""
            _out["items"].append({"kind": "process", "pid": _r.get("pid"),
                                  "status": _nt_proc_state(_r), "rc": _r.get("rc"),
                                  "cmd": str(_r.get("cmd") or "")[:120], "tail": _tail})
    except Exception:
        pass
    try:
        with _BG_SUBS_LOCK:
            _bs = [dict(_v, id=_k) for _k, _v in _BG_SUBS.items()
                   if str(_v.get("parent_sid") or "") == _sid and float(_v.get("ts") or 0) >= _since]
        for _r in _bs:
            _out["items"].append({"kind": "subagent", "id": _r.get("id"), "status": _r.get("status"),
                                  "ok": _r.get("ok"), "persistent": bool(_r.get("persistent")),
                                  "say": str(_r.get("say") or "")[:240]})
    except Exception:
        pass
    try:
        with _BG_LOCK:
            _js = [dict(_v, job_id=_k) for _k, _v in _BG_JOBS.items()
                   if str(_v.get("sid") or "") == _sid and float(_v.get("ts") or 0) >= _since]
        for _r in _js:
            _rr = _r.get("result") or {}
            _out["items"].append({"kind": "chat", "id": _r.get("job_id"), "status": _r.get("state"),
                                  "say": str(_rr.get("say") or "")[:240] if isinstance(_rr, dict) else ""})
    except Exception:
        pass
    if waited:
        try:
            log("SUBAGENT_WAIT_BG_V1: sub=%s waited=%.2fs items=%d pending=%d" % (
                _sid[:24], _out["waited_s"], len(_out["items"]), _out["pending"]))
        except Exception:
            pass
    return _out


