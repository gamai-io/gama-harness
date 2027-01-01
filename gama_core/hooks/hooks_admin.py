"""Extracted from gama_harness (_hooks_admin) into gama_core.hooks.hooks_admin; live harness context resolved at call time."""


def _hooks_admin(harness, action="list", name="", extra=None):
    """Native tool hooks_admin: list | reload | test [name]."""
    _h = harness
    HOOKS_FILE = _h.HOOKS_FILE
    _HOOKS_CACHE = _h._HOOKS_CACHE
    _HOOKS_STATS = _h._HOOKS_STATS
    _HOOK_EVENTS = _h._HOOK_EVENTS
    _hooks_load = _h._hooks_load
    _run_hooks = _h._run_hooks
    _tool_canon = _h._tool_canon
    a = str(action or "list").strip().lower()
    if a == "reload":
        d = _hooks_load(force=True)
        return {"ok": not bool(_HOOKS_CACHE.get("error")), "action": "reload",
                "path": HOOKS_FILE, "events": {k: len(v) for k, v in d.items()},
                "error": _HOOKS_CACHE.get("error") or None}
    if a == "test":
        t = _tool_canon(name) or str(name or "")
        if not t:
            return {"ok": False, "err": "test: treba name"}
        _a = extra.get("args") if isinstance(extra, dict) and isinstance(extra.get("args"), dict) else {}
        pre = _run_hooks("PreToolUse", {"event": "PreToolUse", "tool": t, "args": _a, "sid": "hooks-test"}, tool=t)
        return {"ok": True, "action": "test", "tool": t, "would_block": bool(pre.get("blocked")),
                "reason": pre.get("reason") or "", "args_override": pre.get("args"),
                "context": pre.get("context") or [], "hooks_run": pre.get("ran"),
                "errors": pre.get("errors")}
    d = _hooks_load()
    return {"ok": True, "action": "list", "path": HOOKS_FILE,
            "paths": list(_HOOKS_CACHE.get("paths") or [HOOKS_FILE]),
            "events": {ev: [{"matcher": h["matcher"], "command": h["argv"], "source": h.get("source") or "workspace",
                             "http": h.get("http"),
                             "transport": ("http" if h.get("http") else "argv"),
                             "timeout_s": h["timeout_s"], "on_error": h["on_error"]}
                            for h in (d.get(ev) or [])] for ev in _HOOK_EVENTS},
            "counts": {ev: len(d.get(ev) or []) for ev in _HOOK_EVENTS},
            "stats": dict(_HOOKS_STATS)}

