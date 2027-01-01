"""Extracted from gama_harness (gama_exec_tool_timed); live harness context resolved at call time."""


def exec_tool_timed(harness, name, args, tmo):
    """TOOL_TIMEOUT_V1: every tool has an upper bound (prevents media/motor from hanging 220s)."""
    h = harness
    _AGENT_TOOL_CTX = h._AGENT_TOOL_CTX
    _ALIAS_TOOLS = h._ALIAS_TOOLS
    _CUR_SID_V = h._CUR_SID_V
    _EXEC_CACHE_LOCK = h._EXEC_CACHE_LOCK
    _HOOKS_STATS = h._HOOKS_STATS
    _LOOP_GUARD = h._LOOP_GUARD
    _MUTATING = h._MUTATING
    _MUTATING_SHELL = h._MUTATING_SHELL
    _REP_G = h._REP_G
    _TIMEOUT_CLEANED = h._TIMEOUT_CLEANED
    _TIMEOUT_CLEANED_LOCK = h._TIMEOUT_CLEANED_LOCK
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _TOOL_CACHE = h._TOOL_CACHE
    _TOOL_CALL_ID_V = h._TOOL_CALL_ID_V
    _TOOL_DEADLINE_V = h._TOOL_DEADLINE_V
    _TOOL_SLOW_S = h._TOOL_SLOW_S
    _TOOL_TTL = h._TOOL_TTL
    _deadline_hit = h._deadline_hit
    _freeze_blocked = h._freeze_blocked
    _hook_stop_get = h._hook_stop_get
    _kill_active_pgids = h._kill_active_pgids
    _profile = h._profile
    _re = h._re
    _read_tests_preflight = h._read_tests_preflight
    _run_hooks = h._run_hooks
    _set_profile = h._set_profile
    _stop_flagged = h._stop_flagged
    _tool_cache_key = h._tool_cache_key
    _tool_canon = h._tool_canon
    _tool_lat_add = h._tool_lat_add
    _ui_tool_result = h._ui_tool_result
    _workdir_boundary_block = h._workdir_boundary_block
    exec_tool = h.exec_tool
    json = h.json
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    time = h.time
    if str(name) in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch"):
        _fz_p = ""
        if str(name) == "multi_file_edit":
            _fz_e = (args or {}).get("edits") or []
            if _fz_e and isinstance(_fz_e[0], dict):
                _fz_p = str(_fz_e[0].get("path") or "")
        else:
            _fz_p = str((args or {}).get("path") or (args or {}).get("file") or "")
        _fz = _freeze_blocked(_CUR_SID_V.get() or "", _fz_p, args)
        if _fz is not None:
            try:
                log("FREEZE_V1: blokiran %s za %s" % (name, os.path.basename(_fz_p)))
            except Exception:
                pass
            return _fz
    _rt_gate = _read_tests_preflight(name, args)
    if _rt_gate is not None:
        try:
            log("READ_TESTS_GATE_V1: blokiran %s za %s" % (name, str((args or {}).get("path"))[-40:]))
        except Exception:
            pass
        return _rt_gate
    # LOOP_GUARD_V1 (2026-12-04, Pydantic spec + Gemini/OpenHands/Roo/goose): tri odvojena signala
    try:
        if str(os.environ.get("GAMA_LOOP_GUARD", "1")).strip().lower() not in ("0", "false", "off", "no"):
            _sid_lg = str(_CUR_SID_V.get() or "default")
            _lg_st = _LOOP_GUARD.get(_sid_lg)
            if _lg_st is None:
                _lg_st = {"canon": {}, "last_sig": "", "same_sig": 0, "write_sig": "", "write_same": 0}
                _LOOP_GUARD[_sid_lg] = _lg_st
                if len(_LOOP_GUARD) > 200:
                    _LOOP_GUARD.pop(next(iter(_LOOP_GUARD)), None)
            import hashlib as _hl
            _canon = str(name) + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)[:400]
            _ch = _hl.sha256(_canon.encode("utf-8", "replace")).hexdigest()[:16]
            _cnt2 = int(_lg_st["canon"].get(_ch, 0)) + 1
            _lg_st["canon"][_ch] = _cnt2
            if _cnt2 in (8, 16):
                log("LOOP_GUARD_V1: canonical %s ponovljen %dx (sid=%s)" % (str(name)[:24], _cnt2, _sid_lg[:20]))
                if _cnt2 >= 16:
                    return {"ok": False, "gate": "loop_guard",
                            "err": "LOOP_GUARD_V1: same (tool,args) %dx in this task. This is not making progress."
                                   "Promijeni PRISTUP: procitaj drugi fajl, drugi simbol, ili reci tacno gdje si blokiran." % _cnt2}
    except Exception:
        pass
    try:
        _al_early = _ALIAS_TOOLS.get(str(name))
        if _al_early and _al_early != name:
            name = _al_early
        _ttl_early = _TOOL_TTL.get(str(name))
        _ck_early = _tool_cache_key(name, args) if _ttl_early else None
        if _ck_early:
            with _EXEC_CACHE_LOCK:
                _hit_early = _TOOL_CACHE.get(_ck_early)
            if _hit_early and (time.time() - _hit_early[0]) < _ttl_early:
                _r_early = dict(_hit_early[1]); _r_early["cached"] = True
                return _r_early
    except Exception:
        pass
    try:
        _rk = "rep:" + str(_CUR_SID_V.get() or "default") + "|" + str(name) + "|" + json.dumps(args, ensure_ascii=False, sort_keys=True)[:220]
        _now = time.time()
        with _EXEC_CACHE_LOCK:
            _st = _REP_G.get(_rk) or (0, 0)
            _cnt = (_st[1] + 1) if (_now - _st[0]) < 60 else 1
            _rep_n = int(os.environ.get("GAMA_REPEAT_GUARD_N", "8") or 8)
            _poll_tool = str(name) in ("process", "subagent_status", "subagent_cancel", "job", "job_get", "todo_write", "agent_types", "list_tools", "help")
            if _cnt > _rep_n and not _poll_tool:
                _is_test_cmd = bool(_re.search(r"(pytest|unittest|go test|npm test|cargo test)",
                                               json.dumps(args, ensure_ascii=False)))
                if _is_test_cmd:
                    return {"ok": False, "out": "", "rerun": True, "no_evidence": True,
                            "err": "REPEAT_GUARD_V1: the same test has already been run %dx; I do not count empty output as a passing test. Make a CODE CHANGE, then test again." % _cnt}
                return {"ok": False, "err": "REPEAT_GUARD_V1: same call repeated %dx. DO NOT repeat the same tool/args. Change the approach (different tool, path or arguments); if nothing works, tell the user exactly what is blocked without new identical calls." % _cnt}
            _REP_G.clear() if len(_REP_G) > 5000 else None; _REP_G[_rk] = (_now, _cnt)
    except Exception:
        pass
    try:
        _al = _ALIAS_TOOLS.get(str(name))
        if _al and _al != name:
            log("ALIAS_TOOLS_V1: %s -> %s" % (name, _al))
            name = _al
    except Exception:
        pass
    _wbd = _workdir_boundary_block(name, args)
    if _wbd is not None:
        return _wbd
    _prof_t = None
    try:
        _prof_t = _profile()  # PROFILE_THREAD_V1: threading.local se ne nasljedjuje u tool thread
    except Exception:
        pass
    _ttl = _TOOL_TTL.get(str(name))
    _ck = _tool_cache_key(name, args) if _ttl else None
    if _ck:
        with _EXEC_CACHE_LOCK:
            _hit = _TOOL_CACHE.get(_ck)
        if _hit and (time.time() - _hit[0]) < _ttl:
            _r = dict(_hit[1]); _r["cached"] = True
            return _r
    try:
        import concurrent.futures as _cfx
        import uuid as _uuid_t
        _ex = _cfx.ThreadPoolExecutor(max_workers=1)
        _call_id_t = _uuid_t.uuid4().hex
        _dl_tool = time.monotonic() + max(0.05, float(tmo))
        try:
            _raw_tool = getattr(_TOOLSPEC_TLS, "raw", None)  # TOOLSET_THREAD_LOCAL_V1
        except Exception:
            _raw_tool = None
        def _run_tool():
            try:
                _set_profile(_prof_t)
            except Exception:
                pass
            try:
                if _raw_tool is not None:
                    _TOOLSPEC_TLS.raw = _raw_tool
            except Exception:
                pass
            return exec_tool(name, args)
        def _run_tool2():
            try:
                _AGENT_TOOL_CTX.set(True)
                _TOOL_DEADLINE_V.set(_dl_tool)
                _TOOL_CALL_ID_V.set(_call_id_t)
                _set_profile(_prof_t)
                if _raw_tool is not None:
                    _TOOLSPEC_TLS.raw = _raw_tool
            except Exception:
                pass
            return exec_tool(name, args)
        try:
            import contextvars as _cv2
            _atk = _AGENT_TOOL_CTX.set(True)
            _dtk = _TOOL_DEADLINE_V.set(_dl_tool)
            _ctk = _TOOL_CALL_ID_V.set(_call_id_t)
            try:
                _ctx2 = _cv2.copy_context()   # CTX_PROPAGATE_V1: ContextVar (sid/user) must reach the tool thread
            finally:
                _AGENT_TOOL_CTX.reset(_atk)
                _TOOL_DEADLINE_V.reset(_dtk)
                _TOOL_CALL_ID_V.reset(_ctk)
            _fu = _ex.submit(_ctx2.run, _run_tool)
        except Exception:
            _fu = _ex.submit(_run_tool2)
        _ts = time.time()
        _dl_wait = _ts + max(0.05, float(tmo))
        _stopped = False
        _timed_out = False
        _r = None
        try:
            while True:
                _rem_w = _dl_wait - time.time()
                if _rem_w <= 0:
                    _timed_out = True
                    break
                try:
                    _r = _fu.result(timeout=min(0.2, _rem_w))
                    break
                except _cfx.TimeoutError:
                    try:
                        _sid_w = str(_CUR_SID_V.get() or "")
                        if (_sid_w and (stop_requested(_sid_w) or _stop_flagged(_sid_w)
                                        or _hook_stop_get(_sid_w) or _deadline_hit(_sid_w))):
                            _stopped = True
                            break
                    except Exception:
                        pass
                    continue
            if _timed_out or _stopped:
                raise _cfx.TimeoutError()
            _ex.shutdown(wait=False)
            _dt_t = time.time() - _ts
            try:
                # `fs_edit ok=False` was undiagnosed. Now: first 100 chars of the error.
                _err_t = ""
                if isinstance(_r, dict) and not _r.get("ok"):
                    _err_t = str(_r.get("err") or _r.get("error") or _r.get("reason") or _r.get("gate") or "")[:100]
                log("TOOL_EXEC_V1 %s %.2fs ok=%s%s" % (
                    name, _dt_t, (_r or {}).get("ok") if isinstance(_r, dict) else "?",
                    (" err=" + _err_t) if _err_t else ""))
            except Exception:
                pass
            try:
                if isinstance(_r, dict) and not _r.get("ok", True):
                    _er = str(_r.get("err") or _r.get("error") or _r.get("reason") or _r.get("gate") or "")[:170]
                    if _er:
                        log("TOOL_ERR_V1 %s: %s" % (str(name)[:30], _er))
            except Exception:
                pass
            try:  # TOOL_LAT_V1 + TOOL_SLOW_V1
                _tool_lat_add(name, _dt_t, ok=bool(isinstance(_r, dict) and _r.get("ok", True)))
                if _dt_t >= _TOOL_SLOW_S:
                    log("TOOL_SLOW_V1 %s %.1fs (prag %.0fs)" % (name, _dt_t, _TOOL_SLOW_S), "warn")
            except Exception:
                pass
            if _ck and isinstance(_r, dict) and _r.get("ok"):
                with _EXEC_CACHE_LOCK:
                    _TOOL_CACHE[_ck] = (time.time(), _r)
                    if len(_TOOL_CACHE) > 2000:
                        _TOOL_CACHE.pop(next(iter(_TOOL_CACHE)), None)
            return _r
        except _cfx.TimeoutError:
            _sid_to = ""
            try:
                _sid_to = str(_CUR_SID_V.get() or "")
            except Exception:
                _sid_to = ""
            try:
                _kpg = _kill_active_pgids(_sid_to)
                _kpg_c = _kill_active_pgids("call:" + _call_id_t)
                _kpg = int(_kpg or 0) + int(_kpg_c or 0)
                if _kpg:
                    log("PROC_GROUP_KILL_V1: tool timeout %s -> ubijeno %d pgid" % (name, _kpg), "warn")
            except Exception:
                pass
            try:
                if _stopped and not _timed_out:
                    log("TOOL_STOP_V1: %s prekinut (stop/deadline) poslije %.2fs" % (name, time.time() - _ts))
                else:
                    log("TOOL_TIMEOUT_V1: %s > %ss" % (name, tmo))
            except Exception:
                pass
            try:
                _tool_lat_add(name, float(tmo), ok=False, timeout=True)
            except Exception:
                pass
            _ex.shutdown(wait=False, cancel_futures=True)
            if str(name) in _MUTATING or str(name) in _MUTATING_SHELL:  # MUTATING_SHELL_V1
                _tres = {"ok": False, "timeout": True, "may_have_run": True, "no_retry": True,
                         "err": "TOOL_TIMEOUT: '%s' did not confirm within %ss; it MAY have executed — DO NOT repeat, check the state" % (name, tmo)}
            else:
                _tres = {"ok": False, "err": "TOOL_TIMEOUT: tool '%s' did not respond within %ss" % (name, tmo), "timeout": True}
            # TOOL_TIMEOUT_CLEANUP_V1: PostToolUse + UI tool_result must fire even if the worker never returns.
            try:
                _cn_to = _tool_canon(name)
                with _TIMEOUT_CLEANED_LOCK:
                    _do_clean = _call_id_t not in _TIMEOUT_CLEANED
                    if _do_clean:
                        _TIMEOUT_CLEANED[_call_id_t] = time.time()
                        if len(_TIMEOUT_CLEANED) > 500:
                            _TIMEOUT_CLEANED.pop(next(iter(_TIMEOUT_CLEANED)), None)
                if _do_clean:
                    try:
                        _psto = _run_hooks("PostToolUse", {"event": "PostToolUse", "tool": _cn_to,
                                                           "args": args, "sid": _sid_to,
                                                           "result": _tres, "cwd": os.getcwd(),
                                                           "timeout": True}, tool=_cn_to)
                        _HOOKS_STATS["post"] += 1
                        if isinstance(_psto, dict):
                            if _psto.get("context"):
                                _tres["hook_context"] = " | ".join(_psto["context"])[:2000]
                            if _psto.get("blocked"):
                                _tres["hook_post_blocked"] = str(_psto.get("reason") or "")[:300]
                            if _psto.get("errors"):
                                _tres["hook_post_errors"] = _psto["errors"]
                    except Exception as _he_to:
                        log("HOOKS_V1: PostToolUse timeout greska: %s" % str(_he_to)[:160], "error")
                    try:
                        _ui_tool_result(name, False, int((time.time() - _ts) * 1000), _tres, sid=_sid_to)
                    except Exception:
                        pass
            except Exception:
                pass
            return _tres
    except Exception as e:
        return {"ok": False, "err": str(e)[:200]}


