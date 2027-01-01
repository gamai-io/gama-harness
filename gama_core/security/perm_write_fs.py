"""Extracted from gama_harness (_perm_write_fs) into gama_core.security.perm_write_fs; live harness context resolved at call time."""


def _perm_write_fs(harness, data):
    h = harness
    _PERM_FILE = h._PERM_FILE
    _fs_ok = h._fs_ok
    json = h.json
    os = h.os
    try:
        _d = os.path.dirname(_PERM_FILE) or "."
        _okp = _fs_ok(_d, create=True) or _fs_ok(_PERM_FILE, create=True)
        if not _okp:
            return False, "FS_ROOTS: %s nije dozvoljen" % _PERM_FILE
        os.makedirs(_d, exist_ok=True)
        _tmp = _PERM_FILE + ".tmp.%d" % os.getpid()
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(data, _f, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(_tmp, _PERM_FILE)
        return True, ""
    except Exception as e:
        return False, "upis: %s" % str(e)[:160]

