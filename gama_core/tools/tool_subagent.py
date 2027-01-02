"""Extracted from gama_harness (gama_tool_subagent); live harness context resolved at call time."""

_GAMA_DEFAULT_MISSING = object()


def tool_subagent(harness, task, kind="", agent="", model=None, max_steps=None, tools_allow=None, tools_deny=None, sandbox="auto", isolation="none", auto_merge=False, keep=False, repo=None, _parent_spec=_GAMA_DEFAULT_MISSING, _parent_depth=None, _deadline_ts=None, prompt="", description="", _bg_id=""):
    """Isolated sub-agent: new sid, internal loop, summary + usage; nesting bounded by GAMA_SUBAGENT_MAX_DEPTH (default 2).

    tools_allow/tools_deny/sandbox filter the sub-agent's tools (not OS isolation).
    isolation=worktree: git worktree in /tmp/gamacode_subwt/<id>, sub-agent works there,
    returns diff/patch; auto_merge=true only if test in worktree passed; keep preserves worktree.
    """
    _h = harness
    _BUDGET_TLS = _h._BUDGET_TLS
    _CHAT_HIST_CTX = _h._CHAT_HIST_CTX
    _CUR_SID_V = _h._CUR_SID_V
    _CUR_TOKEN_V = _h._CUR_TOKEN_V
    _MISSING = _h._MISSING
    if _parent_spec is _GAMA_DEFAULT_MISSING:
        _parent_spec = _MISSING
    _PUBMEM = _h._PUBMEM
    _REQ_USAGE = _h._REQ_USAGE
    _REQ_USAGE_LOCK = _h._REQ_USAGE_LOCK
    _REQ_USAGE_ORDER = _h._REQ_USAGE_ORDER
    _SUBAGENT_MAX_DEPTH = _h._SUBAGENT_MAX_DEPTH
    _SUBAGENT_MAX_STEPS = _h._SUBAGENT_MAX_STEPS
    _SUBAGENT_RESTRICTED_TOOLS = _h._SUBAGENT_RESTRICTED_TOOLS
    _SUBAGENT_TIMEOUT = _h._SUBAGENT_TIMEOUT
    _SUB_DEPTH = _h._SUB_DEPTH
    _TOOLSPEC_TLS = _h._TOOLSPEC_TLS
    _USAGE = _h._USAGE
    _USAGE_LOCK = _h._USAGE_LOCK
    _WT_TLS = _h._WT_TLS
    _agent_types_all = _h._agent_types_all
    _budget_begin = _h._budget_begin
    _budget_precheck = _h._budget_precheck
    _budget_state = _h._budget_state
    _budget_status = _h._budget_status
    _cwd_effective = _h._cwd_effective
    _external_profile = _h._external_profile
    _grant_set = _h._grant_set
    _hist_user_begin = _h._hist_user_begin
    _hk_emit = _h._hk_emit
    _known_tool_names = _h._known_tool_names
    _live_begin = _h._live_begin
    _live_end = _h._live_end
    _live_track_model = _h._live_track_model
    _llm_ctx_get = _h._llm_ctx_get
    _llm_ctx_set = _h._llm_ctx_set
    _model_canonical = _h._model_canonical
    _model_override_get = _h._model_override_get
    _no_limit = _h._no_limit
    _product_desktop = _h._product_desktop
    _req_usage = _h._req_usage
    _run_agent_bounded = _h._run_agent_bounded
    _running_add = _h._running_add
    _running_del = _h._running_del
    _sess_owner_claim = _h._sess_owner_claim
    _sess_owner_ok = _h._sess_owner_ok
    _sess_persist = _h._sess_persist
    _stop_flagged = _h._stop_flagged
    _subagent_active_set = _h._subagent_active_set
    _subagent_active_update = _h._subagent_active_update
    _subagent_build_prompt = _h._subagent_build_prompt
    _subagent_hist_add = _h._subagent_hist_add
    _subagent_link_bg = _h._subagent_link_bg
    _subagent_spec = _h._subagent_spec
    _subagent_spend_add = _h._subagent_spend_add
    _subagent_wait_background = _h._subagent_wait_background
    _subagent_worktree_create = _h._subagent_worktree_create
    _subagent_worktree_finish = _h._subagent_worktree_finish
    _superadmin = _h._superadmin
    _token_admin_ok = _h._token_admin_ok
    _tool_canon = _h._tool_canon
    _toolset_allowed = _h._toolset_allowed
    _toolset_current = _h._toolset_current
    _workdir_directive_root = _h._workdir_directive_root
    emit_event = _h.emit_event
    hashlib = _h.hashlib
    log = _h.log
    os = _h.os
    stop_requested = _h.stop_requested
    time = _h.time
    _desc0 = str(description or "").strip()[:160]
    _task0 = str(task or "").strip()
    _prompt0 = str(prompt or "").strip()
    task = _task0
    if _prompt0 and _prompt0 not in task:
        task = (task + "\n\n" + _prompt0).strip() if task else _prompt0
    if not task:
        return {"ok": False, "err": "task/prompt je obavezan"}
    try:
        cur_sid = str(_CUR_SID_V.get() or "")
    except Exception:
        cur_sid = ""
    # SUBAGENT_BATCH_DEADLINE_V1 (2026-12-15, deep audit): batch timeout se prenosi u dijete,
    if _deadline_ts is not None:
        try:
            if time.time() >= float(_deadline_ts) - 1.0:
                return {"ok": False, "err": "batch deadline exceeded", "timeout": True, "steps": 0}
        except Exception:
            pass
    depth = int(_parent_depth) if _parent_depth is not None else int(getattr(_SUB_DEPTH, "d", 0) or 0)
    if cur_sid.startswith("sub-"):
        depth = max(depth, 1)  # backstop if thread-local depth was not propagated
    _ext_sa = bool(_external_profile())
    try:
        _pf0 = False if _ext_sa else bool(_superadmin(cur_sid) or _no_limit() or _token_admin_ok())
    except Exception:
        _pf0 = False
    _pf0 = bool(_pf0 or ((not _ext_sa) and _product_desktop()))
    _maxd0 = _SUBAGENT_MAX_DEPTH if _ext_sa else (max(_SUBAGENT_MAX_DEPTH, 3) if _pf0 else _SUBAGENT_MAX_DEPTH)
    if depth >= _maxd0:
        return {"ok": False, "guard": "recursion",
                "err": "SUBAGENT_RECURSION: max depth %d dostignut (GAMA_SUBAGENT_MAX_DEPTH)." % _maxd0}
    try:
        _ms_initial = int(max_steps or _SUBAGENT_MAX_STEPS)
    except Exception:
        _ms_initial = _SUBAGENT_MAX_STEPS
    _ms_initial = max(1, min(_SUBAGENT_MAX_STEPS, _ms_initial))
    ms = _ms_initial
    h = hashlib.sha256((task + "|" + str(time.time_ns())).encode("utf-8")).hexdigest()[:12]
    sub_sid = "sub-" + h
    sub_rid = "subreq-" + h
    try:
        _bp = _budget_precheck([{"role": "user", "content": task}],
                               model=(str(model) if model else None),
                               sid=(cur_sid or None), max_out=512)
        if _bp:
            _bp.update({"sub_sid": sub_sid})
            return _bp
    except Exception:
        pass
    _parent_full = bool((not _external_profile()) and _product_desktop())
    try:
        _parent_full = bool(_parent_full or ((not _external_profile()) and (_superadmin(cur_sid) or _no_limit() or _token_admin_ok())))
    except Exception:
        pass
    _at_def = None
    try:
        _at_name = str(agent or kind or "").strip().lower()
        if _at_name:
            for _at in _agent_types_all():
                if str(_at.get("type") or "").lower() == _at_name:
                    _at_def = dict(_at)
                    if tools_allow is None:
                        _atl = list(_at.get("tools") or [])
                        if _atl and _atl != ["*"]:
                            tools_allow = _atl
                    break
    except Exception:
        _at_def = None
    # BATCH 183: agent frontmatter profile (mode/permission/steps/temperature/tools:*)
    _at_prof = None
    try:
        from gama_core.agent.agent_profile import resolve_agent_profile as _resolve_agent_profile
        _at_prof = _resolve_agent_profile(
            _at_def,
            caller_max_steps=(max_steps if max_steps not in (None, 0) else None),
            fallback_steps=_SUBAGENT_MAX_STEPS,
            max_steps=_SUBAGENT_MAX_STEPS,
            external_profile=_ext_sa,
            from_sub=bool(str(cur_sid or "").startswith("sub-")),
            tools_allow=tools_allow, tools_deny=tools_deny, sandbox=sandbox)
    except Exception:
        _at_prof = None
    if isinstance(_at_prof, dict):
        if not _at_prof.get("allowed_as_subagent", True):
            return {"ok": False, "guard": "agent_mode",
                    "err": "agent '%s' is primary-only (mode=primary) and cannot be run as subagent" % str(
                        _at_prof.get("name") or agent or kind or "")[:60]}
        try:
            ms = max(1, min(_SUBAGENT_MAX_STEPS, int(_at_prof.get("steps") or ms)))
        except Exception:
            pass
    _spec, _unk, _sb = _subagent_spec(tools_allow, tools_deny, sandbox)
    _restricted_req = bool((tools_allow is not None) or (tools_deny is not None)
                           or (str(sandbox or "auto").strip().lower() == "restricted"))
    try:
        _pspec0 = _parent_spec if _parent_spec is not _MISSING else getattr(_TOOLSPEC_TLS, "raw", _MISSING)
        if _pspec0 is _MISSING:
            try:
                _ts0 = _toolset_current()
                if _ts0 is not None:
                    _pspec0 = ",".join(sorted(_ts0))
            except Exception:
                pass
    except Exception:
        _pspec0 = _MISSING
    _from_sub = str(cur_sid or "").startswith("sub-")
    _prof_star = bool(isinstance(_at_prof, dict) and _at_prof.get("full_access_explicit"))
    # SECURITY: explicit tools:* never elevates an unprivileged caller; it only
    # preserves full access for an already-full parent with no restrictions.
    _eff_full = bool(_parent_full and not _restricted_req
                     and _pspec0 in (_MISSING, None) and not _from_sub)
    if _prof_star and _eff_full:
        try:
            log("SUBAGENT_AGENT_STAR_FULL_V1: agent=%s sub=%s explicit tools:* full access" % (
                str(agent or kind or "")[:40], sub_sid))
        except Exception:
            pass
    if _parent_full and _restricted_req:
        try:
            log("SUBAGENT_RESTRICT_RESPECT_V1: parent=%s sub=%s explicit restrictions kept (sandbox=%s)" % (
                str(cur_sid)[:24], sub_sid, str(sandbox or "auto")[:16]))
        except Exception:
            pass
    if _eff_full:
        # SUBAGENT_SUPERADMIN_INHERIT_V1: inherit full access only when caller gave NO restrictions.
        _spec = None
        _sb = "none"
        _unk = []
        try:
            _grant_set(sub_sid, "superadmin", ttl=43200.0)
        except Exception:
            pass
        try:
            log("SUBAGENT_SUPERADMIN_INHERIT_V1: parent=%s sub=%s full tools, no restrictions" % (
                str(cur_sid)[:24], sub_sid))
        except Exception:
            pass
    # SUBAGENT_NESTED_SPEC_V1: pod-agent ogranicen roditeljem NE smije prosiriti toolset
    # (restricted/allowlist roditelja se preslikava na dijete; thread workeri dobiju _parent_spec).
    _pspec = _pspec0
    if not _eff_full and _from_sub and _spec is None:
        try:
            _known = set(_known_tool_names())
            _spec = ",".join(sorted(n for n in _known if _tool_canon(n) not in {_tool_canon(x) for x in _SUBAGENT_RESTRICTED_TOOLS}))
        except Exception:
            _spec = ",".join(x for x in ("read_file", "fs_read", "list_dir", "fs_list", "grep", "glob", "web_search", "fs_read_text") if _toolset_allowed(x))
    if _pspec not in (_MISSING, None) and not _eff_full:
        _ps_list = set(str(_pspec or "").split(",")) if str(_pspec or "") else set()
        if _spec is None:
            _spec = str(_pspec) if str(_pspec or "") else ""
        else:
            _ch_list = set(str(_spec or "").split(",")) if str(_spec or "") else set()
            _spec = ",".join(sorted(_ps_list & _ch_list))
    if _spec == "":
        return {"ok": False, "err": "SUBAGENT_TOOLS: no allowed tools after filtering.",
                "tools_deny": list(tools_deny or []), "sandbox": _sb}
    _prev_raw = getattr(_TOOLSPEC_TLS, "raw", _MISSING)
    if _spec is not None:
        _TOOLSPEC_TLS.raw = _spec
    # SUBAGENT_WORKTREE_V1: opciona git izolacija (glavni worktree se NE dira)
    _iso = str(isolation or "none").strip().lower()
    if _iso not in ("none", "worktree"):
        _iso = "none"
    _wt = None
    _wt_repo = None
    if _iso == "worktree":
        _wt, _wtinfo = _subagent_worktree_create(repo, h, owner=sub_sid)
        if not _wt:
            _wterr = _wtinfo
        else:
            _wterr = None
            _wt_repo = _wtinfo.get("repo")
        if _wterr:
            try:
                if _prev_raw is _MISSING:
                    try:
                        delattr(_TOOLSPEC_TLS, "raw")
                    except Exception:
                        pass
                else:
                    _TOOLSPEC_TLS.raw = _prev_raw
            except Exception:
                pass
            return _wterr
        _prev_wt = getattr(_WT_TLS, "dir", _MISSING)
        _WT_TLS.dir = _wt
        task_run = task + "\n\n[WORKTREE: %s - radi relativno u ovom folderu.]" % _wt
    else:
        _prev_wt = getattr(_WT_TLS, "dir", _MISSING)
        try:
            _pwb_root, _pwb_txt = _workdir_directive_root()
            if _pwb_root and os.path.isdir(_pwb_root):
                _WT_TLS.dir = _pwb_root
                task_run = task + "\n\n[RADNI DIREKTORIJ: %s - koristi apsolutne putanje unutar ovog direktorija.]" % _pwb_root
            else:
                task_run = task
        except Exception:
            task_run = task
    if _eff_full:
        task_run = task_run + ("\n\n[SUPERADMIN_FULL_ACCESS_V1: parent profile has full access: all tools "
                               "(fs_write/fs_edit/run/shell/ssh/subagent/sister/multimedia/window/HC); everything is allowed.]")
    _sub_role = str(agent or kind or "general")[:60]
    task_run = _subagent_build_prompt(_sub_role, task_run, _desc0)
    try:
        if isinstance(_at_def, dict) and str(_at_def.get("prompt") or "").strip():
            task_run = task_run + "\n\n[AGENT_PROFILE %s]\n%s" % (
                str(_at_def.get("type") or _sub_role)[:60], str(_at_def.get("prompt"))[:8000])
    except Exception:
        pass
    if _ext_sa and _PUBMEM is not None:
        try:
            _mp_sub = _PUBMEM.prompt_block(task, sid=cur_sid, project=(_cwd_effective() or os.getcwd()), max_items=3, max_chars=700)
            if _mp_sub:
                task_run = task_run + "\n\n" + _mp_sub
        except Exception:
            pass
    _sub_model_arg = model or ((_at_def or {}).get("model") if isinstance(_at_def, dict) else None) or None
    _sub_model = str(_sub_model_arg or _model_override_get() or _model_canonical() or "")[:120]
    _act_rec = {"sub_sid": sub_sid, "id": _bg_id or sub_sid, "bg_id": _bg_id,
                "parent_sid": cur_sid, "task": task[:300], "description": _desc0,
                "role": _sub_role, "status": "running", "ts": time.time(), "ok": None,
                "model": _sub_model, "sub": True, "full_access": bool(_eff_full),
                "agent_mode": (_at_prof.get("mode") if isinstance(_at_prof, dict) else None),
                "agent_permission": (_at_prof.get("permission") if isinstance(_at_prof, dict) else None),
                "temperature": (_at_prof.get("temperature") if isinstance(_at_prof, dict) else None)}
    _subagent_active_set(sub_sid, _act_rec)
    _subagent_link_bg(_bg_id, sub_sid, description=_desc0, status="running", model=_sub_model)
    # SUBAGENT_SESSION_V1: make the child a first-class session (tab, live snapshot, stream, tool trace)
    try:
        _ptok = str(_CUR_TOKEN_V.get() or "")
        if cur_sid and _ptok and _sess_owner_ok(cur_sid, _ptok) is True:
            _sess_owner_claim(sub_sid, _ptok)
    except Exception:
        pass
    try:
        _running_add(sub_sid)
        _live_begin(sub_sid, (_desc0 or task)[:400])
        if _sub_model:
            _live_track_model(sub_sid, _sub_model)
        _CHAT_HIST_CTX.set((sub_sid, task[:8000]))
        _hist_user_begin(sub_sid, task[:8000])
        try:  # BATCH 183: durable child session metadata (parent_sid survives reload)
            _sm = getattr(_h, "SESS_META", None)
            if isinstance(_sm, dict):
                _prev_m = dict(_sm.get(sub_sid) or {})
                _prev_m.update({"parent_sid": cur_sid, "role": _sub_role,
                                "description": _desc0, "model": _sub_model,
                                "agent_mode": (_at_prof.get("mode") if isinstance(_at_prof, dict) else None),
                                "created": time.time()})
                _sm[sub_sid] = _prev_m
                _sms = getattr(_h, "_sess_meta_save", None)
                if callable(_sms):
                    _sms()
        except Exception:
            pass
        try:  # BATCH 183: fresh cooperative cancel token for child loop
            from gama_core.agent.cancel_token import reset_sid as _ct_reset
            _ct_reset(sub_sid)
        except Exception:
            pass
        _sess_persist()
    except Exception:
        pass
    try:
        emit_event({"type": "subagent_start", "sid": cur_sid, "sub_sid": sub_sid,
                    "id": _bg_id or sub_sid, "role": _sub_role, "model": _sub_model,
                    "description": _desc0, "task": task[:200], "parent_sid": cur_sid})
    except Exception:
        pass
    _bu0 = _budget_state()
    _bp0 = getattr(_BUDGET_TLS, "precheck", _MISSING)
    try:
        _budget_begin()  # sub-agent has its own per-request budget
    except Exception:
        pass
    o_ctx = (_llm_ctx_get("request_id"), _llm_ctx_get("sid"), _llm_ctx_get("source"))
    with _USAGE_LOCK:
        u0 = dict(_USAGE)
    _llm_ctx_set(request_id=sub_rid, sid=sub_sid, source="subagent")
    _SUB_DEPTH.d = depth + 1
    try:
        _hk_emit("SubagentStart", {"sid": cur_sid, "sub_sid": sub_sid, "task": task[:500],
                                   "agent": str(agent or kind or "")[:80],
                                   "isolation": _iso, "model": str(model or "")[:80]})
    except Exception:
        pass
    t0 = time.time()
    _pp_tok_sub = None
    _PPsub = None
    try:
        import gama_permission_modes as _PMsub
        if cur_sid:
            _pm_child = _PMsub.current_mode(cur_sid)
            if isinstance(_at_prof, dict) and _at_prof.get("permission_mode"):
                _pm_child = _at_prof.get("permission_mode")
            _PMsub.set_mode(sub_sid, _pm_child)
        try:
            import gama_permission_profiles as _PPsub
            _child_prof_sub = _PMsub.child_profile_for_sid(cur_sid, kind="subagent")
            if isinstance(_child_prof_sub, dict):
                _pp_tok_sub = _PPsub.set_active_profile(_child_prof_sub)
        except Exception:
            _PPsub = None
    except Exception:
        _PMsub = None
    # BATCH 184: propagate agent frontmatter temperature into child LLM calls via contextvar
    _sub_temp_val = (_at_prof.get("temperature") if isinstance(_at_prof, dict) else None)
    try:
        import contextlib as _contextlib
        if _sub_temp_val is not None:
            from gama_core.agent.agent_profile import temperature_scope as _temperature_scope
            _temp_cm = _temperature_scope(_sub_temp_val)
            try:
                log("SUBAGENT_TEMPERATURE_V1: sub=%s temperature=%s" % (sub_sid, _sub_temp_val))
            except Exception:
                pass
        else:
            _temp_cm = _contextlib.nullcontext()
    except Exception:
        try:
            import contextlib as _contextlib
            _temp_cm = _contextlib.nullcontext()
        except Exception:
            _temp_cm = None
    try:
        _to_sub = float(_SUBAGENT_TIMEOUT)
        if _deadline_ts is not None:
            try:
                _to_sub = max(5.0, min(_to_sub, float(_deadline_ts) - time.time()))
            except Exception:
                pass
        if _temp_cm is not None:
            with _temp_cm:
                r = _run_agent_bounded(task_run, sid=sub_sid, max_steps=ms,
                                       model=(str(_sub_model_arg) if _sub_model_arg else None), timeout=_to_sub)
        else:
            r = _run_agent_bounded(task_run, sid=sub_sid, max_steps=ms,
                                   model=(str(_sub_model_arg) if _sub_model_arg else None), timeout=_to_sub)
    except Exception as e:
        r = {"ok": False, "say": "subagent error: %s" % str(e)[:160], "steps": 0}
    finally:
        try:
            _running_del(sub_sid)
            _live_end(sub_sid)
        except Exception:
            pass
        _SUB_DEPTH.d = depth
        _llm_ctx_set(request_id=o_ctx[0], sid=o_ctx[1], source=o_ctx[2])
        try:
            if _prev_wt is _MISSING:
                try:
                    delattr(_WT_TLS, "dir")
                except Exception:
                    pass
            else:
                _WT_TLS.dir = _prev_wt
        except Exception:
            pass
        try:
            _BUDGET_TLS.spent_usd, _BUDGET_TLS.tokens, _BUDGET_TLS.calls = _bu0
            if _bp0 is _MISSING:
                try:
                    delattr(_BUDGET_TLS, "precheck")
                except Exception:
                    pass
            else:
                _BUDGET_TLS.precheck = _bp0
        except Exception:
            pass
        try:
            if _prev_raw is _MISSING:
                try:
                    delattr(_TOOLSPEC_TLS, "raw")
                except Exception:
                    pass
            else:
                _TOOLSPEC_TLS.raw = _prev_raw
        except Exception:
            pass
        try:
            if _PMsub is not None:
                _PMsub.clear_mode(sub_sid)
        except Exception:
            pass
        try:
            from gama_core.agent.cancel_token import clear_sid as _ct_clear
            _ct_clear(sub_sid)
        except Exception:
            pass
        try:
            if _PPsub is not None and _pp_tok_sub is not None:
                _PPsub.reset_active_profile(_pp_tok_sub)
        except Exception:
            pass
    _bg_wait = {}
    try:
        _bg_to = None
        if _deadline_ts is not None:
            try:
                _bg_to = max(0.0, float(_deadline_ts) - time.time())
            except Exception:
                _bg_to = None
        _bg_wait = _subagent_wait_background(sub_sid, start_ts=t0, timeout_s=_bg_to)
    except Exception as _bwe:
        _bg_wait = {"waited_s": 0.0, "items": [], "pending": 0, "err": str(_bwe)[:120]}
    _cancelled_sub = False
    try:
        _cancelled_sub = bool(stop_requested(sub_sid) or _stop_flagged(sub_sid) or (
            isinstance(r, dict) and (r.get("stopped") or r.get("cancelled"))))
    except Exception:
        _cancelled_sub = False
    _subagent_active_update(sub_sid, status=("cancelled" if _cancelled_sub else "done"),
                            ok=(False if _cancelled_sub else bool((r or {}).get("ok"))),
                            cancelled=_cancelled_sub, ms=int((time.time() - t0) * 1000),
                            say=str((r or {}).get("say") or "")[:2000])
    if _bg_id:
        _subagent_link_bg(_bg_id, sub_sid, status=("cancelled" if _cancelled_sub else "running"),
                          ok=(False if _cancelled_sub else bool((r or {}).get("ok"))),
                          cancelled=_cancelled_sub)
    with _USAGE_LOCK:
        u1 = dict(_USAGE)
    usage = _req_usage(sub_rid)
    if (not usage.get("llm_calls") and isinstance(r, dict)
            and isinstance(r.get("usage"), dict) and r["usage"].get("llm_calls")):
        usage = dict(r["usage"])
        if r.get("worker"):
            try:
                with _USAGE_LOCK:
                    _USAGE["prompt"] = int(_USAGE.get("prompt") or 0) + int(usage.get("prompt_tokens") or 0)
                    _USAGE["completion"] = int(_USAGE.get("completion") or 0) + int(usage.get("completion_tokens") or 0)
                    _USAGE["cache_hit"] = int(_USAGE.get("cache_hit") or 0) + int(usage.get("cache_hit_tokens") or 0)
                    _USAGE["cost_usd"] = round(float(_USAGE.get("cost_usd") or 0.0) + float(usage.get("cost_usd") or 0.0), 8)
                    _USAGE["calls"] = int(_USAGE.get("calls") or 0) + int(usage.get("llm_calls") or 0)
            except Exception:
                pass
    if not usage.get("llm_calls"):
        usage = {
            "prompt_tokens": int((u1.get("prompt") or 0) - (u0.get("prompt") or 0)),
            "completion_tokens": int((u1.get("completion") or 0) - (u0.get("completion") or 0)),
            "cache_hit_tokens": int((u1.get("cache_hit") or 0) - (u0.get("cache_hit") or 0)),
            "cost_usd": round(float((u1.get("cost_usd") or 0.0) - (u0.get("cost_usd") or 0.0)), 8),
            "llm_calls": int((u1.get("calls") or 0) - (u0.get("calls") or 0)),
            "models": {},
        }
    try:
        _subagent_spend_add(usage)
    except Exception:
        pass
    try:
        with _REQ_USAGE_LOCK:
            _REQ_USAGE.pop(sub_rid, None)
            try:
                _REQ_USAGE_ORDER.remove(sub_rid)
            except Exception:
                pass
    except Exception:
        pass
    _wres = {}
    if _wt:
        try:
            _sub_ok_for_wt = bool((r or {}).get("ok") is True and not (r or {}).get("err")
                                  and not _cancelled_sub and not (r or {}).get("stopped"))
            _wres = _subagent_worktree_finish(
                str(_wt_repo), _wt,
                auto_merge=bool(auto_merge and _sub_ok_for_wt),
                keep=bool(keep or not _sub_ok_for_wt),
                owner=sub_sid)
            if not _sub_ok_for_wt and not _wres.get("err"):
                _wres["err"] = "worktree kept (subagent not ok/cancelled)"
        except Exception as _we:
            _wres = {"ok": False, "err": "worktree finish: %s" % str(_we)[:200], "worktree": _wt}
    say = str((r or {}).get("say") or "").strip()
    summary = say[:4000] if say else "(bez sazetka)"
    try:
        _bg_items = _bg_wait.get("items") or []
        if _bg_items:
            _bl = []
            for _it in _bg_items[:10]:
                if _it.get("kind") == "process":
                    _bl.append("- process %s: %s%s" % (
                        _it.get("pid"), _it.get("status"),
                        (" rc=%s" % _it.get("rc")) if _it.get("rc") is not None else ""))
                elif _it.get("kind") == "subagent":
                    _bl.append("- subagent %s: %s ok=%s" % (
                        _it.get("id"), _it.get("status"), str(_it.get("ok")).lower()))
                elif _it.get("kind") == "chat":
                    _bl.append("- job %s: %s" % (_it.get("id"), _it.get("status")))
            if _bl:
                summary = (summary + "\n\n[Background jobs finished before report]\n" + "\n".join(_bl))[:6000]
    except Exception:
        pass
    try:
        if _eff_full:
            _grant_set(sub_sid, "none")
    except Exception:
        pass
    _res = {"ok": bool((r or {}).get("ok") is True and not (r or {}).get("err")), "summary": summary, "say": summary,
            "parent_sid": cur_sid,
            "status": ("cancelled" if _cancelled_sub else ("done" if (r or {}).get("ok") is True and not (r or {}).get("err") else "failed")),
            "steps": int((r or {}).get("steps") or 0), "engine": (r or {}).get("engine") or "",
            "sub_sid": sub_sid, "kind": str(kind or ""), "agent": str(agent or ""),
            "model": str(model or ""), "usage": usage,
            "agent_mode": (_at_prof.get("mode") if isinstance(_at_prof, dict) else None),
            "agent_permission": (_at_prof.get("permission") if isinstance(_at_prof, dict) else None),
            "temperature": (_at_prof.get("temperature") if isinstance(_at_prof, dict) else None),
            "sandbox": _sb, "tools_restricted": bool(_spec is not None), "full_access": bool(_eff_full),
            "tools_allow_n": (len(_spec.split(",")) if _spec else 0),
            "tools_deny": sorted(_tool_canon(x) for x in (tools_deny or []) if str(x).strip())
            if isinstance(tools_deny, (list, tuple)) else [],
            "ms": int((time.time() - t0) * 1000), "isolated": True, "isolation": _iso,
            "description": _desc0, "cancelled": bool(_cancelled_sub),
            "background": _bg_wait.get("items") or [],
            "background_wait_s": _bg_wait.get("waited_s", 0),
            "background_pending": _bg_wait.get("pending", 0),
            "budget_status": _budget_status(sub_sid)}
    if isinstance(r, dict) and r.get("worker"):
        _res["worker"] = True
        if r.get("worker_pid") is not None:
            _res["worker_pid"] = r.get("worker_pid")
        if r.get("killed_pgid") is not None:
            _res["killed_pgid"] = r.get("killed_pgid")
        if r.get("kill_signals"):
            _res["kill_signals"] = list(r.get("kill_signals") or [])
    if _ext_sa and _PUBMEM is not None:
        try:
            _learns = _PUBMEM.extract_learnings(summary)
            _res["learnings"] = _learns[:5]
            _res["learnings_saved"] = _PUBMEM.ingest_learnings(summary, sid=cur_sid, source="subagent")
        except Exception:
            _res["learnings"] = []
    if _wt:
        _res.update({"worktree": _wt, "diff": _wres.get("diff") or "", "patch": _wres.get("patch") or "",
                     "diff_stat": _wres.get("diff_stat") or "", "patch_bytes": _wres.get("patch_bytes") or 0,
                     "changed": bool(_wres.get("changed")), "merged": bool(_wres.get("merged")),
                     "merge_conflict": bool(_wres.get("merge_conflict")),
                     "cleaned": bool(_wres.get("cleaned")), "kept": bool(_wres.get("kept")),
                     "test": _wres.get("test"), "merge": _wres.get("merge"),
                     "worktree_repo": _wres.get("repo"), "worktree_branch": _wres.get("branch"),
                     "worktree_owner": _wres.get("owner"), "worktree_commit": _wres.get("commit"),
                     "branch_deleted": bool(_wres.get("branch_deleted")),
                     "worktree_auth": _wres.get("auth")})
        if _wres.get("err"):
            _res["worktree_err"] = _wres.get("err")
    try:
        _hk_emit("SubagentStop", {"sid": cur_sid, "sub_sid": sub_sid, "ok": bool(_res.get("ok")),
                                  "steps": int(_res.get("steps") or 0), "ms": int(_res.get("ms") or 0),
                                  "task": task[:500], "agent": str(agent or kind or "")[:80],
                                  "isolation": _iso})
    except Exception:
        pass
    try:  # SUBAGENT_HIST_PERSIST_V1: finished metadata survives reload/restart
        _st_ev = str(_res.get("status") or ("done" if _res.get("ok") else "failed"))
        _subagent_hist_add({"sub_sid": sub_sid, "id": _bg_id or sub_sid, "bg_id": _bg_id,
                            "parent_sid": cur_sid, "role": _sub_role, "model": _sub_model,
                            "description": _desc0, "task": task[:300],
                            "agent_mode": _res.get("agent_mode"),
                            "agent_permission": _res.get("agent_permission"),
                            "temperature": _res.get("temperature"),
                            "status": _st_ev, "ok": bool(_res.get("ok")),
                            "say": str(_res.get("say") or "")[:4000],
                            "summary": str(_res.get("summary") or "")[:4000],
                            "steps": int(_res.get("steps") or 0),
                            "ms": int(_res.get("ms") or 0), "ts": time.time()})
    except Exception:
        pass
    try:  # SUBAGENT_DONE_EVENT_V1: UI cards/tabs must get terminal status (sync + child stream)
        _st_ev = str(_res.get("status") or ("done" if _res.get("ok") else "failed"))
        if not _bg_id:
            emit_event({"type": "subagent_done", "sid": cur_sid, "parent_sid": cur_sid,
                        "sub_sid": sub_sid, "id": _bg_id or sub_sid,
                        "ok": bool(_res.get("ok")), "status": _st_ev,
                        "say": str(_res.get("say") or "")[:500], "summary": str(_res.get("summary") or "")[:500],
                        "steps": int(_res.get("steps") or 0), "ms": int(_res.get("ms") or 0),
                        "role": _sub_role, "model": _sub_model, "description": _desc0})
        emit_event({"type": "subagent_child_done", "sid": sub_sid, "sub_sid": sub_sid,
                    "parent_sid": cur_sid, "ok": bool(_res.get("ok")), "status": _st_ev,
                    "say": str(_res.get("say") or "")[:500], "steps": int(_res.get("steps") or 0)})
        _subagent_active_update(sub_sid, status=_st_ev, ok=bool(_res.get("ok")),
                                say=str(_res.get("say") or "")[:2000])
    except Exception:
        pass
    return _res


