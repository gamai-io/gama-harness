"""Extracted from gama_harness (_wt_disk_load) into gama_core.storage.wt_disk_load; live harness context resolved at call time."""


def _wt_disk_load(harness):
    h = harness
    _SID_WORKTREE = h._SID_WORKTREE
    _WORKTREE_DISK = h._WORKTREE_DISK
    _wt_disk_path = h._wt_disk_path
    json = h.json
    os = h.os
    if _WORKTREE_DISK.get("loaded"):
        return
    _WORKTREE_DISK["loaded"] = True
    try:
        _fp = _wt_disk_path()
        if os.path.isfile(_fp):
            with open(_fp, "r", encoding="utf-8") as _f:
                _d = json.load(_f)
            if isinstance(_d, dict):
                for _k, _v in _d.items():
                    if isinstance(_v, dict) and _v.get("path"):
                        _SID_WORKTREE.setdefault(str(_k), _v)
    except Exception:
        pass

