"""Extracted from gama_harness (gama_stall_guard_start); live harness context resolved at call time."""


def stall_guard_start(harness, label="chat"):
    """STALL_GUARD_V1 (2026-12-02): if a call stalls (no Python frame change) >8 s,
    write the stack to the log. Why: 133 s and 77 s pauses in /chat had no log lines
    (not the LLM), so the time loss couldn't be found from the log.

    Returns a stop function (idempotent)."""
    h = harness
    log = h.log
    os = h.os
    sys = h.sys
    threading = h.threading
    time = h.time
    try:
        _tid = threading.get_ident()
        _stop = threading.Event()

        def _w():
            import traceback as _tb
            _last_sig = None
            _last_change = time.time()
            _warned = 0.0
            while not _stop.wait(1.0):
                try:
                    _fr = sys._current_frames().get(_tid)
                    if _fr is None:
                        return
                    _st = _tb.extract_stack(_fr, limit=10)
                    _sig = "|".join("%s:%s" % (os.path.basename(f.filename), f.lineno) for f in _st[-2:])
                    _now = time.time()
                    if _sig != _last_sig:
                        _last_sig = _sig
                        _last_change = _now
                        continue
                    _dt = _now - _last_change
                    if _dt > 8 and (_now - _warned) > 15:
                        _warned = _now
                        _chain = " <- ".join("%s:%s(%s)" % (os.path.basename(f.filename), f.lineno, f.name)
                                             for f in reversed(_st))
                        log("STALL_GUARD_V1 %s stuck %.0fs at %s" % (label, _dt, _sig), "warn")
                        log("STALL_GUARD_STACK %s | %s" % (label, _chain), "warn")
                        try:
                            for _tid2, _fr2 in list(sys._current_frames().items()):
                                if _tid2 == threading.get_ident():
                                    continue
                                _st2 = _tb.extract_stack(_fr2, limit=6)
                                _cn2 = " <- ".join("%s:%s(%s)" % (os.path.basename(f.filename), f.lineno, f.name)
                                                   for f in reversed(_st2))
                                if "run_agent" in _cn2 or "agent_loop" in _cn2 or "step" in _cn2:
                                    log("STALL_GUARD_THREAD %s tid=%s | %s" % (label, _tid2, _cn2[:700]), "warn")
                        except Exception:
                            pass
                except Exception:
                    return

        threading.Thread(target=_w, daemon=True).start()
        return _stop.set
    except Exception:
        return lambda: None


