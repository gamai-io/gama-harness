"""Extracted from gama_harness (gama_run_agent); live harness context resolved at call time."""


def run_agent(harness, text, sid=None, max_steps=30, model=None):
    """HOOKS_V1: SessionStart (new sid) before, Stop after the final answer.

    Also applies TOOLSET_V1 raw spec (X-Gama-Tools / body tools) through a
    contextvar that lasts only for this call (reset in finally).
    """
    h = harness
    _BUDGET_TLS = h._BUDGET_TLS
    _CUR_TEXT_BY_SID = h._CUR_TEXT_BY_SID
    _EFFECTIVE_TEXT = h._EFFECTIVE_TEXT
    _EXEC_PLAN = h._EXEC_PLAN
    _HOOKS_STATS = h._HOOKS_STATS
    _LAST_PLAN = h._LAST_PLAN
    _PRE_TLS = h._PRE_TLS
    _PUBMEM = h._PUBMEM
    _RUN_AGENT_CORE = h._RUN_AGENT_CORE
    _TOOLSET_V = h._TOOLSET_V
    _TOOLSPEC_TLS = h._TOOLSPEC_TLS
    _agents_done = h._agents_done
    _agents_touch = h._agents_touch
    _bon_run = h._bon_run
    _brain_beat = h._brain_beat
    _budget_begin = h._budget_begin
    _code_like = h._code_like
    _cwd_effective = h._cwd_effective
    _evidence_postprocess = h._evidence_postprocess
    _external_profile = h._external_profile
    _followup_inject = h._followup_inject
    _freeze_clear = h._freeze_clear
    _harbor_bridge_active = h._harbor_bridge_active
    _intent_set = h._intent_set
    _manifest_write = h._manifest_write
    _model_escalate = h._model_escalate
    _p2_did_work = h._p2_did_work
    _p2_mode = h._p2_mode
    _p2_route_on = h._p2_route_on
    _profile = h._profile
    _re = h._re
    _risk_shadow_v2 = h._risk_shadow_v2
    _run_agent_p2 = h._run_agent_p2
    _run_hooks = h._run_hooks
    _sess_deque = h._sess_deque
    _sess_dir_update = h._sess_dir_update
    _sess_files_update = h._sess_files_update
    _set_cur_text = h._set_cur_text
    _toolset_begin = h._toolset_begin
    _toolset_reset = h._toolset_reset
    _ui_phase = h._ui_phase
    _ui_reset = h._ui_reset
    _ui_status = h._ui_status
    _wt_active = h._wt_active
    log = h.log
    os = h.os
    time = h.time
    try:
        _pt = str(text or "")
        if _re.search(r"(?i)(izvr[sš]i|sprovedi|realizuj|execute|provedi)\b.{0,40}(plan|korak|koraka|koraci)|\bta\s+2\s+koraka\b|"
                      r"\b(?:uradi|radi|izvrsi|kreni|ajde)\s+(?:oba|to|ga|ih)\b|\b(?:kreni|go\s+ahead|proceed|do\s+it|nastavi)\b", _pt):
            _lp = str(_LAST_PLAN.get(str(sid or "default")) or "")
            if _lp:
                text = ("PRETHODNI PLAN (iz prethodne poruke, izvrsi ga tacno):\n" + _lp +
                        "\n\nKORISNIK SADA: " + _pt)
                _EFFECTIVE_TEXT[0] = text
                try:
                    _EXEC_PLAN[str(sid or "default")] = time.time()
                except Exception:
                    pass
                log("PLAN_CARRY_V1: prethodni plan ubacen (%d znakova)" % len(_lp))
    except Exception:
        pass
    try:
        _set_cur_text(text)
        if str(sid or ""):
            _CUR_TEXT_BY_SID[str(sid)[:80]] = (str(text or ""), time.time())
    except Exception:
        pass
    if _external_profile() and _PUBMEM is not None:
        try:
            _PUBMEM.process_user_text(str(text or ""), sid=str(sid or ""), project=(_cwd_effective() or os.getcwd()))
        except Exception:
            pass
    try:
        _sess_dir_update(sid, text)
    except Exception:
        pass
    try:
        _t_before = text
        text = _followup_inject(sid, text)
        if text != _t_before:
            _EFFECTIVE_TEXT[0] = text
            try:
                _intent_set(text, sid)
            except Exception:
                pass
            try:
                _set_cur_text(text)
            except Exception:
                pass
    except Exception:
        pass
    _p2_fb_from = False
    _tok_pre = None
    try:
        _raw_pre = getattr(_TOOLSPEC_TLS, "raw", None)
        if _raw_pre is not None:
            _names_pre, _unk_pre = _toolset_begin(_raw_pre)
            if _names_pre:
                _tok_pre = _TOOLSET_V.set(set(_names_pre))
                log("TOOLSET_V1: %d alata dozvoljeno (%s)%s" % (
                    len(_names_pre), ",".join(sorted(_names_pre)[:10]),
                    (" unknown=" + ",".join(_unk_pre[:6])) if _unk_pre else ""))
    except Exception as _tpe:
        log("TOOLSET_V1 pre skip: %s" % str(_tpe)[:100], "warn")
    try:
        _p2m = _p2_mode(text)
        if _harbor_bridge_active(sid):
            # HARBOR_P2_WRITE_V1 (2026-12-18): Terminal-Bench tasks are work tasks
            # (they contain "Do not edit X" as a constraint, so forbids_writes is falsely True and
            # terao monolit: filter-js/overfull). U bridge modu forsiraj P2 write osim
            try:
                if not _re.search(r"(?i)(\bhc\b|workstation|winlist|\bwindows\b|C:\\|human compute|\bgui\b)", str(text or "")):
                    _p2m = "write"
            except Exception:
                _p2m = "write"
        if _p2_route_on(_p2m):
            try:
                _ui_reset(str(sid or "default"))
                _ui_phase("thinking", sid=str(sid or "default"))
                _agents_touch(str(sid or "default"), state="working", path="run_agent")
            except Exception:
                pass
            _r2 = _run_agent_p2(text, sid, max_steps=max_steps, model=model,
                                mode=_p2m)
            if _r2 is not None and not _r2.get("verified") and not _p2_did_work(_r2):
                _r_reason = str(_r2.get("reason") or "")
                try:
                    _r_steps = int(_r2.get("steps") or 0)
                except Exception:
                    _r_steps = 0
                if _r_steps == 0 or _re.search(r"(?i)(llm_no_message|llm|empty|timeout|agent greska)", _r_reason):
                    log("P2_FALLBACK_V1 reason=%s steps=%d -> monolit" % (_r_reason[:100], _r_steps), "warn")
                    _p2_fb_from = True
                    _r2 = None
            if _r2 is not None:
                try:
                    _sess_files_update(sid, text, _r2)
                except Exception:
                    pass
                try:
                    _st2 = str(_r2.get("say") or "")
                    if len(_st2) > 20 and _re.search(r"(?i)(plan|korak|koraka|koraci)", str(text or "") + " " + _st2):
                        _LAST_PLAN[str(sid or "default")] = _st2[:2500]
                except Exception:
                    pass
                try:
                    _ui_phase("answering", sid=str(sid or "default"))
                    _agents_done(str(sid or "default"), ok=bool(_r2.get("ok")))
                except Exception:
                    pass
                log("GAMA_AGENT_LOOP_V1: p2 odgovor (verified=%s)" % _r2.get("verified"))
                _EFFECTIVE_TEXT[0] = ""
                try:
                    if _external_profile() and _PUBMEM is not None and isinstance(_r2, dict):
                        _PUBMEM.learn_from_trajectory(str(sid or ""), str(text or ""), _r2.get("trajectory") or [], str(_r2.get("say") or ""))
                        _PUBMEM.ingest_learnings(str(_r2.get("say") or ""), sid=str(sid or ""), source="agent")
                except Exception:
                    pass
                if _tok_pre is not None:
                    try:
                        _TOOLSET_V.reset(_tok_pre)
                    except Exception:
                        pass
                return _r2
            _p2_fb_from = True
            log("P2_FALLBACK_V1: _run_agent_p2 vratio None -> monolit", "warn")
    except Exception as _p2e:
        _p2_fb_from = True
        log("P2_FALLBACK_V1: %s -> monolit" % str(_p2e)[:160], "warn")
    try:
        if str(sid or ""):
            _CUR_TEXT_BY_SID[str(sid)[:80]] = (str(text or ""), time.time())
    except Exception:
        pass
    _risk_shadow_v2(text, sid or "")
    _sid = str(sid or "default")
    try:  # PREAGENT_BUDGET_V1
        _PRE_TLS.t0 = time.time()
    except Exception:
        pass
    _ui_err = False
    try:
        _ui_reset(_sid)
        _ui_phase("thinking", sid=_sid)
        _ui_status("razmisljam", max_steps=int(max_steps or 0), sid=_sid, force=True)
        _brain_beat("harness", _sid, "chat: " + str(text or "")[:80])  # BRAIN_BEAT_V1
    except Exception:
        pass
    _hb_stop = None
    try:
        import threading as _thb
        _hb_stop = _thb.Event()
        _hb_t0 = time.time()
        def _hb_loop():
            while not _hb_stop.wait(2.5):
                try:
                    _ui_status("radi… %.0fs" % (time.time() - _hb_t0), sid=_sid)
                except Exception:
                    return
        _thb.Thread(target=_hb_loop, daemon=True, name="ui-hb").start()
    except Exception:
        _hb_stop = None
    try:
        _agents_touch(_sid, state="working", path="run_agent")
    except Exception:
        pass
    try:
        if not _wt_active():
            _budget_begin()
            _BUDGET_TLS.req_sid = _sid
    except Exception:
        pass
    _tok = None
    try:
        _raw = getattr(_TOOLSPEC_TLS, "raw", None)
        if _raw is not None:
            _names, _unk = _toolset_begin(_raw)
            if _names:
                _tok = _TOOLSET_V.set(set(_names))
                log("TOOLSET_V1: %d alata dozvoljeno (%s)%s" % (
                    len(_names), ",".join(sorted(_names)[:10]),
                    (" unknown=" + ",".join(_unk[:6])) if _unk else ""))
    except Exception as _tse:
        log("TOOLSET_V1: spec greska: %s" % str(_tse)[:120], "warn")
    _new = False
    try:
        _new = len(_sess_deque(_sid)) == 0
    except Exception:
        pass
    if _new:
        try:
            _hs = _run_hooks("SessionStart", {"event": "SessionStart", "sid": _sid,
                                              "cwd": os.getcwd(), "profile": _profile()})
            _HOOKS_STATS["session_start"] += 1
            if _hs.get("context"):
                log("HOOKS_V1: SessionStart context: %s" % (" | ".join(_hs["context"])[:200]))
        except Exception as _se:
            log("HOOKS_V1: SessionStart greska: %s" % str(_se)[:120], "error")
    try:
        # BEST_OF_N_V1 (2026-11-13): opt-in (GAMA_BON>1) za kod zadatke; default = staro ponasanje.
        _bon_out = _bon_run(text, sid=sid, max_steps=max_steps, model=model)
        out = _bon_out if _bon_out is not None else _RUN_AGENT_CORE(text, sid=sid, max_steps=max_steps, model=model)
        try:
            _cont = 0
            try:
                import gama_p0 as _P0c
                _p0_on = _P0c.enabled()
            except Exception:
                _p0_on = False
            _cont_on = (not _p0_on) and str(os.environ.get("GAMA_CONTINUE_ON_CAP", "1")).strip().lower() not in ("0", "false", "off", "no")
            _cont_deadline = time.time() + float(os.environ.get("GAMA_CONTINUE_BUDGET", "900"))
            def _has_side(_o):
                _SIDE = ("mail", "wa_send", "wa_send_file", "send_file", "sql_write", "git", "ponuda",
                         "upload", "schedule", "hc", "run_program", "harness_deploy", "ssh", "fanout")
                for _t in ((_o or {}).get("trajectory") or []) if isinstance(_o, dict) else []:
                    if not isinstance(_t, dict) or not _t.get("ok"):
                        continue
                    _tn = str(_t.get("tool") or "")
                    if _tn in _SIDE:
                        return True
                    if _tn in ("run", "shell", "bash"):
                        _c = str((_t.get("args") or {}).get("cmd") or "")
                        if _re.search(r"(?i)(\brm\s+-|curl\s+.*-X\s*(POST|PUT|DELETE)|wget\s+.*--post|"
                                      r"git\s+push|npm\s+publish|pip\s+install|systemctl\s+(start|stop|restart))", _c):
                            return True
                return False
            _side = _has_side(out)
            while (isinstance(out, dict) and out.get("note") in ("max_steps_partial", "unverified_partial")
                   and _cont < 3 and _cont_on and not _has_side(out) and time.time() < _cont_deadline):
                _cont += 1
                _prev_say = str((out or {}).get("say") or "")[:1200]
                _seen_cmds = []
                for _t4 in ((out or {}).get("trajectory") or []):
                    try:
                        _c4 = str(((_t4.get("args") or {}).get("cmd") or "")).strip()
                        if _c4:
                            _seen_cmds.append(_c4[:180])
                    except Exception:
                        continue
                _seen_cmds = list(dict.fromkeys(_seen_cmds))[-10:]
                _cont_text = ("NASTAVI od mjesta gdje si stao. Zadatak: " + str(text or "")[:8000] +
                              "\n\nDo sada: " + _prev_say +
                              ("\n\nVEC IZVRSENO (NE ponavljaj iste komande):\n" +
                               "\n".join("- " + c for c in _seen_cmds) if _seen_cmds else ""))
                # CONT_KEEP_STATE_V1 (blue team): isti sid (FREEZE/contract/plan ostaju vezani) i
                # prenesi gate flagove iz prethodnog turna da ih EVIDENCE_OK ne pregazi.
                try:
                    _freeze_clear(sid)
                except Exception:
                    pass
                _n_tr0 = len((out or {}).get("trajectory") or [])
                _o3 = _RUN_AGENT_CORE(_cont_text, sid=sid, max_steps=max_steps, model=model)
                if not isinstance(_o3, dict):
                    break
                if len(_o3.get("trajectory") or []) == 0 and not _o3.get("ok"):
                    log("CONTINUE_ON_CAP_V1: nastavak bez ijednog novog koraka -> stop")
                    _o3["no_progress"] = True
                    out = _o3
                    break
                # spoji trajektoriju i dokaze
                _tr = list((out or {}).get("trajectory") or []) + list(_o3.get("trajectory") or [])
                _o3["trajectory"] = _tr[-200:]
                for _k3 in ("gate", "contract_repair", "model_invalid_tool_format", "timeout", "stopped",
                            "missing_files", "unverified_partial"):
                    if (out or {}).get(_k3) and not _o3.get(_k3):
                        _o3[_k3] = (out or {}).get(_k3)
                        if _k3 in ("gate", "contract_repair", "model_invalid_tool_format"):
                            _o3["ok"] = False
                _o3["continued"] = _cont
                _o3["steps_total"] = int((out or {}).get("steps_total") or (out or {}).get("steps") or 0) + \
                    int(_o3.get("steps") or 0)
                if _o3.get("ok"):
                    _o3.pop("note", None)
                out = _o3
                log("CONTINUE_ON_CAP_V1: nastavak %d (steps_total=%s ok=%s)" % (
                    _cont, _o3.get("steps_total"), _o3.get("ok")))
                if time.time() >= _cont_deadline:
                    log("CONTINUE_ON_CAP_V1: budzet nastavaka potrosen")
                    break
        except Exception:
            pass
        try:  # MODEL_ESCALATE_V1 (function _model_escalate; testable without an LLM)
            out = _model_escalate(text, sid, max_steps, model, out)
        except Exception as _esce:
            log("MODEL_ESCALATE_V1 skip: %s" % str(_esce)[:100], "warn")
        # laki zadaci 4/4 za sva 3 modela (3x trosak, 0 dobitka), a na LRU zadatku deepseek/qwen padaju,
        try:
            _nb = int(os.environ.get("GAMA_NBEST", "0") or 0)
            if _nb > 0 and _code_like(text) and not (isinstance(out, dict) and out.get("escalated")):
                _tro = out.get("trajectory") or []
                _tests_failed = any(
                    isinstance(_t, dict) and _t.get("tool") in ("run", "shell", "test_run", "bash")
                    and _t.get("ok") is False for _t in _tro)
                _skip_reason = str(((out.get("test") or {}) if isinstance(out.get("test"), dict) else {}).get("note") or "")
                _no_tests_only = ("no_tests_collected" in _skip_reason) or (out.get("test") or {}).get("skipped") == "no_tests_collected"
                _need_alt = ((not bool(out.get("ok"))) or (out.get("verified") is False and _tests_failed)) and not _no_tests_only
                if _need_alt:
                    _alts = [x.strip() for x in str(os.environ.get(
                        "GAMA_NBEST_MODELS", "")).split(",") if x.strip()]
                    # NBEST_DEAD_SKIP_V1: nikad ne trosi cijeli agent run na mrtvom provajderu
                    try:
                        _dead = {x.strip().lower() for x in str(os.environ.get("GAMA_DEAD_PROVIDERS", "")).split(",") if x.strip()}
                        _alts = [x for x in _alts if str(x).split("/", 1)[0].lower() not in _dead]
                    except Exception:
                        pass
                    for _am in _alts[:_nb]:
                        try:
                            log("NBEST_ON_FAIL_V1: %s -> pokusaj %s" % (
                                str(out.get("engine") or "agent")[:20], _am))
                            _o2 = _RUN_AGENT_CORE(text, sid=str(sid) + "-nb", max_steps=int(max_steps or 12), model=_am)
                            if isinstance(_o2, dict) and _o2.get("ok") and _o2.get("verified"):
                                _o2["nbest"] = {"tried": _am, "first_engine": out.get("engine")}
                                out = _o2
                                log("NBEST_ON_FAIL_V1: %s uspio -> koristim njegov rezultat" % _am)
                                break
                        except Exception as _nbe:
                            log("NBEST_ON_FAIL_V1 %s greska: %s" % (_am, str(_nbe)[:90]))
        except Exception as _nbv:
            log("NBEST_ON_FAIL_V1 skip: %s" % str(_nbv)[:100])
    except Exception as _e:
        try:
            import traceback as _tbx
            log("ENGINE_ERROR_TRACE_V1 sid=%s err=%s\n%s" % (str(sid)[:40], str(_e)[:120],
                                                             _tbx.format_exc()[-700:]), "error")
        except Exception:
            pass
        _ui_err = True
        try:
            _ui_phase("error", sid=_sid)  # UI_EVENTS_V1
            _ui_status("greska: %s" % str(_e)[:120], sid=_sid, force=True)
        except Exception:
            pass
        try:
            _run_hooks("Stop", {"event": "Stop", "sid": _sid, "ok": False,
                                "say": "error: %s" % str(_e)[:500], "steps": 0})
            _HOOKS_STATS["stop"] += 1
        except Exception:
            pass
        raise
    try:  # RUN_MANIFEST_V1: record the outcome for metrics (no effect on the response)
        _manifest_write(_sid, text, out if isinstance(out, dict) else {})
    except Exception:
        pass
    try:
        _run_hooks("Stop", {"event": "Stop", "sid": _sid,
                            "ok": bool(out.get("ok")) if isinstance(out, dict) else False,
                            "say": str((out or {}).get("say") or "")[:4000] if isinstance(out, dict) else "",
                            "steps": (out or {}).get("steps") if isinstance(out, dict) else None,
                            "engine": (out or {}).get("engine") if isinstance(out, dict) else None})
        _HOOKS_STATS["stop"] += 1
    except Exception as _ste:
        log("HOOKS_V1: Stop greska: %s" % str(_ste)[:120], "error")
    finally:
        try:
            if _hb_stop is not None:
                _hb_stop.set()  # UI_HEARTBEAT_V1 stop
        except Exception:
            pass
        try:
            _ui_phase("error" if _ui_err else "done", sid=_sid)
        except Exception:
            pass
        _toolset_reset(_tok)
        try:
            _TOOLSPEC_TLS.raw = None
        except Exception:
            pass
        try:  # AGENTS_STATUS_V1: zavrsen zahtjev -> idle
            _agents_done(_sid, ok=bool(isinstance(out, dict) and out.get("ok")))
        except Exception:
            pass
    _EFFECTIVE_TEXT[0] = ""
    try:
        out = _evidence_postprocess(out, sid, text)
    except Exception:
        pass
    try:
        _sess_files_update(sid, text, out)
    except Exception:
        pass
    try:
        _sout = str((out or {}).get("say") or "") if isinstance(out, dict) else ""
        if len(_sout) > 20 and _re.search(r"(?i)(plan|korak|koraka|koraci)", str(text or "") + " " + _sout):
            _LAST_PLAN[str(sid or "default")] = _sout[:2500]
    except Exception:
        pass
    if _p2_fb_from and isinstance(out, dict):
        try:
            out["fallback_from"] = "agent-p2"
        except Exception:
            pass
    try:
        if _external_profile() and _PUBMEM is not None and isinstance(out, dict):
            _PUBMEM.learn_from_trajectory(str(sid or ""), str(text or ""), out.get("trajectory") or [], str(out.get("say") or ""))
            _PUBMEM.ingest_learnings(str(out.get("say") or ""), sid=str(sid or ""), source="agent")
    except Exception:
        pass
    return out


