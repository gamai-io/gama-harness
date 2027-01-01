"""Extracted from gama_harness (_nt7_dev_run) into gama_core.tools.nt7_dev_run; live harness context resolved at call time."""


def _nt7_dev_run(harness, args):
    """NATIVE_TOOLS_7_V1: lint/format/build/typecheck/test (auto-detect, without shell operators)."""
    h = harness
    _DEV_ACTIONS = h._DEV_ACTIONS
    _default_tool_cwd = h._default_tool_cwd
    _dev_cmd = h._dev_cmd
    _dev_kind = h._dev_kind
    _dev_parse_diags = h._dev_parse_diags
    _dev_root = h._dev_root
    _nt_run = h._nt_run
    os = h.os
    _a = args if isinstance(args, dict) else {}
    _action = str(_a.get("action") or "").strip().lower()
    if _action not in _DEV_ACTIONS:
        return {"ok": False, "err": "action must be: %s" % "|".join(_DEV_ACTIONS)}
    _cwd_in = str(_a.get("cwd") or _default_tool_cwd()).strip()
    _cwd = _dev_root(_cwd_in)
    if not _cwd or not os.path.isdir(_cwd):
        return {"ok": False, "code": 403, "err": "cwd not allowed or does not exist: %s" % _cwd_in}
    _fix = bool(_a.get("fix"))
    try:
        _tmo = max(5, min(int(os.environ.get("GAMA_TEST_RUN_TIMEOUT", "900") or 900), int(_a.get("timeout") or 300)))
    except Exception:
        _tmo = 120
    _kind = _dev_kind(_cwd)
    _spec = _dev_cmd(_kind, _action, _cwd, _fix)
    if _spec.get("err"):
        return {"ok": False, "action": _action, "kind": _kind, "cwd": _cwd, "err": _spec["err"],
                "cmd": _spec.get("cmd", "")}
    _argv = _spec.get("argv") or []
    if not _argv:
        return {"ok": False, "action": _action, "kind": _kind, "err": "empty command"}
    _r = _nt_run(_argv, _cwd, _tmo)
    _out = {"ok": bool(_r.get("ok")), "action": _action, "kind": _kind,
            "cmd": _r.get("cmd") or " ".join(_argv), "rc": _r.get("rc"),
            "ms": int(_r.get("ms") or 0), "out": _r.get("out", ""),
            "cwd": _cwd, "fix": _fix, "tool": _spec.get("tool", _kind)}
    if _r.get("err"):
        _out["err"] = _r["err"]
    if _spec.get("note"):
        _out["note"] = _spec["note"]
    if _action in ("lint", "typecheck") and _out.get("out"):
        _d = _dev_parse_diags(_out["out"], _spec.get("tool", _kind))
        if _d:
            _out["diagnostics"] = _d
    return _out

