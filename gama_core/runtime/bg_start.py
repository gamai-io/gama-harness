"""Extracted from gama_harness (_bg_start) into gama_core.runtime.bg_start; live harness context resolved at call time."""


def _bg_start(harness, text, sid, profile="", token="", model=None):
    """Run the agent run in the background; return job_id immediately. Result in _BG_JOBS[job_id]."""
    h = harness
    _BG_JOBS = h._BG_JOBS
    _BG_LOCK = h._BG_LOCK
    _CUR_TOKEN_V = h._CUR_TOKEN_V
    _llm_ctx_set = h._llm_ctx_set
    _owner_token_ok = h._owner_token_ok
    _push_notify_async = h._push_notify_async
    _set_cur_sid = h._set_cur_sid
    _set_profile = h._set_profile
    emit_event = h.emit_event
    run_agent = h.run_agent
    threading = h.threading
    time = h.time
    import uuid as _uu
    _jid = _uu.uuid4().hex[:12]
    with _BG_LOCK:
        if len(_BG_JOBS) > 100:
            for _k in sorted(_BG_JOBS, key=lambda k: _BG_JOBS[k].get("ts", 0))[:30]:
                if _BG_JOBS[_k].get("state") != "running":
                    _BG_JOBS.pop(_k, None)
        _BG_JOBS[_jid] = {"job_id": _jid, "sid": str(sid or ""), "state": "running",
                          "ts": time.time(), "result": None, "err": ""}

    def _run():
        try:
            try:
                _set_profile(profile or "")
                _CUR_TOKEN_V.set(token or "")
                _set_cur_sid(str(sid or ""))  # BG_SID_TAG_V1: emit_event iz bg joba nosi svoj sid
                try:
                    _llm_ctx_set(str(sid or "")[:40], str(sid or ""), "background")
                except Exception:
                    pass
                if _owner_token_ok(token or ""):
                    _set_profile("full")
            except Exception:
                pass
            _out = run_agent(text, sid=sid, model=model)
            with _BG_LOCK:
                _BG_JOBS[_jid]["state"] = "done"
                _BG_JOBS[_jid]["result"] = _out
                _BG_JOBS[_jid]["ts_done"] = time.time()
            try:  # WEBPUSH_BG_DONE_V1
                _push_notify_async("GAMACODE — background job finished", str((_out or {}).get("say") or "")[:140],
                                   tag="bg-" + str(_jid), url="/ui?sid=" + str(sid or ""))
            except Exception:
                pass
            try:
                emit_event({"type": "bg_done", "job_id": _jid, "sid": str(sid or ""),
                            "ok": bool((_out or {}).get("ok")), "say": str((_out or {}).get("say") or "")[:160]})
            except Exception:
                pass
        except Exception as _e:
            with _BG_LOCK:
                _BG_JOBS[_jid]["state"] = "error"
                _BG_JOBS[_jid]["err"] = str(_e)[:200]
                _BG_JOBS[_jid]["ts_done"] = time.time()

    threading.Thread(target=_run, daemon=True, name="bg-" + _jid).start()
    return _jid

