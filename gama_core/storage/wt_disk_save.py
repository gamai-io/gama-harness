"""Extracted from gama_harness (_wt_disk_save) into gama_core.storage.wt_disk_save; live harness context resolved at call time."""


def _wt_disk_save(harness):
    h = harness
    _SID_WORKTREE = h._SID_WORKTREE
    _wt_disk_path = h._wt_disk_path
    json = h.json
    os = h.os
    try:
        _fp = _wt_disk_path()
        _tmp = _fp + ".tmp"
        with open(_tmp, "w", encoding="utf-8") as _f:
            json.dump(_SID_WORKTREE, _f, ensure_ascii=False)
        try:
            os.chmod(_tmp, 0o600)
        except Exception:
            pass
        os.replace(_tmp, _fp)
        return True
    except Exception:
        return False

