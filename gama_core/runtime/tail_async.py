"""Extracted from gama_harness (_tail_async) into gama_core.runtime.tail_async; live harness context resolved at call time."""


def _tail_async(harness, sid, name, fn):
    h = harness
    _TAIL_Q = h._TAIL_Q
    _TAIL_STATS = h._TAIL_STATS
    _queue = h._queue
    _tail_enabled = h._tail_enabled
    _tail_ensure = h._tail_ensure
    log = h.log
    if not _tail_enabled():
        return fn()
    try:
        _tail_ensure()
        _TAIL_Q.put_nowait((str(sid or "default"), str(name), fn))
        _TAIL_STATS["queued"] += 1
        return None
    except _queue.Full:
        _TAIL_STATS["sync_fallback"] += 1
        try:
            log("TAIL_ASYNC: queue full -> sync fallback sid=%s op=%s" % (sid, name), "warn")
        except Exception:
            pass
    except Exception as _qe:
        _TAIL_STATS["sync_fallback"] += 1
        try:
            log("TAIL_ASYNC: enqueue greska -> sync fallback sid=%s op=%s: %s" % (sid, name, str(_qe)[:120]), "warn")
        except Exception:
            pass
    return fn()

