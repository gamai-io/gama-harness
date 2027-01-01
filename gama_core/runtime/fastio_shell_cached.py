"""Extracted from gama_harness (_fastio_shell_cached) into gama_core.runtime.fastio_shell_cached; live harness context resolved at call time."""


def _fastio_shell_cached(harness, cmd, cwd=None):
    h = harness
    try:
        import gama_fastio
        return gama_fastio.shell_cached(cmd, cwd=cwd)
    except Exception:
        return None

