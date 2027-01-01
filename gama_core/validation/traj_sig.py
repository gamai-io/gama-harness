"""Extracted from gama_harness (_traj_sig) into gama_core.validation.traj_sig; live harness context resolved at call time."""


def _traj_sig(harness, traj):
    h = harness
    json = h.json
    calls = []
    try:
        for _t in (traj or []):
            if not isinstance(_t, dict):
                continue
            _tool = str(_t.get("tool") or _t.get("name") or "").strip()
            if not _tool:
                continue
            _args = _t.get("args")
            try:
                _a = json.dumps(_args, ensure_ascii=False, sort_keys=True) if _args is not None else ""
            except Exception:
                _a = str(_args or "")
            calls.append(_tool + "|" + _a)
    except Exception:
        return ""
    return "||".join(calls)

