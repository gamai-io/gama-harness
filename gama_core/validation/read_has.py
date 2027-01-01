"""Extracted from gama_harness (_read_has) into gama_core.validation.read_has; live harness context resolved at call time."""


def _read_has(harness, sid, path):
    h = harness
    _READ_FILES = h._READ_FILES
    _READ_FILES_LOCK = h._READ_FILES_LOCK
    os = h.os
    try:
        with _READ_FILES_LOCK:
            return os.path.abspath(str(path)) in (_READ_FILES.get(str(sid or "")) or set())
    except Exception:
        return False

