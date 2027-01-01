"""Extracted from gama_harness (gama_parallel_ro_maybe); live harness context resolved at call time."""


def parallel_ro_maybe(harness, tool_calls, start, store, sid):
    h = harness
    _PARALLEL_RO_MAX = h._PARALLEL_RO_MAX
    _deadline_hit = h._deadline_hit
    _exec_ro_one = h._exec_ro_one
    _parallel_readonly_on = h._parallel_readonly_on
    _ro_eligible = h._ro_eligible
    log = h.log
    os = h.os
    stop_requested = h.stop_requested
    try:
        if not _parallel_readonly_on() or start in store:
            return
        try:
            if _deadline_hit(sid) or stop_requested(sid):
                return
        except Exception:
            pass
        _items = []
        _i = int(start)
        while _i < len(tool_calls) and len(_items) < _PARALLEL_RO_MAX:
            if _i in store:
                break
            _e = _ro_eligible(tool_calls[_i])
            if not _e:
                break
            _items.append((_i, _e[0], _e[1]))
            _i += 1
        if len(_items) < 2:
            return
        import concurrent.futures as _cfx
        import contextvars as _cv2
        _ex = _cfx.ThreadPoolExecutor(max_workers=min(_PARALLEL_RO_MAX, len(_items)))
        _futs = {}
        try:
            for _idx, _nm, _aa in _items:
                try:
                    _ctx = _cv2.copy_context()
                except Exception:
                    _ctx = None

                def _run(_nm=_nm, _aa=_aa):
                    return _exec_ro_one(_nm, _aa)

                try:
                    _futs[_idx] = (_ex.submit(_ctx.run, _run) if _ctx is not None else _ex.submit(_run))
                except Exception as _se:
                    store[_idx] = {"ok": False, "err": "PARALLEL_READONLY_V1 submit: %s" % str(_se)[:160]}
            try:
                _pr_wait = max(1.0, min(90.0, float(os.environ.get("GAMA_PARALLEL_RO_WAIT", "40"))))
            except Exception:
                _pr_wait = 40.0
            for _idx, _fu in _futs.items():
                try:
                    store[_idx] = _fu.result(timeout=_pr_wait)
                except Exception as _rex:
                    store[_idx] = {"ok": False, "err": "PARALLEL_READONLY_V1 timeout/err: %s" % str(_rex)[:160],
                                   "timeout": "timeout" in str(_rex).lower()}
            try:
                log("PARALLEL_READONLY_V1: batch n=%d start=%d" % (len(_items), int(start)))
            except Exception:
                pass
        finally:
            try:
                _ex.shutdown(wait=False)
            except Exception:
                pass
    except Exception as _pex:
        try:
            log("PARALLEL_READONLY_V1 skip: %s" % str(_pex)[:140], "warn")
        except Exception:
            pass


