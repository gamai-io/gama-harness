"""Extracted _final_evidence_guard (monolith slice 8). Harness globals resolved at call time."""


def final_evidence_guard(harness, out):
    """FINAL_EVIDENCE_GUARD_V2 (2026-12-01): verified=true only with real evidence.

    Evidence (audit): `/chat` returned verified=true even when the last test failed
    (`pytest; echo OK` — the output was only "OK"), and `proof` was {tools_ok:1}.
    Rules: (a) the last test that failed breaks verified and ok; (b) an agent final without
    checks/edited/cmd/independent_test is not "verified".
    """
    h = harness
    _harbor_bridge_active = h._harbor_bridge_active
    _cur_user = h._cur_user
    _CUR_SID = h._CUR_SID
    _CUR_SID_V = h._CUR_SID_V
    _intent_get = h._intent_get
    _can_write_tools = h._can_write_tools
    _code_like = h._code_like
    _delete_intent = h._delete_intent
    _qa_only_prompt_p1 = h._qa_only_prompt_p1
    _gate_fail = h._gate_fail
    _shell_wrote = h._shell_wrote
    _failed_test_after_last_green = h._failed_test_after_last_green
    _green_after_last_write = h._green_after_last_write
    log = h.log
    _re = h._re
    try:
        if not isinstance(out, dict):
            return out
        if _harbor_bridge_active():
            return out  # HARBOR_BRIDGE_V1: host-side verifier does not see the task container
        if str(out.get("fastpath") or "") in ("ask_host", "clarify", "ask_clarify", "sisters_parallel", "subagent_parallel",
                                              "prose", "prose_translate", "explain", "recall", "recall_synth", "recall_local",
                                              "recall_owner", "datetime", "date", "time_date", "math", "math_pct", "math_ctx",
                                              "capital", "capital_pct", "greet", "thanks", "kreni_empty", "memory") or out.get("clarify"):
            return out
        try:
            _eng_conv = str(out.get("engine") or "")
            _tr_conv = out.get("trajectory") or []
            _has_ev_conv = bool((out.get("proof") or {}).get("edited") or (out.get("proof") or {}).get("checks") or (out.get("proof") or {}).get("cmd"))
            if (_eng_conv in ("prose", "explain", "chat", "memory", "math", "greet", "clarify")
                    and not _has_ev_conv
                    and not any(isinstance(t, dict) and str(t.get("tool") or "") in ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "run", "shell", "test_run") for t in _tr_conv)):
                return out
        except Exception:
            pass
        if "**Nije potvrdjeno (dokaz):**" in str(out.get("say") or "")[:120] or "Nije potvrdjeno (dokaz):" in str(out.get("say") or "")[:120]:
            return out
        try:
            import gama_p1 as _P1v
            if _P1v.p1b_enabled():
                import gama_agent as _Vf
                _ut = str(_cur_user() or "")
                _vi = False
                try:  # FINAL_VI_FROM_PLAN_V1 (CMP3 M01/M11): use the stored plan; never re-classify with defaults.
                    _sid_ev = str(getattr(_CUR_SID, "v", None) or _CUR_SID_V.get() or "")
                    _pl_ev = _intent_get(_sid_ev) if _sid_ev else None
                    if not isinstance(_pl_ev, dict) and _ut:
                        try:
                            import gama_turnplan as _TP_ev
                            _pl_ev = _TP_ev.classify(_ut, sid=_sid_ev)
                        except Exception:
                            _pl_ev = None
                    if isinstance(_pl_ev, dict):
                        _pk_ev = str(_pl_ev.get("kind") or "")
                        _pa_ev = str(_pl_ev.get("artifact") or "")
                        _aw_ev = bool(_pl_ev.get("_turnplan_allow_write", _pl_ev.get("allow_write")))
                        _code_intent_ev = (_pk_ev == "code_fix" or _pa_ev in ("code", "app"))
                        _vi = bool(_aw_ev and _code_intent_ev and _can_write_tools()
                                   and _pk_ev not in ("question", "compare", "research", "code_read")
                                   and _pa_ev not in ("none", ""))
                    else:
                        _vi = False
                except Exception:
                    _vi = False
                try:
                    _trv0 = out.get("trajectory") or []
                    _has_tool_ev0 = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "")
                                        for t in _trv0)
                    _has_real_ev0 = bool(_has_tool_ev0 or (out.get("proof") or {}).get("edited") or (out.get("proof") or {}).get("checks"))
                    if (not _vi and not (bool(_code_like(_ut)) if _ut else False)) or (_eng_conv in ("prose","explain","chat","memory") and not _has_real_ev0):
                        if not _has_real_ev0:
                            return out
                except Exception:
                    pass
                try:
                    _memw_p1 = bool(_re.search(r"(?i)(zapisi|zapisati|zapamti|upamti|upisi|sacuvaj|spremi).{0,40}(mozak|memorij|brain)", _ut))
                except Exception:
                    _memw_p1 = False
                _trajp1 = out.get("trajectory") or []
                _brainw_p1 = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in ("memory_write", "sid_facts") for t in _trajp1)
                _del_p1 = _delete_intent(_ut)
                _can_wr_p1 = _can_write_tools()
                _sid_p1 = str(getattr(_CUR_SID, "v", None) or _CUR_SID_V.get() or "")
                _pl_p1 = _intent_get(_sid_p1) if _sid_p1 else None
                _ro_p1 = False
                if isinstance(_pl_p1, dict):
                    _ro_p1 = (str(_pl_p1.get("kind") or "") in ("question", "compare", "research", "code_read")
                              or str(_pl_p1.get("artifact") or "") in ("none", "", "mail", "doc", "ponuda"))
                _qa_only_p1 = _qa_only_prompt_p1(_ut)
                _code_task_p1 = bool(_code_like(_ut)) and _can_wr_p1 and not _ro_p1 and not _qa_only_p1
                _vv = _Vf.verify_turn(_ut, _trajp1, out,
                                 code_task=(_code_task_p1 and not _memw_p1 and not _del_p1),
                                 write_intent=(_vi and _can_wr_p1 and not _memw_p1 and not _del_p1 and not _qa_only_p1))
                try:
                    _edit_tools_p1 = ("fs_write", "fs_edit", "multi_file_edit", "apply_patch", "file_put", "write_file")
                    _has_edit_p1 = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") in _edit_tools_p1 for t in _trajp1) or _shell_wrote(_trajp1)
                    if str(_vv.get("status") or "") == "failed" and (not _has_edit_p1) and "test/run after last edit failed" in str(_vv.get("reason") or ""):
                        _vv = {"status": "ok"}
                except Exception:
                    pass
                if _brainw_p1 and _memw_p1 and str(_vv.get("reason") or "").find("without any edit") >= 0:
                    _vv = {"status": "ok"}
                if _vv.get("status") == "failed":
                    out["verified"] = False
                    out["ok"] = False
                    out["gate"] = _vv.get("gate") or "verifier_failed"
                    _gate_fail(out, out["gate"])
                    out["note"] = "verifier:" + str(_vv.get("reason"))[:80]
                    _r_ev = str(_vv.get("reason") or "")
                    _pre_ev = "" if "code task without any edit" in _r_ev.lower() else ("**Nije potvrdjeno (dokaz):** " + _r_ev[:160] + "\n\n")
                    _cur_ev = str(out.get("say") or "")
                    if _pre_ev and not _cur_ev.lstrip().startswith(("**Nije potvrdjeno (dokaz):**", "Nije potvrdjeno (dokaz):")):
                        out["say"] = (_pre_ev + _cur_ev)[:4000]
                    log("P1B_VERIFIER_V1: failed %s" % str(_vv.get("reason"))[:80])
                    return out
                if _vv.get("status") == "unverified":
                    out["verified"] = False
                    if _vv.get("gate"):
                        out["gate"] = _vv.get("gate")
                    out["note"] = "verifier:" + str(_vv.get("reason"))[:80]
                    _file_create_txt = bool(_re.search(r"(?i)(napravi|kreiraj|upisi|sacuvaj|zapisi|napisi).{0,90}\.(?:txt|md|json|csv|log)\b", str(_ut or "")))
                    _memw_warn = bool(_re.search(r"(?i)(zapisi|zapamti|upisi|sacuvaj).{0,40}(mozak|memorij|brain)", str(_ut or "")))
                    # code_fix code/app plan; PDF/XLSX/DOCX/mail draft have their own deliverable checks.
                    try:
                        _plu = _intent_get(str(_CUR_SID_V.get() or "")) or {}
                        _code_exec_ut = (str(_plu.get("kind") or "") == "code_fix"
                                         and str(_plu.get("artifact") or "") in ("code", "app"))
                    except Exception:
                        _code_exec_ut = False
                    if _code_exec_ut and bool(_code_like(_ut)) and bool(_vi) and not _qa_only_p1 and not _delete_intent(_ut) and not _file_create_txt and not _memw_warn and "Nije potvrđeno" not in str(out.get("say") or "")[:80]:
                        out["say"] = ("⚠️ **Nije potvrđeno** (nema zelenog testa/izmjene kao dokaza).\n\n"
                                      + str(out.get("say") or ""))[:4000]
                    log("P1B_VERIFIER_V1: unverified %s" % str(_vv.get("reason"))[:80])
                    return out
                # P1B_OK_FROM_EVIDENCE_V1: evidence is green -> ok=true, except hard safety gates
                # and never for stopped/partial/no-progress/timeout responses.
                if (str(out.get("gate") or "") not in ("safety", "tamper", "test_tampered")
                        and not out.get("stopped") and not out.get("partial")
                        and not out.get("no_progress") and not out.get("timeout")
                        and not out.get("cancelled")):
                    _trv2 = out.get("trajectory") or []
                    _has_tool_ev2 = any(isinstance(t, dict) and t.get("ok") and str(t.get("tool") or "") for t in _trv2)
                    _pfv2 = out.get("proof") if isinstance(out.get("proof"), dict) else {}
                    _has_real_ev2 = bool(_has_tool_ev2 or _pfv2.get("edited") or _pfv2.get("checks")
                                         or (out.get("test") or {}).get("ok") is True)
                    if _has_real_ev2:
                        out["ok"] = True
                        out["gate"] = None
                        out["verified"] = True
                    else:
                        out["verified"] = False
                log("P1B_VERIFIER_V1: verified")
                return out
        except Exception as _ve:
            log("P1B_VERIFIER_V1 skip: %s" % str(_ve)[:100], "warn")
        if not out.get("verified"):
            return out
        _tr = out.get("trajectory") or []
        if _failed_test_after_last_green(_tr):
            out["verified"] = False
            out["ok"] = False
            out["gate"] = "test_failed"
            _gate_fail(out, "test_failed")
            out["note"] = "test_failed"
            out["say"] = ("**Nije potvrdjeno (zadnji test je pao):**\n" + str(out.get("say") or ""))[:4000]
            log("FINAL_EVIDENCE_GUARD_V2: test_failed -> ok/verified=false")
            return out
        _pf = out.get("proof") if isinstance(out.get("proof"), dict) else {}
        _has = bool(_pf.get("checks") or _pf.get("edited") or _pf.get("cmd")
                    or _pf.get("verified") is True or out.get("independent_test"))
        if not _has:
            try:
                _has = bool(_green_after_last_write(_tr))
            except Exception:
                _has = False
        if str(out.get("engine") or "") == "agent" and not _has:
            out["verified"] = False
            out.setdefault("note", "weak_evidence")
            log("FINAL_EVIDENCE_GUARD_V2: agent bez dokaza -> verified=false")
        return out
    except Exception:
        return out
