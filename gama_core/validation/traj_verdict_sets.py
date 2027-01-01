"""Extracted from gama_harness (_traj_verdict_sets) into gama_core.validation.traj_verdict_sets; live harness context resolved at call time."""


def _traj_verdict_sets(harness, traj):
    h = harness
    _traj_notrun = h._traj_notrun
    _traj_target_key = h._traj_target_key
    _last, _order = {}, []
    for _t in traj or []:
        if not isinstance(_t, dict) or not (_t.get("tool") or _t.get("name")):
            continue
        _k = _traj_target_key(_t)
        if _k not in _last:
            _order.append(_k)
        _last[_k] = _t
    _failed, _notrun = [], []
    for _k in _order:
        _t = _last[_k]
        if _t.get("ok") is False:
            (_notrun if _traj_notrun(_t) else _failed).append(_t)
    return _failed, _notrun

