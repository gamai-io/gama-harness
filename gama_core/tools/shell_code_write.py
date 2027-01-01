"""Extracted from gama_harness (_shell_code_write) into gama_core.tools.shell_code_write; live harness context resolved at call time."""


def _shell_code_write(harness, cmd, cwd=None):
    """SHELL_WRITE_IS_WRITE_V1: shell command that obviously writes a CODE file (>, >>, tee, sed -i, mv/cp)."""
    h = harness
    _SHELL_CODE_EXTS = h._SHELL_CODE_EXTS
    _ct_shell_targets = h._ct_shell_targets
    try:
        for _p in _ct_shell_targets(cmd, cwd):
            if str(_p).lower().endswith(_SHELL_CODE_EXTS):
                return True
        return False
    except Exception:
        return False

