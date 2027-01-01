"""Extracted from gama_harness (_traj_target_key) into gama_core.runtime.traj_target_key; live harness context resolved at call time."""


def _traj_target_key(harness, t):
    h = harness
    json = h.json
    _a = t.get("args") if isinstance(t.get("args"), dict) else {}
    _tool = str(t.get("tool") or t.get("name") or "")
    for _k in ("target", "file", "path", "cmd", "command", "script", "cwd"):
        _v = _a.get(_k)
        if isinstance(_v, str) and _v.strip():
            return _tool + "|" + _k + "|" + _v.strip()
    return _tool + "|" + json.dumps(_a, ensure_ascii=False, sort_keys=True)[:300]

