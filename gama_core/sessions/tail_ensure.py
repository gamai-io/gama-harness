"""Extracted from gama_harness (_tail_ensure) into gama_core.sessions.tail_ensure; live harness context resolved at call time."""


def _tail_ensure(harness):
    h = harness
    _TAIL_LOCK = h._TAIL_LOCK
    _TAIL_WORKER = h._TAIL_WORKER
    _tail_worker = h._tail_worker
    threading = h.threading
    with _TAIL_LOCK:
        _w = _TAIL_WORKER[0]
        if _w is None or not _w.is_alive():
            _w = threading.Thread(target=_tail_worker, name="gama-tail", daemon=True)
            _TAIL_WORKER[0] = _w
            _w.start()
    return _TAIL_WORKER[0]

