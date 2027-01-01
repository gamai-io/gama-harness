"""Extracted from gama_harness (_undo_open_write) into gama_core.storage.undo_open_write; live harness context resolved at call time."""


def _undo_open_write(harness, _fp, data):
    """Write 0600 without following symlinks (O_NOFOLLOW)."""
    h = harness
    import os as _os2
    _flags = _os2.O_WRONLY | _os2.O_CREAT | _os2.O_TRUNC | getattr(_os2, "O_NOFOLLOW", 0)
    _fd = _os2.open(_fp, _flags, 0o600)
    try:
        _os2.write(_fd, data.encode("utf-8"))
        try:
            _os2.fsync(_fd)   # CK_FSYNC_V1: prezivi i nagli prekid napajanja
        except Exception:
            pass
    finally:
        try:
            _os2.close(_fd)
        except Exception:
            pass

