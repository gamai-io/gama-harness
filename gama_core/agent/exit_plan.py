"""Extracted from gama_harness (_exit_plan) into gama_core.agent.exit_plan; live harness context resolved at call time."""


def _exit_plan(harness, args=None):
    """EXIT_PLAN_V1: ExitPlanMode parity tool — expose/refresh plan artifact and request approval."""
    h = harness
    _cur_sid_now = h._cur_sid_now
    _plan_current = h._plan_current
    _plan_id_ok = h._plan_id_ok
    _plan_make = h._plan_make
    _re = h._re
    os = h.os
    _a = args if isinstance(args, dict) else {}
    try:
        _sid = str(_a.get("sid") or _cur_sid_now() or "")[:120]
    except Exception:
        _sid = str(_a.get("sid") or "")[:120]
    _plan_txt = str(_a.get("plan") or _a.get("text") or "").strip()[:16000]
    _rec = _plan_current(_sid)
    if not _rec:
        _mk = _plan_make(_sid, _plan_txt or "Plan proposed by model")
        if not isinstance(_mk, dict) or not _mk.get("ok"):
            return {"ok": False, "err": str((_mk or {}).get("err") or "plan create failed")[:200]}
        _rec = {"plan_id": _mk.get("plan_id"), "path": _mk.get("path")}
    _pid = str((_rec or {}).get("plan_id") or "")
    _path = str((_rec or {}).get("path") or "")
    if _plan_txt and _path and _plan_id_ok(_pid):
        try:
            _cur = open(_path, encoding="utf-8", errors="replace").read() if os.path.isfile(_path) else ""
            _sec = "## Predlozeni plan (model)\n\n%s\n" % _plan_txt
            if "## Predlozeni plan (model)" in _cur:
                _cur = _re.sub(r"(?s)\n## Predlozeni plan \(model\).*$", "\n\n" + _sec, _cur)
            else:
                _cur = _cur.rstrip() + "\n\n" + _sec
            _tmp = _path + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                _f.write(_cur[:64000])
            os.replace(_tmp, _path)
        except Exception:
            pass
    return {"ok": True, "plan_id": _pid, "plan_path": _path,
            "needs_approval": True, "approval_required": True, "mode": "plan",
            "say": ("Plan is ready for approval (%s). Use the UI Execute plan / Keep planning "
                    "buttons or POST /plan/%s/build {sid}." % (_pid, _pid)),
            "hint": "Plan mode remains read-only until the user approves the plan."}

