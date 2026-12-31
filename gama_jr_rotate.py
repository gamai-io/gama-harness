"""Extracted from gama_harness (gama_jr_rotate); live harness context resolved at call time."""


def jr_rotate(harness, p):
    """JR_NONBLOCK_V1: rotation (last _JR_KEEP_LINES) outside the request thread.
    Reading/preparing tmp outside _JR_LOCK; under a short _JR_LOCK only append the tail + os.replace.
    Note: append is lock-free (O_APPEND); a write that opens an fd in the micro-window before
    os.replace may end up in the old inode (best-effort journal, acceptable)."""
    h = harness
    _JR_FILE_LOCK = h._JR_FILE_LOCK
    _JR_IO_LOCK = h._JR_IO_LOCK
    _JR_KEEP_LINES = h._JR_KEEP_LINES
    _JR_LOCK = h._JR_LOCK
    _JR_MAX_BYTES = h._JR_MAX_BYTES
    _JR_ROT_PENDING = h._JR_ROT_PENDING
    os = h.os
    threading = h.threading
    if not _JR_IO_LOCK.acquire(timeout=0.5):
        with _JR_LOCK:
            _JR_ROT_PENDING.discard(p)
        return False
    _tmp = "%s.rot.%d.tmp" % (p, threading.get_ident())
    try:
        try:
            if os.path.getsize(p) <= _JR_MAX_BYTES:
                return False
        except OSError:
            return False
        with open(p, "rb") as f:
            _data = f.read()
        _off = len(_data)
        _keep = [ln for ln in _data.splitlines() if ln.strip()][-_JR_KEEP_LINES:]
        with open(_tmp, "wb") as f:
            f.write(b"\n".join(_keep) + (b"\n" if _keep else b""))
        with _JR_FILE_LOCK:  # brief: append/swap atomicity; no lost line
            try:
                with open(p, "rb") as f:
                    f.seek(_off)
                    _extra = f.read()
            except OSError:
                _extra = b""
            if _extra:
                with open(_tmp, "ab") as f:
                    f.write(_extra)
            os.replace(_tmp, p)
        return True
    except Exception:
        return False
    finally:
        try:
            if os.path.exists(_tmp):
                os.remove(_tmp)
        except Exception:
            pass
        _JR_IO_LOCK.release()
        with _JR_LOCK:
            _JR_ROT_PENDING.discard(p)


