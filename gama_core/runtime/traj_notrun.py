"""Extracted from gama_harness (_traj_notrun) into gama_core.runtime.traj_notrun; live harness context resolved at call time."""


def _traj_notrun(harness, t):
    h = harness
    if not isinstance(t, dict):
        return False
    if t.get("blocked") or t.get("denied") or t.get("policy") or t.get("not_run"):
        return True
    try:
        return int(t.get("code") or 0) == 403
    except Exception:
        return False

