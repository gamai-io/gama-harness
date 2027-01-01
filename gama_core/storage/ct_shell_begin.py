"""Extracted from gama_harness (_ct_shell_begin) into gama_core.storage.ct_shell_begin; live harness context resolved at call time."""


def _ct_shell_begin(harness, cmd, cwd=None):
    """CHANGES_SHELL_V1: snapshot BEFORE the shell command for obvious write targets."""
    h = harness
    _ct_begin = h._ct_begin
    _ct_shell_targets = h._ct_shell_targets
    try:
        _t = _ct_shell_targets(cmd, cwd)
        return _ct_begin("shell", _t) if _t else None
    except Exception:
        return None

