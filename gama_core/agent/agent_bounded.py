"""Extracted from gama_harness (gama_agent_bounded); live harness context resolved at call time."""


def run_agent_bounded_inner(harness, text, sid, max_steps, model, timeout=None):
    """DUP_DEF_FIX (2026-12-04): this function used to be `_run_agent_bounded`, but a SECOND
    definition below (semaphore version) overrode it; so AgentStop/ClaimVerify NEVER ran
    (proof: harness.log 0x GATE_PROBE). Now this is the INNER one that the outer version calls."""
    h = harness
    _ACTIVE_SUBS = h._ACTIVE_SUBS
    _ACTIVE_SUBS_LOCK = h._ACTIVE_SUBS_LOCK
    _AGENT_PROGRESS = h._AGENT_PROGRESS
    _BUDGET_TLS = h._BUDGET_TLS
    _CHAT_HIST_CTX = h._CHAT_HIST_CTX
    _CUR_SID_V = h._CUR_SID_V
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _CUR_USER = h._CUR_USER
    _CUR_USER_V = h._CUR_USER_V
    _EVID_TLS = h._EVID_TLS
    _HARBOR_BRIDGE_MODE_V = h._HARBOR_BRIDGE_MODE_V
    _PLAN_MODE_V = h._PLAN_MODE_V
    _SUB_DEPTH = h._SUB_DEPTH
    _TL_FAST = h._TL_FAST
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _TOOL_MODE_V = h._TOOL_MODE_V
    _TURN_GEN_V = h._TURN_GEN_V
    _WT_TLS = h._WT_TLS
    _agent_stop_check = h._agent_stop_check
    _budget_override = h._budget_override
    _clear_cur_sid = h._clear_cur_sid
    _ct_req_get = h._ct_req_get
    _ct_req_set = h._ct_req_set
    _cwd_effective = h._cwd_effective
    _deadline_clear = h._deadline_clear
    _deadline_mark = h._deadline_mark
    _emit_stop_event = h._emit_stop_event
    _evidence_verify = h._evidence_verify
    _harbor_bridge_active = h._harbor_bridge_active
    _hist_on_stop = h._hist_on_stop
    _llm_ctx_get = h._llm_ctx_get
    _llm_ctx_set = h._llm_ctx_set
    _merge_evidence = h._merge_evidence
    _mm_images_get = h._mm_images_get
    _mm_images_set = h._mm_images_set
    _model_fallback_clear = h._model_fallback_clear
    _model_fallback_state = h._model_fallback_state
    _model_override_clear = h._model_override_clear
    _model_override_get = h._model_override_get
    _model_override_set = h._model_override_set
    _no_limit = h._no_limit
    _plan_mode_set = h._plan_mode_set
    _product_desktop = h._product_desktop
    _profile = h._profile
    _repo_from_text = h._repo_from_text
    _req_model_set = h._req_model_set
    _run_agent_capped = h._run_agent_capped
    _say_align_ok = h._say_align_ok
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    _stash_restore_all = h._stash_restore_all
    _stop_flag_set = h._stop_flag_set
    _stop_flagged = h._stop_flagged
    _superadmin = h._superadmin
    _turn_gen_new = h._turn_gen_new
    _work_keep_restore = h._work_keep_restore
    log = h.log
    os = h.os
    run_agent = h.run_agent
    time = h.time
    if timeout is None:
        timeout = int(os.environ.get("GAMA_CHAT_TIMEOUT", "3600"))
    _t_start = time.time()
    _deadline_clear(sid)
    import threading as _th
    _bo = {}
    _prof0 = _profile()  # GAMA_PROFILE_V1: thread-local se ne nasljedjuje -> prenesi profil u worker
    _ts0 = getattr(_TOOLSPEC_TLS, "raw", None)  # TOOLSET_V1: prenesi allowlist u worker thread
    try:
        _wt0 = getattr(_WT_TLS, "dir", None)
    except Exception:
        _wt0 = None
    try:  # SUBAGENT_DEPTH_THREAD_V1 (audit): thread-local depth se ne nasljedjuje -> prenesi ga
        _subd0 = int(getattr(_SUB_DEPTH, "d", 0) or 0)
    except Exception:
        _subd0 = 0
    _tl_fast0 = getattr(_TL_FAST, "off", None)  # CORE_CORRECTNESS_V5: nofast=true must also apply in the worker
    _pm0 = str(_PLAN_MODE_V.get() or "")  # PLAN_MODE_V1: prenesi mod u worker thread (contextvar)
    _ctr0 = _ct_req_get()  # CHANGES_V1/REWIND_V1: prenesi per-turn checkpoint id u worker thread
    _bmax = (getattr(_BUDGET_TLS, "max_usd", None),
             getattr(_BUDGET_TLS, "max_tokens", None))  # BUDGET_CAP_V1: thread-local se ne nasljedjuje
    _mdl0 = _model_override_get()  # MODEL_OVERRIDE_V1: prenesi model u worker thread
    _tok0 = str(_CUR_TOKEN_V.get() or "")  # TOKEN_THREAD_V1: admin/owner token u worker thread
    try:
        _tm0 = _TOOL_MODE_V.get()  # TOOL_MODE_V1: per-request tool mode u worker thread
    except Exception:
        _tm0 = None
    _ctx0 = (_llm_ctx_get("request_id"), _llm_ctx_get("sid"), _llm_ctx_get("source"))  # USAGE_PER_CALL_V1
    try:
        import gama_permission_profiles as _PPw0
        _pp_w0 = _PPw0.get_active_profile()
    except Exception:
        _PPw0 = None
        _pp_w0 = None
    try:
        _chat_hist0 = _CHAT_HIST_CTX.get()
    except Exception:
        _chat_hist0 = None
    try:
        _mm_items0 = _mm_images_get()  # MULTIMODAL_INLINE_V1: thread-local images -> worker thread
    except Exception:
        _mm_items0 = []
    def _w():
        try:  # SID_IN_WORKER_V1: contextvar se NE nasljedjuje u thread -> vezi sid odmah
            try:
                if _tgen is not None:
                    _TURN_GEN_V.set(_tgen)
            except Exception:
                pass
            if sid:
                _set_cur_sid(sid)
            _CUR_SID_V.set(str(sid or ""))
            _HARBOR_BRIDGE_MODE_V.set(bool(_harbor_bridge_active(sid)))
            _CUR_USER_V.set(str(text or ""))
            _CUR_USER[0] = str(text or "")
            try:
                if _chat_hist0:
                    _CHAT_HIST_CTX.set(_chat_hist0)
            except Exception:
                pass
            try:
                if _mm_items0:
                    _mm_images_set(_mm_items0)
            except Exception:
                pass
            _CUR_TOKEN_V.set(_tok0)
            try:
                if _tm0:
                    _TOOL_MODE_V.set(_tm0)
            except Exception:
                pass
        except Exception:
            pass
        try:
            _llm_ctx_set(_ctx0[0], _ctx0[1] or (sid or ""), _ctx0[2])  # USAGE_PER_CALL_V1
        except Exception:
            pass
        try:
            _set_profile(_prof0)
        except Exception:
            pass
        try:
            if _PPw0 is not None and isinstance(_pp_w0, dict):
                _PPw0.set_active_profile(_pp_w0)
        except Exception:
            pass
        try:
            _TOOLSPEC_TLS.raw = _ts0
        except Exception:
            pass
        try:
            if _wt0 and os.path.isdir(str(_wt0)):
                _WT_TLS.dir = str(_wt0)
        except Exception:
            pass
        try:  # SUBAGENT_DEPTH_THREAD_V1: subagent worker sees depth (recursion blocked)
            _SUB_DEPTH.d = _subd0
        except Exception:
            pass
        try:
            _TL_FAST.off = _tl_fast0
        except Exception:
            pass
        try:
            _plan_mode_set(_pm0)
        except Exception:
            pass
        try:
            _ct_req_set(_ctr0)  # REWIND_V1: svi changeovi u ovom zahtjevu nose isti request_id
        except Exception:
            pass
        try:
            _set_cur_sid(sid)  # STR01_WORKER_SID_V1: sid i u agent threadu (thread-local se ne nasljedjuje)
        except Exception:
            pass
        try:
            _req_model_set(_mdl0)  # REQ_MODEL_STICKY_V1
        except Exception:
            pass
        try:
            _model_override_set(_mdl0)  # MODEL_OVERRIDE_V1
        except Exception:
            pass
        try:
            _budget_override(_bmax[0], _bmax[1])  # BUDGET_CAP_V1: prenesi per-request limit u worker
        except Exception:
            pass
        try:
            _bo["r"] = run_agent(text, sid=sid, max_steps=max_steps, model=model)
            try:  # MODEL_FALLBACK_V1: prenesi fallback info iz worker contextvar-a u odgovor
                _fbs = _model_fallback_state()
                if isinstance(_bo.get("r"), dict) and _fbs and _fbs.get("from"):
                    _bo["r"].setdefault("fallback_from", _fbs.get("from"))
                    _bo["r"].setdefault("model", _fbs.get("to"))
            except Exception:
                pass
            try:
                if isinstance(_bo.get("r"), dict):
                    _bo["r"]["evidence_sources"] = _merge_evidence(
                        list(getattr(_EVID_TLS, "src", []) or []),
                        list(_bo["r"].get("evidence_sources") or []))
            except Exception:
                pass
        except Exception as _e:
            try:
                import traceback as _tb2
                log("AGENT_WORKER_ERR: %s | %s" % (str(_e)[:140], _tb2.format_exc().replace("\n", " | ")[:1200]), "error")
            except Exception:
                pass
            _bo["r"] = {"ok": False, "say": "Error: %s" % str(_e)[:140], "steps": 0}
        finally:
            try:
                _clear_cur_sid()
            except Exception:
                pass
            try:
                _model_fallback_clear()  # MODEL_FALLBACK_V1
            except Exception:
                pass
            try:
                _model_override_clear()  # MODEL_OVERRIDE_V1
            except Exception:
                pass
            try:
                _done_ev.set()
            except Exception:
                pass
    _tgen = None
    try:
        _tgen = _turn_gen_new(sid)
    except Exception:
        pass
    _done_ev = _th.Event()
    try:  # BATCH 184: keep contextvars (e.g. agent temperature) in worker thread
        import contextvars as _cvb
        _wctx = _cvb.copy_context()
        _t = _th.Thread(target=_wctx.run, args=(_w,), daemon=True)
    except Exception:
        _t = _th.Thread(target=_w, daemon=True)
    _t.start()
    _stop_deadline = time.time() + float(timeout)
    while (not _done_ev.is_set()) and time.time() < _stop_deadline:
        if _stop_flagged(sid):  # CRITICAL_STOP_FAST_V1: /stop -> fast return without waiting for agent
            try:
                _deadline_mark(sid)
            except Exception:
                pass
            _emit_stop_event(sid)
            _hist_on_stop(sid, text, "Zaustavljeno.")
            return {"ok": False, "stopped": True, "say": "Zaustavljeno.", "steps": 0,
                    "engine": "stopped", "trajectory": []}
        _done_ev.wait(0.05)
    if _done_ev.is_set():
        try:
            _t.join(0.05)
        except Exception:
            pass
    if (not _done_ev.is_set()) and (not _t.is_alive()):
        _done_ev.set()
    if _t.is_alive():
        # CORE_CORRECTNESS_V5: deterministic deadline. Mark the sid so the worker
        # stops at the next safe step, and return an explicit timeout status.
        # This is NEVER a success and never a silent late-write pass.
        try:
            _deadline_mark(sid)
            _stop_flag_set(sid)
            with _ACTIVE_SUBS_LOCK:
                _kids_t = [str(v.get("sub_sid") or "") for v in _ACTIVE_SUBS.values()
                           if str(v.get("status") or "") == "running" and str(v.get("parent_sid") or "") == str(sid or "")]
            for _kt in _kids_t:
                if _kt:
                    try:
                        _stop_flag_set(_kt); _deadline_mark(_kt)
                    except Exception:
                        pass
        except Exception:
            pass
        _elapsed_ms = int((time.time() - _t_start) * 1000)
        _tout = {"ok": False,
                 "say": "Deadline exceeded (>%ds): response was not confirmed."
                        "Izvršenje se zaustavlja na sljedećoj sigurnoj točki; ovo nije uspjeh." % timeout,
                 "steps": 0, "engine": "timeout", "timeout": True,
                 "status": "harness_timeout", "deadline_s": int(timeout),
                 "cap_bound": True, "agent_ms": _elapsed_ms,
                 "reason": "envelope_timeout"}
        try:  # PARTIAL_META_V1: outer timeout cuva stvarni napredak (steps/tool_calls/jobs)
            import gama_partial_meta as _GPM
            _prg = _AGENT_PROGRESS.get(str(sid or ""))
            if isinstance(_prg, dict):  # REVIEW_FIX: ne citaj progress starijeg zahtjeva za isti sid
                try:
                    _pst = float(_prg.get("started_ts") or 0)
                    if _pst > 0 and _pst < _t_start - 0.5:
                        _prg = None
                except Exception:
                    pass
            _pm = _GPM.build_partial_meta(_prg, timeout_s=int(timeout), elapsed_ms=_elapsed_ms)
            _tout["partial"] = True
            _tout["steps"] = int(_pm.get("steps") or 0)
            _tout["tool_calls"] = int(_pm.get("tool_calls") or 0)
            _tout["phase"] = _pm.get("phase")
            _tout["last_tool"] = _pm.get("last_tool")
            _tout["jobs"] = _pm.get("jobs") or []
            _tout["trajectory_tail"] = _pm.get("trajectory_tail") or []
            _tout["partial_meta"] = _pm
            _psum = _GPM.format_partial_summary(_pm)
            if _psum:
                _tout["say"] = _tout["say"] + " " + _psum
            if _pm.get("last_content"):
                _tout["last_answer"] = _pm.get("last_content")
        except Exception:
            pass
        return _tout
    _final = _bo.get("r") or {"ok": False, "say": "No response.", "steps": 0}
    try:  # STASH_GUARD_V1: agent may have left work in git stash (sympy-13043)
        _sr = _stash_restore_all()
        if _sr and isinstance(_final, dict):
            _final["stash_restored"] = len(_sr)
    except Exception:
        pass
    try:
        _kr = _work_keep_restore(sid, _repo_from_text(str(text or "")) or _cwd_effective())
        if _kr and isinstance(_final, dict):
            _final["work_kept"] = _kr
    except Exception:
        pass
    try:
        if (isinstance(_final, dict) and not _final.get("stopped") and not _final.get("timeout")
                and not _final.get("_stop_retried") and not _product_desktop()):
            _why = _agent_stop_check(_final, text, sid)
            if _why:
                _left = max(30.0, (_stop_deadline - time.time()))
                if _left > 30:
                    # AGENT_STOP_CONTEXT_V1 (2026-12-15, live audit): continuation was losing the original
                    _ro_cont = False
                    try:
                        import gama_turnplan as _TPac
                        _plin = _TPac.classify(str(text or ""), sid=str(sid or ""))
                        _ro_cont = (not _plin.get("allow_write")) and not (_superadmin(sid) or _no_limit()) and str(_plin.get("kind") or "") in (
                            "question", "compare", "research", "code_read")
                    except Exception:
                        _ro_cont = False
                    _cont_prompt = ("NASTAVAK (AgentStop hook): nije gotovo. " + _why +
                                    "\nORIGINALNI ZAHTJEV KORISNIKA (ne mijenjaj ga): " + str(text or "")[:1600])
                    if _ro_cont:
                        _cont_prompt += ("\nOvo je READ-ONLY zadatak: NE mijenjaj fajlove i ne trazi test; "
                                         "procitaj/provjeri postojeci sadrzaj (fs_read/shell) i odgovori tacno na originalni zahtjev.")
                    else:
                        _cont_prompt += ("\nUradi STVARNU izmjenu i pokrij je testom; ne tvrdi da je gotovo bez zelenog testa.")
                    _o7 = _run_agent_capped(
                        _cont_prompt,
                        sid=sid, max_steps=10, timeout=min(_left - 5, float(os.environ.get("GAMA_AGENT_STOP_S", "180") or 180)),
                        label="agent_stop")
                    if isinstance(_o7, dict):
                        _o7["_stop_retried"] = True
                        _o7["agent_stop_reason"] = _why[:400]
                        _o7["trajectory"] = list(_final.get("trajectory") or []) + list(_o7.get("trajectory") or [])
                        try:
                            _evm = _evidence_verify(text, _o7["trajectory"])
                            if _evm.get("verified") and not _o7.get("ok"):
                                _o7["ok"] = True
                                _o7["verified"] = True
                                _o7["evidence_note"] = str(_evm.get("note") or "")
                                _o7["say"] = ("**Gotovo — provjereno u nastavku (%s).**\n\n%s"
                                              % (str(_evm.get("note") or "test poslije izmjene"),
                                                 str(_say_align_ok(str(_o7.get("say") or ""), False))))[:6000]
                                log("AGENT_STOP_EVIDENCE_V1: ok iz spojene trajektorije (%s)" % (
                                    str(_evm.get("note"))[:80]))
                        except Exception as _evme:
                            log("AGENT_STOP_EVIDENCE_V1 skip: %s" % str(_evme)[:90])
                        _final = _o7
    except Exception as _ase:
        log("AGENT_STOP_LOOP_V1 skip: %s" % str(_ase)[:100])
    return _final


