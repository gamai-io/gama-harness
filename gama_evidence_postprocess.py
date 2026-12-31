"""Extracted from gama_harness (gama_evidence_postprocess); live harness context resolved at call time."""


def evidence_postprocess(harness, out, sid=None, text=None):
    """EVIDENCE_POSTPROCESS_V1: jedinstveni finalni prolaz — say iz bundla + claim checker."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    _clean_answer_meta = h._clean_answer_meta
    _cur_user = h._cur_user
    _intent_get = h._intent_get
    _intent_kind = h._intent_kind
    _perf_mark = h._perf_mark
    _task_state_save = h._task_state_save
    log = h.log
    try:
        if not isinstance(out, dict):
            return out
        import gama_evidence as _GEp2
        _s = str(sid or _CUR_SID_V.get() or "")
        _t = str(text or _cur_user() or "")
        _perf_mark("postprocess", _s)
        _b = _GEp2.get(_s) or _GEp2.new_turn(_s, _t)
        _say0 = out.get("say")
        if _say0 is None:
            _say0 = out.get("answer")
        if _say0 is not None:
            _say, _b2, _viol = _GEp2.finalize(_s, _t, str(_say0), trajectory=out.get("trajectory"),
                                              intent=_intent_get(_s))
            if isinstance(_say, str) and _say.strip():
                _say = _clean_answer_meta(_say)
                out["say"] = _say
                out["answer"] = _say
            out["evidence_bundle"] = _GEp2.compact(_b2)
            log("EVIDENCE_POSTPROCESS_V1 edits=%d tests=%s violations=%d sid=%s" % (
                len((_b2 or {}).get("edits") or []),
                bool((( _b2 or {}).get("tests") or {}).get("ran")),
                len(_viol or []), _s[:40]))
        try:  # TASK_STATE_V1: status zadatka za "nastavi"
            _stt = "stopped" if out.get("stopped") else (
                "partial" if out.get("partial") or out.get("timeout") else (
                    "completed" if out.get("ok") else "failed"))
            _ik = str((_b or {}).get("intent") or _intent_kind(_s) or "")
            if _ik in ("code_fix", "action", "code_read", "research", "question", "compare") and (
                    out.get("trajectory") or len(str(_b.get("text") or _t)) > 30 or _ik in ("code_fix", "action")):
                _sn = _task_state_save(_s, _t, _stt, out.get("trajectory"))
                if _sn:
                    log("TASK_STATE_SAVED_V1 status=%s goal=%s sid=%s" % (
                        _stt, str(_sn.get("goal") or "")[:60], _s[:30]))
        except Exception:
            pass
    except Exception as _epp:
        try:
            log("EVIDENCE_POSTPROCESS_V1 skip: %s" % str(_epp)[:90])
        except Exception:
            pass
    return out


