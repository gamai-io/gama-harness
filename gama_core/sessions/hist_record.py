"""Extracted from gama_harness (gama_hist_record); live harness context resolved at call time."""


def hist_record(harness, sid, utext, say, reasoning="", steps=None, model="", receipts=None):
    """HIST_RECORD_V1 (2026-11-27): deterministic answers too (budget_set/qty/pct/sql_count...)
    enter session history. Before they were skipped, so "how many pieces now" was left without context.
    HIST_UPSERT_V2 (2026-12-15, live audit): same user in the last pair -> update assistant instead of
    a duplicate pair (happened when postprocessing changed say between _hist_record and _tel_log_chat)."""
    h = harness
    HIST_MSG_MAX = h.HIST_MSG_MAX
    HIST_REASON_MAX = h.HIST_REASON_MAX
    _LAST_MODEL_TL = h._LAST_MODEL_TL
    _conv_mem_add_turn = h._conv_mem_add_turn
    _hist_sig = h._hist_sig
    _hist_steps_compact = h._hist_steps_compact
    _model_canonical = h._model_canonical
    _secret_scrub = h._secret_scrub
    _sess_deque = h._sess_deque
    _steer_pending = h._steer_pending
    _work_notes_get = h._work_notes_get
    json = h.json
    os = h.os
    try:
        if not sid or not str(say or "").strip():
            return
        # STEER_GHOST_GUARD_V1: when a mid-turn steer is still unread, do not persist the
        # old generation's final answer — the agent is about to restart per the new instruction.
        try:
            if _steer_pending(sid):
                return
        except Exception:
            pass
        # CLEAR_NO_REINSERT_V1 (2026-12-15, deep audit): /clear taj turn se ne smije upisati
        _ut_lw = str(utext or "").strip().lower()
        if _ut_lw.startswith("/clear") or (str(say or "").strip().lower().startswith("kontekst sesije je obrisan")):
            return
        try:  # STOP_HIST_NO_OVERWRITE_V1: generic stop must not overwrite partial answer saved by _hist_on_stop
            if str(say or "").strip() in ("Zaustavljeno.", "Zaustavljeno"):
                _dm_st = list(_sess_deque(sid))
                for _m_st in reversed(_dm_st[-4:]):
                    if isinstance(_m_st, dict) and str(_m_st.get("role") or "") == "assistant":
                        if "[ZAUSTAVLJENO" in str(_m_st.get("content") or ""):
                            return
                        break
        except Exception:
            pass
        d = _sess_deque(sid)
        msgs = list(d)
        _say = _secret_scrub(str(say))[:HIST_MSG_MAX]
        _utext = _secret_scrub(str(utext or ""))[:HIST_MSG_MAX]  # HIST_USER_FULL_V2: 2000 was truncating long prompts and causing collisions
        _usig = _hist_sig(_utext) if _utext else ""
        _found = -1
        if _usig:
            for _i in range(len(msgs) - 1, max(-1, len(msgs) - 20), -1):
                _m = msgs[_i]
                if (isinstance(_m, dict) and str(_m.get("role") or "") == "user"
                        and _hist_sig(_m.get("content")) == _usig):
                    _found = _i
                    break
        _rsteps = _hist_steps_compact(steps) if steps else []
        try:
            _rsteps = json.loads(_secret_scrub(json.dumps(_rsteps, ensure_ascii=False)))
        except Exception:
            _rsteps = _hist_steps_compact(steps) if steps else []
        _rtext = _secret_scrub(str(reasoning or ""))[:HIST_REASON_MAX]
        _rmodel = str(model or "")
        if not _rmodel:
            try:
                _rmodel = (getattr(_LAST_MODEL_TL, "name", "")
                           or _model_canonical()
                           or os.environ.get("HARNESS_MODEL", "") or "")
            except Exception:
                _rmodel = ""
        _rmodel = _secret_scrub(str(_rmodel or ""))[:120]
        _rrecs = []
        try:
            if receipts:
                _rjson = _secret_scrub(json.dumps(list(receipts)[-60:], ensure_ascii=False, default=str))
                _rrecs = json.loads(_rjson)[-60:]
        except Exception:
            _rrecs = []
        _wnotes = _work_notes_get(sid)
        def _with_meta(_m):
            if _rtext:
                _m["reasoning"] = _rtext
            if _rsteps:
                _m["steps"] = _rsteps
            if _rrecs:
                _m["receipts"] = _rrecs
            if _rmodel:
                _m["model"] = _rmodel
            if _wnotes:
                _m["notes"] = _wnotes
            return _m
        if _found >= 0:
            # LIVE_TURN_HISTORY_V1 + STEER_CHAT_V1 + HIST_DEDUP_CURRENT_V1:
            # Only update an assistant that belongs to THIS turn (either immediately after
            # the user message or at the end with only steer user messages in between).
            # If later completed turns exist, append a fresh pair instead of rewriting old history.
            _after = msgs[_found + 1:]
            _later_assistant = any(isinstance(x, dict) and str(x.get("role") or "") == "assistant"
                                   for x in _after[:-1])
            _ends_assistant = bool(_after) and isinstance(_after[-1], dict) \
                and str(_after[-1].get("role") or "") == "assistant"
            if not _later_assistant and _ends_assistant:
                _ai = len(msgs) - 1
                if str(msgs[_ai].get("content") or "") != _say:
                    msgs[_ai]["content"] = _say
                if _rtext:
                    msgs[_ai]["reasoning"] = _rtext
                if _rsteps:
                    msgs[_ai]["steps"] = _rsteps
                if _rrecs:
                    msgs[_ai]["receipts"] = _rrecs
                if _rmodel:
                    msgs[_ai]["model"] = _rmodel
                if _wnotes:
                    msgs[_ai]["notes"] = _wnotes
                _conv_mem_add_turn(sid, _utext or str(msgs[_found].get("content") or ""), _say, _rmodel)
                return
            if not _later_assistant and all(isinstance(x, dict) and str(x.get("role") or "") == "user" for x in _after):
                # mid-turn steer user messages after the original prompt, no assistant yet
                d.append(_with_meta({"role": "assistant", "content": _say}))
                _conv_mem_add_turn(sid, _utext or str(msgs[_found].get("content") or ""), _say, _rmodel)
                return
            # older turn: fall through and append the current user+assistant pair
        if _utext:
            d.append({"role": "user", "content": _utext})
        d.append(_with_meta({"role": "assistant", "content": _say}))
        _conv_mem_add_turn(sid, _utext, _say, _rmodel)
        return
    except Exception:
        pass


