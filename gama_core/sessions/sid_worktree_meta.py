"""Extracted from gama_harness (_sid_worktree_meta) into gama_core.sessions.sid_worktree_meta; live harness context resolved at call time."""


def _sid_worktree_meta(harness, sid):
    h = harness
    _SID_WORKTREE = h._SID_WORKTREE
    _WORKTREE_LOCK = h._WORKTREE_LOCK
    _wt_disk_load = h._wt_disk_load
    try:
        with _WORKTREE_LOCK:
            _wt_disk_load()
            _m = _SID_WORKTREE.get(str(sid or ""))
            return dict(_m) if isinstance(_m, dict) else {}
    except Exception:
        return {}

