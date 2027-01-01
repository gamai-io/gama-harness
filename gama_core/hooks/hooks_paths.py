"""Extracted from gama_harness (_hooks_paths) into gama_core.hooks.hooks_paths; live harness context resolved at call time."""


def _hooks_paths(harness):
    """HOOK_FILES_V2: workspace + project + user hook files (order: workspace, project, user, env)."""
    h = harness
    HOOKS_FILE = h.HOOKS_FILE
    os = h.os
    out = []
    seen = set()

    def _add(path, source, chmod=False):
        try:
            p = os.path.abspath(os.path.expanduser(str(path or "")))
            rp = os.path.realpath(p)
        except Exception:
            return
        if not p or rp in seen:
            return
        seen.add(rp)
        out.append((p, source, chmod))

    _add(HOOKS_FILE, "workspace", True)
    try:
        _cwd = os.getcwd()
    except Exception:
        _cwd = ""
    if _cwd:
        _add(os.path.join(_cwd, ".gama", "hooks.json"), "project")
        _add(os.path.join(_cwd, ".claude", "hooks.json"), "project")
    _add(os.path.expanduser("~/.gamacode/hooks.json"), "user")
    _add(os.path.expanduser("~/.claude/hooks.json"), "user")
    for _p in str(os.environ.get("GAMA_HOOKS_FILES") or "").split(os.pathsep):
        if _p.strip():
            _add(_p.strip(), "env")
    return out

