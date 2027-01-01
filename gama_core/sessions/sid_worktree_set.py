"""Extracted from gama_harness (_sid_worktree_set) into gama_core.sessions.sid_worktree_set; live harness context resolved at call time."""


def _sid_worktree_set(harness, sid, wt, branch="", repo="", name=""):
    h = harness
    _SID_WORKTREE = h._SID_WORKTREE
    _WORKTREE_LOCK = h._WORKTREE_LOCK
    _wt_disk_load = h._wt_disk_load
    _wt_disk_save = h._wt_disk_save
    try:
        with _WORKTREE_LOCK:
            _wt_disk_load()
            _s = str(sid or "")
            if wt:
                _SID_WORKTREE[_s] = {"path": str(wt), "branch": str(branch or ""),
                                     "repo": str(repo or ""), "name": str(name or "")}
            else:
                _SID_WORKTREE.pop(_s, None)
            if len(_SID_WORKTREE) > 2000:
                for _ok in list(_SID_WORKTREE.keys())[:-2000]:
                    _SID_WORKTREE.pop(_ok, None)
            _wt_disk_save()
        return True
    except Exception:
        return False

