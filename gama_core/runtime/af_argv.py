"""Extracted from gama_harness (_af_argv) into gama_core.runtime.af_argv; live harness context resolved at call time."""


def _af_argv(harness, cmd):
    h = harness
    _NT_CMD_ALLOW = h._NT_CMD_ALLOW
    _NT_DESTR = h._NT_DESTR
    _NT_SHELL_META = h._NT_SHELL_META
    os = h.os
    if any(_m in cmd for _m in _NT_SHELL_META) or _NT_DESTR.search(cmd):
        return None
    import shlex as _sh
    try:
        argv = _sh.split(cmd)
    except Exception:
        return None
    if not argv or os.path.basename(argv[0]) not in _NT_CMD_ALLOW:
        return None
    return argv

