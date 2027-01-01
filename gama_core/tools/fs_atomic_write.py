"""Extracted from gama_harness (gama_fs_atomic_write); live harness context resolved at call time."""


def fs_atomic_write(harness, path, data, default_mode=0o644):
    """FS_ATOMIC_WRITE_V1 (2026-12-01): temp file + fsync + os.replace.

    Before: `open(path,"w")` (O_TRUNC) — restart/OOM between truncate and write left a
    0-byte file. Now the replacement is atomic; real permissions are preserved.
    """
    h = harness
    _FS_WRITE_LOCK = h._FS_WRITE_LOCK
    os = h.os
    threading = h.threading
    _p = os.path.realpath(str(path))  # FS_ATOMIC_SYMLINK_V1: ne zamijeni symlink obicnim fajlom
    _d = os.path.dirname(_p) or "."
    _mode = default_mode
    try:
        if os.path.isfile(_p):
            _mode = os.stat(_p).st_mode & 0o777
    except Exception:
        pass
    _tmp = os.path.join(_d, ".%s.tmp.%d.%d" % (os.path.basename(_p)[:48] or "f", os.getpid(), threading.get_ident()))
    _raw = data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8", "surrogateescape")
    with _FS_WRITE_LOCK:
        _fd = None
        try:
            _fd = os.open(_tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, _mode)
            _n = 0
            while _n < len(_raw):
                _n += os.write(_fd, _raw[_n:])
            try:
                os.fsync(_fd)
            except Exception:
                pass
        finally:
            if _fd is not None:
                try:
                    os.close(_fd)
                except Exception:
                    pass
        try:
            os.replace(_tmp, _p)
        except Exception:
            try:
                os.remove(_tmp)
            except Exception:
                pass
            raise
        try:
            os.chmod(_p, _mode)
        except Exception:
            pass
    return True


