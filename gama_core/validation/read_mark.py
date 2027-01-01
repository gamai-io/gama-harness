"""Extracted from gama_harness (_read_mark) into gama_core.validation.read_mark; live harness context resolved at call time."""


def _read_mark(harness, sid, path):
    h = harness
    _READ_FILES = h._READ_FILES
    _READ_FILES_LOCK = h._READ_FILES_LOCK
    os = h.os
    try:
        with _READ_FILES_LOCK:
            _k = str(sid or "")
            _set = _READ_FILES.setdefault(_k, set())
            if len(_set) > 400:
                _set.clear()
            _set.add(os.path.abspath(str(path)))
            if len(_READ_FILES) > 300:
                _READ_FILES.pop(next(iter(_READ_FILES)), None)
    except Exception:
        pass

