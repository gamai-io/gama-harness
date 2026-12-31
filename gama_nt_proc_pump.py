"""Extracted from gama_harness (gama_nt_proc_pump); live harness context resolved at call time."""


def nt_proc_pump(harness, p, logpath, rec):
    """NATIVE_TOOLS_2_V1: reads stdout+stderr into proc-<pid>.log and writes rc/status at the end.

    PUMP_TIMEOUT_V1 (2026-12-13, red team 18066): readline() without timeout + wait(86400) could
    hang forever if child keeps stdout open and doesn't write. Now select with 30 s
    step: if process no longer alive and no data -> end; hard limit from env.
    """
    h = harness
    _PROCS_LOCK = h._PROCS_LOCK
    _nt_iso = h._nt_iso
    log = h.log
    os = h.os
    time = h.time
    import select as _sel
    try:
        _max_s = float(os.environ.get("GAMA_NT_PUMP_MAX", "21600") or 21600)
    except Exception:
        _max_s = 21600.0
    _t0 = time.time()
    try:
        with open(logpath, "a", encoding="utf-8", errors="replace") as _f:
            _out = getattr(p, "stdout", None)
            _ubuf = b""
            _fd = None
            try:
                _fd = _out.fileno()
            except Exception:
                _fd = None
            while True:
                if _fd is None:
                    try:
                        _ln = _out.readline()
                    except Exception:
                        break
                    if not _ln:
                        break
                    try:
                        _f.write(_ln)
                        _f.flush()
                    except Exception:
                        break
                    continue
                try:
                    _r, _, _ = _sel.select([_fd], [], [], 30)
                except Exception:
                    break
                if not _r:
                    if p.poll() is not None:
                        break
                    if (time.time() - _t0) > _max_s:
                        log("PUMP_TIMEOUT_V1: proc %s prekoracio %.0fs -> prekid citanja" % (
                            getattr(p, "pid", "?"), _max_s), "warn")
                        break
                    continue
                # PUMP_PARTIAL_READ_V1: real TextIOWrapper.pipe may have only a partial line;
                # read available bytes with os.read instead of blocking readline().
                if getattr(_out, "buffer", None) is not None:
                    try:
                        _chunk = os.read(_fd, 65536)
                    except BlockingIOError:
                        continue
                    except Exception:
                        break
                    if not _chunk:
                        if _ubuf:
                            try:
                                _f.write(_ubuf.decode("utf-8", "replace"))
                                _f.flush()
                            except Exception:
                                pass
                        break
                    try:
                        _ubuf += _chunk
                        _cut = len(_ubuf)
                        for _k in (1, 2, 3):
                            if len(_ubuf) >= _k:
                                _b = _ubuf[-_k]
                                if 0xC2 <= _b <= 0xF4:
                                    _need = 2 if _b < 0xE0 else (3 if _b < 0xF0 else 4)
                                    if _k < _need and all(0x80 <= _x <= 0xBF for _x in _ubuf[len(_ubuf)-_k+1:]):
                                        _cut = len(_ubuf) - _k
                                    break
                        _txt = _ubuf[:_cut].decode("utf-8", "replace")
                        _ubuf = _ubuf[_cut:]
                        _f.write(_txt)
                        _f.flush()
                    except Exception:
                        break
                    continue
                try:
                    _ln = _out.readline()
                except Exception:
                    break
                if not _ln:
                    break
                try:
                    _f.write(_ln)
                    _f.flush()
                except Exception:
                    break
    except Exception:
        pass
    try:
        _rc = p.wait(timeout=600)
    except Exception:
        try:
            p.terminate()
            _rc = p.wait(timeout=30)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
            _rc = None
    try:
        with _PROCS_LOCK:
            rec["rc"] = _rc
            rec["ended"] = _nt_iso()
            if rec.get("status") == "running":
                rec["status"] = "exited" if _rc == 0 else "failed"
    except Exception:
        pass


