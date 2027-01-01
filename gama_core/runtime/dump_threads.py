"""Extracted from gama_harness (_dump_threads) into gama_core.runtime.dump_threads; live harness context resolved at call time."""


def _dump_threads(harness, path=None):
    """HANG_DUMP_V1: atomically write all Python stacks. Return path or None."""
    h = harness
    _HANG_DUMP_DIR = h._HANG_DUMP_DIR
    _REQ_ACTIVE = h._REQ_ACTIVE
    _REQ_LOCK = h._REQ_LOCK
    os = h.os
    sys = h.sys
    threading = h.threading
    time = h.time
    try:
        import traceback as _tb
        _ts = int(time.time())
        _p = path or os.path.join(_HANG_DUMP_DIR, "gama_hang_%d.txt" % _ts)
        _frames = sys._current_frames()
        _names = {}
        try:
            for _t in threading.enumerate():
                _names[_t.ident] = _t.name
        except Exception:
            pass
        _buf = []
        try:
            with _REQ_LOCK:
                _nreq = len(_REQ_ACTIVE)
        except Exception:
            _nreq = -1
        _buf.append("GAMA HANG DUMP %s threads=%d active_requests=%d\n" %
                    (time.strftime("%Y-%m-%d %H:%M:%S"), len(_frames), _nreq))
        for _tid, _fr in list(_frames.items()):
            _buf.append("\nThread %s (tid=%s)\n" % (_names.get(_tid, "?"), _tid))
            try:
                _buf.extend(_tb.format_stack(_fr))
            except Exception as _e:
                _buf.append("  <stack greska: %s>\n" % _e)
        _tmp = _p + ".tmp.%d" % os.getpid()
        with open(_tmp, "w", encoding="utf-8", errors="replace") as _f:
            _f.write("".join(_buf))
            _f.flush()
            try:
                os.fsync(_f.fileno())
            except Exception:
                pass
        os.replace(_tmp, _p)
        return _p
    except Exception:
        return None

