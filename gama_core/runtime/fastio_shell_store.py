"""Extracted from gama_harness (_fastio_shell_store) into gama_core.runtime.fastio_shell_store; live harness context resolved at call time."""


def _fastio_shell_store(harness, cmd, out, cwd=None):
    h = harness
    try:
        import gama_fastio
        gama_fastio.shell_store(cmd, out or "", cwd=cwd)
    except Exception:
        pass

