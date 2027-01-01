"""Extracted from gama_harness (_tail_worker) into gama_core.runtime.tail_worker; live harness context resolved at call time."""


def _tail_worker(harness):
    h = harness
    _TAIL_Q = h._TAIL_Q
    _TAIL_STATS = h._TAIL_STATS
    log = h.log
    while True:
        _sid, _name, _fn = _TAIL_Q.get()
        try:
            _fn()
            _TAIL_STATS["done"] += 1
        except Exception as _te:
            _TAIL_STATS["err"] += 1
            try:
                log("TAIL_ASYNC err sid=%s op=%s: %s" % (_sid, _name, str(_te)[:160]), "warn")
            except Exception:
                pass
        finally:
            try:
                _TAIL_Q.task_done()
            except Exception:
                pass

