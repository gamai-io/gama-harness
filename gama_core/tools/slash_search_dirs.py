"""Extracted from gama_harness (_slash_search_dirs) into gama_core.tools.slash_search_dirs; live harness context resolved at call time."""


def _slash_search_dirs(harness, cwd=None):
    """CUSTOM_COMMANDS_V2: project (.gama/.claude) > user (~/.gamacode/~/.claude) > install commands/."""
    h = harness
    WORKDIR = h.WORKDIR
    _SLASH_DIR = h._SLASH_DIR
    _cwd_effective = h._cwd_effective
    os = h.os
    out = []
    seen = set()

    def _add(source, path):
        try:
            p = os.path.realpath(os.path.expanduser(str(path or "")))
        except Exception:
            return
        if not p or p in seen or not os.path.isdir(p):
            return
        seen.add(p)
        out.append((source, p))

    bases = []
    try:
        _c = _cwd_effective() if callable(vars(harness).get("_cwd_effective")) else ""
        if _c:
            bases.append(str(_c))
    except Exception:
        pass
    try:
        if WORKDIR and str(WORKDIR) not in bases:
            bases.append(str(WORKDIR))
    except Exception:
        pass
    for _b in bases:
        _add("project", os.path.join(_b, ".gama", "commands"))
        _add("project", os.path.join(_b, ".claude", "commands"))
    _add("user", os.path.expanduser("~/.gamacode/commands"))
    _add("user", os.path.expanduser("~/.claude/commands"))
    _add("install", _SLASH_DIR)
    return out

