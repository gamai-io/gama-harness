"""Extracted from gama_harness (_run_agent_bounded) into gama_core.agent.run_agent_bounded; live harness context resolved at call time."""


def _run_agent_bounded(harness, text, sid, max_steps, model, timeout=None):
    h = harness
    _AGENT_SEM = h._AGENT_SEM
    _SUBAGENT_SEM = h._SUBAGENT_SEM
    _final_evidence_guard = h._final_evidence_guard
    _otel_begin = h._otel_begin
    _otel_end = h._otel_end
    _run_agent_bounded_inner = h._run_agent_bounded_inner
    _turn_log_write = h._turn_log_write
    os = h.os
    time = h.time
    _is_sub = str(sid or "").startswith("sub-")
    _sem = _SUBAGENT_SEM if _is_sub else _AGENT_SEM
    _wait_s = float(os.environ.get("GAMA_SUBAGENT_WAIT", "600") if _is_sub else os.environ.get("GAMA_AGENT_WAIT", "300"))
    _got = _sem.acquire(timeout=_wait_s)
    if not _got:
        return {"ok": False, "busy": True, "retry_after": 10, "steps": 0, "engine": "busy",
                "say": "Busy: too many active tasks. Try again in ~10s."}
    try:
        _t_tl = time.time()
        _ocm, _osp = _otel_begin("agent.run", {"sid": str(sid or "")[:80],
                                               "max_steps": int(max_steps or 0),
                                               "timeout": timeout})
        try:
            _out_b = None
            if _is_sub:
                try:
                    from gama_core.agent import subagent_proc as _subproc
                    _out_b = _subproc.run_subagent_worker(
                        h, text, sid, max_steps, model, timeout=timeout)
                except Exception:
                    _out_b = None
            if _out_b is None:
                _out_b = _run_agent_bounded_inner(text, sid, max_steps, model, timeout=timeout)
            try:
                _out_b = _final_evidence_guard(_out_b)
            except Exception:
                pass
            try:
                _turn_log_write(sid, _out_b, int((time.time() - _t_tl) * 1000), model=model)
            except Exception:
                pass
            _otel_end(_ocm, _osp, {
                "ok": bool(_out_b.get("ok")) if isinstance(_out_b, dict) else False,
                "steps": (_out_b.get("steps") if isinstance(_out_b, dict) else None),
                "engine": (_out_b.get("engine") if isinstance(_out_b, dict) else None),
                "wall_ms": int((time.time() - _t_tl) * 1000),
            })
            return _out_b
        except BaseException as _oe:
            _otel_end(_ocm, _osp, {"ok": False, "error": type(_oe).__name__}, _oe)
            raise
    finally:
        if _got:
            try:
                _sem.release()
            except Exception:
                pass

