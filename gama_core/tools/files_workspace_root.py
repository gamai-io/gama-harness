"""Extracted from gama_harness (_files_workspace_root) into gama_core.tools.files_workspace_root; live harness context resolved at call time."""


def _files_workspace_root(harness):
    """DESKTOP_FILES_V1: root the file browser in the user's workspace, not the installed harness dir."""
    h = harness
    WORKDIR = h.WORKDIR
    os = h.os
    try:
        for _env in ("GAMA_WORKDIR", "GAMA_PROJECT_DIR"):
            _v = str(os.environ.get(_env) or "").strip()
            if _v and os.path.isdir(_v):
                return os.path.realpath(_v)
        _cwd = os.path.realpath(os.getcwd())
        _wd = os.path.realpath(WORKDIR)
        if os.path.isdir(_cwd) and _cwd != _wd and not _cwd.startswith(_wd + os.sep):
            return _cwd
        try:
            _home = os.path.realpath(os.path.expanduser("~"))
            if os.path.isdir(_home) and _home != _wd:
                return _home
        except Exception:
            pass
        return _cwd or _wd
    except Exception:
        return os.path.realpath(WORKDIR)

