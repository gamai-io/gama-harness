"""Extracted from gama_harness (_scope_write_check) into gama_core.security.scope_write_check; live harness context resolved at call time."""


def _scope_write_check(harness, name, args, sid=""):
    """Return None (allowed) or dict-rejection. Protects existing files outside the task."""
    h = harness
    _SCOPE_WRITE_TOOLS = h._SCOPE_WRITE_TOOLS
    _scope_repo_root = h._scope_repo_root
    _scope_target_paths = h._scope_target_paths
    _scope_task_files = h._scope_task_files
    log = h.log
    os = h.os
    try:
        if os.environ.get("GAMA_WRITE_SCOPE", "1").strip().lower() in ("0", "false", "off", "no"):
            return None
        if str(name) not in _SCOPE_WRITE_TOOLS:
            return None
        own = _scope_task_files(sid)
        _root = _scope_repo_root(sid)
        _is_swe = str(sid or "").startswith(("swe-", "swebench-"))
        if not own and not (_is_swe and _root):
            return None
        for p in _scope_target_paths(args):
            ap = os.path.abspath(p if os.path.isabs(p) else os.path.join(os.getcwd(), p))
            if _is_swe and _root and (ap == _root or ap.startswith(_root + os.sep)):
                continue
            if ap in own:
                continue
            if not os.path.exists(ap):
                continue
            log("WRITE_SCOPE_V1: odbijen %s -> %s (zadatak: %s)" % (name, ap, ", ".join(sorted(own))[:160]))
            return {"ok": False, "denied": "scope",
                    "err": "WRITE_SCOPE_V1: the task names only %s. Do not modify existing file %s;"
                           "ako je potrebno, reci zasto." % (", ".join(sorted(own))[:200], ap)}
    except Exception:
        return None
    return None

