"""Extracted from gama_harness (_subagent_owner) into gama_core.sessions.subagent_owner; live harness context resolved at call time."""


def _subagent_owner(harness, owner=None):
    """SUBAGENT_WORKTREE_AUTH_V1: who may merge/cleanup (sub sid or 'local')."""
    h = harness
    _CUR_SID_V = h._CUR_SID_V
    o = str(owner or "").strip()
    if o:
        return o
    try:
        s = str(_CUR_SID_V.get() or "").strip()
    except Exception:
        s = ""
    return s or "local"

